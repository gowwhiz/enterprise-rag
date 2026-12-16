"""Each stage exposes its own score. RRF combines ranks, never raw score scales."""

import math
import re
import time
from collections import Counter, defaultdict
from threading import RLock

import numpy as np

from .config import MODES

STOP = set(
    "a an are as at be by can do does for from how i in is it of on or our should that the this to was we what when where which who why with would you".split()
)
EXPAND = {
    "dag": "workflow",
    "oom": "out of memory",
    "pitr": "point in time recovery",
    "dlq": "dead letter queue",
    "slo": "service level objective",
    "db": "database",
    "rto": "recovery time objective",
    "rpo": "recovery point objective",
    "p1": "severity one",
}


def words(text):
    return [s for s in re.findall(r"[^\W_]+", text.casefold()) if s not in STOP]


def rewrite(query):
    terms = " ".join(EXPAND[t] for t in dict.fromkeys(words(query)) if t in EXPAND)
    return " ".join((query + " " + terms).split())


def decompose(question):
    parts = [
        q.strip(" ?")
        for q in re.split(
            r"\?\s+(?:and\s+)?|;\s*|\s+and\s+(?=(?:how|what|who|when|where|why)\b)",
            question,
            flags=re.I,
        )
        if len(words(q)) >= 1
    ]
    return parts[:3] if len(parts) > 1 else [question]


def passage(row):
    return " — ".join(dict.fromkeys(x for x in (row["title"], row["heading"], row["body"]) if x))


class BM25:
    def __init__(self, rows):
        self.freqs = {}
        self.df = Counter()
        self.lengths = {}
        for key, row in rows.items():
            tokens = words(passage(row))
            self.freqs[key] = Counter(tokens)
            self.lengths[key] = len(tokens)
            self.df.update(set(tokens))
        self.n = len(self.freqs)
        self.avg = sum(self.lengths.values()) / max(self.n, 1) or 1

    def search(self, question, limit, k1=1.5, b=0.75):
        idfs = {
            w: math.log(1 + (self.n - self.df[w] + 0.5) / (self.df[w] + 0.5))
            for w in set(words(question))
        }
        out = []
        for key, counts in self.freqs.items():
            factor = k1 * (1 - b + b * self.lengths[key] / self.avg)
            score = sum(
                idf * counts[w] * (k1 + 1) / (counts[w] + factor) for w, idf in idfs.items()
            )
            if score > 0:
                out.append((key, score))
        return sorted(out, key=lambda x: -x[1])[:limit]


def fuse(*lists, constant=60):
    scores = defaultdict(float)
    for ranking in lists:
        for rank, (key, _) in enumerate(ranking, 1):
            scores[key] += 1 / (constant + rank)
    return sorted(scores.items(), key=lambda x: -x[1])


class SemanticCache:
    """Reuse dense candidates for close paraphrases. Always re-score against the new vector."""

    def __init__(self):
        self.items = []
        self.lock = RLock()

    def nearest(self, snap, query, vec, limit):
        scope = (snap.revision, snap.args, sorted(re.findall(r"\d+", query)))
        with self.lock:
            for ts, key, other, pairs in reversed(self.items):
                if time.monotonic() - ts < 300 and key == scope and vec @ other >= 0.985:
                    scores = sorted(((k, float(v @ vec)) for k, v in pairs), key=lambda p: -p[1])
                    return scores[:limit], True
        scores = snap.nearest(vec, 2 * limit)
        # Cache local float arrays only. PostgreSQL evaluates the current vector natively.
        pairs = [
            (k, np.frombuffer(snap.rows()[k]["embedding"], dtype=np.float32)) for k, _ in scores
        ]
        with self.lock:
            self.items = self.items[-63:] + [(time.monotonic(), scope, vec, pairs)]
        return scores[:limit], False


class Retriever:
    def __init__(self, models):
        self.models = models
        self.semantic = SemanticCache()
        self.indices = {}
        self.lock = RLock()

    def retrieve(self, snap, question, mode="reranked", k=5, cache=True):
        if mode not in MODES:
            raise ValueError("Unknown retrieval mode.")
        rows = snap.rows()
        if not rows:
            return [], False
        query = rewrite(question)
        sparse, dense, hit = [], [], False
        if mode != "dense":
            scope = (snap.revision, snap.args)
            with self.lock:
                if scope not in self.indices:
                    self.indices = {s: i for s, i in self.indices.items() if s[0] == scope[0]}
                    self.indices[scope] = BM25(rows)
                index = self.indices[scope]
            sparse = index.search(query, 36)
        if mode != "bm25":
            vec = self.models.encode([query])[0]
            if cache and not snap.store.pg:
                dense, hit = self.semantic.nearest(snap, query, vec, 36)
            else:
                dense = snap.nearest(vec, 36)
        ranking = fuse(sparse, dense)
        if mode == "bm25":
            ranking = sparse
        if mode == "dense":
            ranking = dense
        candidates = ranking[: max(16, k)]
        logits = {}
        if mode == "reranked" and candidates:
            values = self.models.rank(query, [passage(rows[i]) for i, _ in candidates])
            logits = dict(zip([i for i, _ in candidates], values, strict=True))
            candidates.sort(key=lambda pair: -logits[pair[0]])
        output = []
        for key, score in candidates[:k]:
            row = {field: v for field, v in rows[key].items() if field != "embedding"}
            output.append(
                row
                | {
                    "scores": {
                        "bm25": dict(sparse).get(key),
                        "cosine": dict(dense).get(key),
                        "rrf": score if mode in ("hybrid", "reranked") else None,
                        "logit": logits.get(key),
                    }
                }
            )
        return output, hit
