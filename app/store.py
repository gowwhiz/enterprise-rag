"""SQLite for the portable demo, PostgreSQL with native pgvector search for Compose."""

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from .config import COLLECTIONS, CORPUS, INDEX_VERSION
from .ingest import chunks, extract


def identity(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def vector_literal(v):
    return "[" + ",".join(map(str, v.tolist())) + "]"


class Store:
    def __init__(self, cfg, models):
        self.cfg, self.models = cfg, models
        cfg.data.mkdir(parents=True, exist_ok=True)
        self.pg = bool(cfg.database_url)
        with self.session() as db:
            if self.pg:
                db.execute("CREATE EXTENSION IF NOT EXISTS vector")
            db.execute("""CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, title TEXT NOT NULL,
                collection TEXT NOT NULL, checksum TEXT NOT NULL,
                updated TEXT NOT NULL, size INTEGER NOT NULL, passages INTEGER NOT NULL)""")
            dtype = "vector(384)" if self.pg else "BLOB"
            db.execute(f"""CREATE TABLE IF NOT EXISTS passages (
                id TEXT PRIMARY KEY, doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                position INTEGER NOT NULL, page INTEGER NOT NULL, heading TEXT NOT NULL,
                body TEXT NOT NULL, embedding {dtype} NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS doc_passages ON passages(doc_id)")
            db.execute("CREATE TABLE IF NOT EXISTS state (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
            db.execute("INSERT INTO state VALUES ('revision','initial') ON CONFLICT(k) DO NOTHING")

    @contextmanager
    def session(self):
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row

            db = psycopg.connect(self.cfg.database_url.get_secret_value(), row_factory=dict_row)
        else:
            db = sqlite3.connect(self.cfg.data / "kestrel.sqlite3", timeout=15)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def sql(self, db, query, args=()):
        return db.execute(query.replace("?", "%s") if self.pg else query, args)

    def seed(self):
        with self.session() as db:
            if db.execute("SELECT v FROM state WHERE k='seeded'").fetchone():
                return
        for path in sorted(CORPUS.glob("*/*.md")):
            self.upsert(path.name, path.read_bytes(), path.parent.name)
        with self.session() as db:
            db.execute("INSERT INTO state VALUES ('seeded','1') ON CONFLICT(k) DO NOTHING")

    def upsert(self, name, data, collection):
        name = Path(name.replace("\\", "/")).name.strip()
        if (
            collection not in COLLECTIONS
            or not name
            or len(name) > 180
            or any(ord(c) < 32 for c in name)
        ):
            raise ValueError("Invalid filename or collection.")
        doc_id = identity(collection, name.casefold())[:24]
        checksum = identity(INDEX_VERSION, hashlib.sha256(data).hexdigest())
        with self.session() as db:
            prev = self.sql(db, "SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
            if prev and prev["checksum"] == checksum:
                return dict(prev) | {"status": "unchanged"}
        pages = extract(name, data)
        title = Path(name).stem.replace("-", " ").replace("_", " ").title()[:120]
        first = re.match(r"^#\s+([^\n]+)", pages[0].strip())
        if first:
            title = first[1].strip()[:120]
        parts = chunks(pages, self.models)
        vectors = self.models.encode(
            [f"{title} {h if h != title else ''}\n{b}" for _, h, b in parts]
        )
        now = datetime.now(UTC).isoformat()
        row = dict(
            id=doc_id,
            name=name,
            title=title,
            collection=collection,
            checksum=checksum,
            updated=now,
            size=len(data),
            passages=len(parts),
        )
        # Embedding errors happen before the transaction. Readers never see a partial file.
        with self.session() as db:
            self.sql(
                db,
                """INSERT INTO documents VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                name=excluded.name, title=excluded.title, checksum=excluded.checksum, updated=excluded.updated,
                size=excluded.size, passages=excluded.passages""",
                tuple(row.values()),
            )
            self.sql(db, "DELETE FROM passages WHERE doc_id=?", (doc_id,))
            last = "?::vector" if self.pg else "?"
            for i, ((page, heading, body), vec) in enumerate(zip(parts, vectors, strict=True)):
                self.sql(
                    db,
                    f"INSERT INTO passages VALUES (?,?,?,?,?,?,{last})",
                    (
                        f"{doc_id}-{i}",
                        doc_id,
                        i,
                        page,
                        heading,
                        body,
                        vector_literal(vec) if self.pg else vec.tobytes(),
                    ),
                )
            self.bump(db)
        return row | {"status": "updated" if prev else "created"}

    def bump(self, db):
        import uuid

        self.sql(db, "UPDATE state SET v=? WHERE k='revision'", (uuid.uuid4().hex,))

    def delete(self, doc_id):
        with self.session() as db:
            deleted = self.sql(db, "DELETE FROM documents WHERE id=?", (doc_id,)).rowcount
            if deleted:
                self.bump(db)
            return bool(deleted)

    def documents(self):
        with self.session() as db:
            return [
                dict(row)
                for row in db.execute("SELECT * FROM documents ORDER BY updated DESC, name")
            ]

    def document(self, doc_id):
        with self.session() as db:
            doc = self.sql(db, "SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
            if doc:
                rows = self.sql(
                    db,
                    "SELECT page, heading, body FROM passages WHERE doc_id=? ORDER BY position",
                    (doc_id,),
                )
                return dict(doc) | {"content": [dict(r) for r in rows]}

    @contextmanager
    def snapshot(self, collection=None):
        with self.session() as db:
            db.execute(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY" if self.pg else "BEGIN"
            )
            rev = db.execute("SELECT v FROM state WHERE k='revision'").fetchone()["v"]
            yield Snapshot(self, db, rev, collection)


class Snapshot:
    def __init__(self, store, db, rev, collection):
        self.store, self.db, self.revision = store, db, rev
        self.where = " WHERE d.collection = ?" if collection else ""
        self.args = (collection,) if collection else ()
        self._rows = None

    def rows(self):
        if self._rows is None:
            emb = "" if self.store.pg else ",p.embedding"
            query = f"""SELECT p.id, p.doc_id, p.position, p.page, p.heading, p.body,
                d.name, d.title, d.collection {emb} FROM passages p JOIN documents d ON p.doc_id=d.id"""
            result = self.store.sql(self.db, query + self.where + " ORDER BY p.id", self.args)
            self._rows = {r["id"]: dict(r) for r in result}
        return self._rows

    def nearest(self, vector, limit):
        if self.store.pg:
            query = (
                """SELECT p.id, 1 - (p.embedding <=> ?::vector) AS score
                FROM passages p JOIN documents d ON p.doc_id=d.id"""
                + self.where
            )
            result = self.store.sql(
                self.db,
                query + " ORDER BY score DESC, p.id LIMIT ?",
                (vector_literal(vector), *self.args, limit),
            )
            return [(r["id"], float(r["score"])) for r in result]
        scores = [
            (key, float(np.frombuffer(row["embedding"], dtype=np.float32) @ vector))
            for key, row in self.rows().items()
        ]
        return sorted(scores, key=lambda p: -p[1])[:limit]
