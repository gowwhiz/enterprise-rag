import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import MODES
from app.main import create_app
from app.models import Models
from app.service import Workspace
from tests.test_core import config


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.cfg = config(data=Path(cls.temp.name), seed=True, token="test-workspace")
        cls.models = Models(cls.cfg)
        cls.w = Workspace(cls.cfg, cls.models)
        cls.client = TestClient(create_app(cls.cfg, cls.w))
        cls.client.__enter__()
        cls.client.headers["Authorization"] = "Bearer test-workspace"

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.temp.cleanup()

    def test_workspace_scope(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(
            self.client.get(
                "/api/documents", headers={"Authorization": "Bearer invalid"}
            ).status_code,
            401,
        )
        self.assertIn("Ask Kestrel", self.client.get("/").text)
        self.assertEqual(self.client.get("/api/workspace").json()["dimension"], 384)

    def test_retrieval_strategies(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                payload = {
                    "question": "What caused checkout timeouts in INC-231?",
                    "mode": mode,
                    "k": 3,
                }
                data = self.client.post("/api/search", json=payload).json()["sources"]
                self.assertTrue(any(d["name"] == "inc-231.md" for d in data))
                self.assertLessEqual(len(data), 3)
                self.assertNotIn("embedding", data[0])

    def test_filter(self):
        data = self.client.post(
            "/api/search", json={"question": "what is a rollback?", "collection": "Policies"}
        ).json()
        self.assertTrue(data["sources"])
        self.assertTrue(all(r["collection"] == "Policies" for r in data["sources"]))

    def test_ask_cites_relevant_source(self):
        question = "What are the RPO and RTO for orders?"
        result = self.client.post("/api/ask", json={"question": question}).json()
        self.assertIn("45 minutes", result["claims"][0]["answer"])
        for c in result["claims"]:
            self.assertIn(c["quote"], result["sources"][c["source"] - 1]["body"])

    def test_unsupported(self):
        for q in ["Where is the London office?", "What caused INC-999?"]:
            self.assertEqual(self.w.ask(q)["generator"], "abstained")

    def test_multi_question(self):
        result = self.w.ask("What caused INC-231? How often should we send SEV-1 updates?")
        self.assertEqual(len(result["queries"]), 2)
        self.assertEqual(len(result["claims"]), 2)
        self.assertEqual({x["name"] for x in result["sources"][:2]}, {"inc-231.md", "severity.md"})

    def test_validation(self):
        for body in [
            {"question": "?" * 601},
            {"question": "  "},
            {"question": "ABC", "k": 0},
            {"question": "ABC", "collection": "invalid"},
            {"question": "ABC", "mode": "bad"},
        ]:
            self.assertEqual(self.client.post("/api/ask", json=body).status_code, 422)
        self.assertEqual(
            self.client.post("/api/documents", files={"file": ("foo.zip", b"bad")}).status_code, 422
        )

    def test_upload_replace_cache_delete(self):
        def send(data):
            return self.client.post(
                "/api/documents",
                files={"file": ("guide.md", data)},
                data={"collection": "Policies"},
            ).json()

        doc = send(b"# Tea policy\nTea breaks last 20 minutes.")
        self.assertEqual(doc["status"], "created")
        self.assertEqual(send(b"# Tea policy\nTea breaks last 20 minutes.")["status"], "unchanged")
        q = "How long are tea breaks?"
        self.assertEqual(self.w.ask(q)["cache"], "miss")
        self.assertEqual(self.w.ask(q)["cache"], "exact")
        self.assertEqual(send(b"# Tea policy\nTea breaks last 15 minutes.")["status"], "updated")
        result = self.w.ask(q)
        self.assertEqual(result["cache"], "miss")
        self.assertIn("15 minutes", result["claims"][0]["answer"])
        path = "/api/documents/" + doc["id"]
        self.assertEqual(self.client.get(path).json()["passages"], 1)
        self.assertEqual(self.client.delete(path).status_code, 200)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertFalse(any(s["doc_id"] == doc["id"] for s in self.w.ask(q)["sources"]))

    def test_failed_replacement_preserves_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Workspace(config(data=Path(tmp)), self.models)
            doc = w.store.upsert("test.md", b"first version", "Runbooks")
            with self.assertRaises(ValueError):
                w.store.upsert("test.md", b"", "Runbooks")
            self.assertEqual(w.store.document(doc["id"])["content"][0]["body"], "first version")

    def test_semantic_cache_recomputes_scores(self):
        q = "How long are application logs kept"
        self.w.ask(q, collection="Policies")
        result = self.w.ask(q + " ", k=4, collection="Policies")
        self.assertEqual(result["cache"], "semantic")
        self.assertEqual(len(result["sources"]), 4)

    def test_deleted_seed_stays_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config(data=Path(tmp), seed=True)
            w = Workspace(cfg, self.models)
            doc = w.store.documents()[0]
            w.store.delete(doc["id"])
            self.assertIsNone(Workspace(cfg, self.models).store.document(doc["id"]))

    @unittest.skipUnless(
        os.getenv("TEST_DATABASE_URL") and os.getenv("TEST_REDIS_URL"),
        "needs test PostgreSQL and Redis",
    )
    def test_postgres_and_redis(self):
        cfg = config(
            data=Path(self.temp.name),
            seed=True,
            database_url=os.environ["TEST_DATABASE_URL"],
            redis_url=os.environ["TEST_REDIS_URL"],
        )
        first = Workspace(cfg, self.models)
        q = "What caused the checkout timeouts in INC-231?"
        self.assertEqual(first.ask(q)["sources"][0]["name"], "inc-231.md")
        second = Workspace(cfg, self.models)
        self.assertEqual(second.ask(q)["cache"], "exact")
        row = first.store.upsert("cache-buster.txt", b"Fresh version.", "Engineering")
        self.assertEqual(second.ask(q)["cache"], "miss")
        self.assertTrue(second.store.delete(row["id"]))

    def test_browser_write_from_another_origin_is_blocked(self):
        res = self.client.post(
            "/api/documents",
            headers={"Sec-Fetch-Site": "cross-site"},
            files={"file": ("untrusted.txt", b"sample")},
        )
        self.assertEqual(res.status_code, 403)
