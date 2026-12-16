"""Kestrel HTTP API and same-origin browser client."""

import json
import secrets
from contextlib import asynccontextmanager
from threading import Lock
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import COLLECTIONS, ROOT, Settings
from .evaluate import BENCH, evaluate
from .ingest import MAX_FILE
from .service import Workspace

STATIC = ROOT / "app" / "static"


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=600)
    collection: str | None = None
    mode: Literal["bm25", "dense", "hybrid", "reranked"] = "reranked"
    k: int = Field(5, ge=1, le=10)
    cache: bool = True

    @field_validator("collection")
    @classmethod
    def known_collection(cls, v):
        if v is not None and v not in COLLECTIONS:
            raise ValueError("Unknown collection.")
        return v


def create_app(settings=None, workspace=None):
    cfg = settings or Settings()
    bench_lock = Lock()
    bearer = HTTPBearer(auto_error=False)

    @asynccontextmanager
    async def lifespan(api):
        api.state.ws = workspace or Workspace(cfg)
        yield

    api = FastAPI(title="Kestrel · Knowledge retrieval", version="1.0.0", lifespan=lifespan)

    def authorize(auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        if cfg.token and (
            not auth
            or not secrets.compare_digest(
                auth.credentials.encode(), cfg.token.get_secret_value().encode()
            )
        ):
            raise HTTPException(
                401, "A workspace token is required.", headers={"WWW-Authenticate": "Bearer"}
            )
        return api.state.ws

    router = APIRouter(prefix="/api", dependencies=[Depends(authorize)])

    @api.middleware("http")
    async def response_headers(request: Request, call_next):
        if (
            request.method not in {"GET", "HEAD", "OPTIONS"}
            and request.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse({"detail": "Use the same-origin workspace."}, status_code=403)
        if request.url.path == "/api/documents" and request.method == "POST":
            length = request.headers.get("content-length", "0")
            if not length.isdecimal() or int(length) > MAX_FILE + 65536:
                return JSONResponse({"detail": "Upload limit is 8 MiB."}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @api.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC / "index.html")

    @api.get("/health")
    def health():
        return {"status": "ok"}

    @router.get("/workspace")
    def workspace_info():
        w = api.state.ws
        docs = w.store.documents()
        return {
            "collections": COLLECTIONS,
            "documents": len(docs),
            "passages": sum(r["passages"] for r in docs),
            "database": "PostgreSQL + pgvector" if w.store.pg else "SQLite",
            "generator": w.generator.kind,
            "embedding": "all-MiniLM-L6-v2",
            "reranker": "ms-marco-MiniLM-L-6-v2",
            "dimension": 384,
        }

    @router.get("/documents")
    def documents():
        return api.state.ws.store.documents()

    @router.get("/documents/{doc_id}")
    def document(doc_id: str):
        doc = api.state.ws.store.document(doc_id)
        if not doc:
            raise HTTPException(404, "Document not found.")
        return doc

    @router.delete("/documents/{doc_id}")
    def delete_document(doc_id: str):
        if not api.state.ws.store.delete(doc_id):
            raise HTTPException(404, "Document not found.")
        return {"deleted": doc_id}

    @router.post("/documents")
    def upload(
        file: Annotated[UploadFile, File()], collection: Annotated[str, Form()] = "Engineering"
    ):
        try:
            return api.state.ws.store.upsert(
                file.filename or "", file.file.read(MAX_FILE + 1), collection
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            file.file.close()

    @router.post("/ask")
    def ask(body: Search):
        return api.state.ws.ask(**body.model_dump())

    @router.post("/search")
    def search(body: Search):
        w = api.state.ws
        with w.store.snapshot(body.collection) as snap:
            hits, _ = w.search.retrieve(snap, body.question, body.mode, body.k, body.cache)
        return {"sources": hits}

    @router.get("/evaluation")
    def evaluation():
        latest = cfg.data / "evaluation.json"
        path = latest if latest.exists() else BENCH / "results.json"
        return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}

    @router.post("/evaluation")
    def run_evaluation():
        """Always use synthetic data and verbatim answers, even if a provider is connected."""
        if not bench_lock.acquire(blocking=False):
            raise HTTPException(409, "A benchmark is already running.")
        try:
            report = evaluate(cfg, api.state.ws.models)
            temp = cfg.data / "evaluation.tmp"
            temp.write_text(json.dumps(report), encoding="utf8")
            temp.replace(cfg.data / "evaluation.json")
            return report
        finally:
            bench_lock.release()

    api.include_router(router)
    api.mount("/static", StaticFiles(directory=STATIC), name="static")
    return api


app = create_app()
