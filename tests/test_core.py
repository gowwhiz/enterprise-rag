import json
import math
import unittest
from io import BytesIO
from unittest.mock import patch

import numpy as np
from docx import Document
from pypdf import PdfWriter

from app.answer import Generator, check_claims
from app.config import Settings
from app.evaluate import relevance_metrics
from app.ingest import chunks, extract, split_long
from app.retrieval import BM25, decompose, fuse, rewrite
from app.service import ResponseCache


def config(**kwargs):
    return Settings(
        _env_file=None,
        **(
            {
                "token": None,
                "database_url": None,
                "redis_url": None,
                "gguf": None,
                "llm_url": "",
                "llm_model": "",
                "llm_key": None,
                "seed": False,
            }
            | kwargs
        ),
    )


class DummyEmbeddings:
    def encode(self, texts):
        return np.eye(len(texts), dtype=np.float32)


class IngestTests(unittest.TestCase):
    def test_markdown_pages(self):
        self.assertEqual(
            chunks(["# One\nalpha\n## Two\nbeta", "gamma"], DummyEmbeddings()),
            [(1, "One", "alpha"), (1, "Two", "beta"), (2, "", "gamma")],
        )

    def test_topic_boundary(self):
        text = "A" * 315 + ". " + "B" * 315 + ". " + "C" * 250 + "."
        rows = chunks([text], DummyEmbeddings())
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(len(r[2]) <= 650 for r in rows))

    def test_long_token_is_not_lost(self):
        raw = "x" * 4000
        self.assertEqual("".join(split_long(raw)), raw)

    def test_docx(self):
        doc = Document()
        doc.add_heading("Guide", 1)
        doc.add_paragraph("Review the queue.")
        stream = BytesIO()
        doc.save(stream)
        self.assertIn("# Guide\nReview", extract("guide.docx", stream.getvalue())[0])

    def test_empty_pdf_and_invalid_inputs(self):
        pdf = PdfWriter()
        pdf.add_blank_page(width=100, height=100)
        stream = BytesIO()
        pdf.write(stream)
        for name, data in [
            ("blank.pdf", stream.getvalue()),
            ("test.csv", b"abc"),
            ("empty.txt", b" "),
            ("broken.md", b"\xff"),
            ("a.txt", b"\0hello"),
        ]:
            with self.assertRaises(ValueError):
                extract(name, data)


class RetrievalTests(unittest.TestCase):
    def test_bm25(self):
        rows = {
            1: dict(title="one", heading="", body="pool pool pool"),
            2: dict(title="two", heading="", body="queue pool"),
        }
        self.assertEqual(BM25(rows).search("pool", 2)[0][0], 1)
        self.assertEqual(BM25(rows).search("unseen", 2), [])

    def test_fusion_independent_of_score_scale(self):
        fused = fuse([("a", 1000), ("b", 2)], [("b", 0.9), ("c", 0.7)])
        self.assertEqual(fused[0][0], "b")
        self.assertAlmostEqual(fused[0][1], 1 / 61 + 1 / 62)

    def test_expansion(self):
        self.assertIn("recovery time objective", rewrite("What is the RTO?"))
        self.assertEqual(len(decompose("What caused delays? And how can we recover?")), 2)
        self.assertEqual(len(decompose("What are the RPO and RTO?")), 1)

    def test_binary_metrics(self):
        m = relevance_metrics(["a", "b", "c"], ["b", "d"])
        self.assertEqual(m["recall"], 0.5)
        self.assertEqual(m["mrr"], 0.5)
        self.assertAlmostEqual(m["ndcg"], (1 / math.log2(3)) / (1 + 1 / math.log2(3)))
        self.assertEqual(relevance_metrics([], ["a"])["mrr"], 0.0)

    def test_cache_expiry(self):
        cache = ResponseCache(config())
        with patch("app.service.time.monotonic", side_effect=[1, 2, 305]):
            cache.put("q", {"answer": "first"})
            self.assertIsNotNone(cache.get("q"))
            self.assertIsNone(cache.get("q"))


class GenerationTests(unittest.TestCase):
    sources = [{"body": "Restore backups every 30 days.", "title": "Guide"}]
    valid = {"source": 1, "answer": "Restore backups every 30 days.", "quote": sources[0]["body"]}

    def test_quote_guard(self):
        for change in (
            {"quote": "Make up the evidence."},
            {"source": 0},
            {"source": 2},
            {"answer": "Restore backups every 60 days."},
            {"source": True},
        ):
            with self.assertRaises(ValueError):
                check_claims(json.dumps({"claims": [self.valid | change]}), self.sources)

    @patch("app.answer.httpx.post")
    def test_chat_response(self, post):
        post.return_value.raise_for_status.return_value.json.return_value = {
            "choices": [{"message": {"content": json.dumps({"claims": [self.valid]})}}],
            "usage": {"prompt_tokens": 24, "completion_tokens": 16},
        }
        g = Generator(config(llm_url="http://localhost/v1", llm_model="test"))
        claims, kind, usage = g.answer("How often?", self.sources, [1])
        self.assertEqual((kind, claims), ("chat", [self.valid]))
        self.assertEqual(usage["prompt_tokens"], 24)

    @patch("app.answer.httpx.post", side_effect=TimeoutError)
    def test_failure_preserves_citations(self, post):
        g = Generator(config(llm_url="http://localhost/v1", llm_model="test"))
        self.assertEqual(g.answer("How often?", self.sources, [1])[1], "fallback")
        self.assertEqual(g.answer("Unknown?", [], [])[1], "abstained")
        post.assert_called_once()

    @patch("app.answer.httpx.post")
    def test_entailment_rejection(self, post):
        from unittest.mock import Mock

        verifier = Mock()
        verifier.entailment.return_value = 0.13
        post.return_value.raise_for_status.return_value.json.return_value = {
            "choices": [{"message": {"content": json.dumps({"claims": [self.valid]})}}]
        }
        g = Generator(config(llm_url="http://localhost/v1", llm_model="test"), verifier)
        self.assertEqual(g.answer("How often?", self.sources, [1])[1], "fallback")
        verifier.entailment.assert_called_once()

    def test_s3_pagination_and_collision_prevention(self):
        import sys
        from unittest.mock import Mock

        from app.cli import s3_objects

        boto3 = Mock()
        client = boto3.client.return_value
        client.get_paginator.return_value.paginate.return_value = [
            {"Contents": [{"Key": "a/one.txt", "Size": 1}, {"Key": "ignore.bmp", "Size": 1}]},
            {"Contents": [{"Key": "b/one.txt", "Size": 1}]},
        ]
        client.get_object.side_effect = [{"Body": BytesIO(b"a")}, {"Body": BytesIO(b"b")}]
        with patch.dict(sys.modules, {"boto3": boto3}):
            pairs = list(s3_objects("example", ""))
        self.assertEqual([p[1] for p in pairs], [b"a", b"b"])
        self.assertNotEqual(pairs[0][0], pairs[1][0])
