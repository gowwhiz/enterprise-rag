"""One request sees one corpus revision. Generation runs outside the DB transaction."""

import json
import logging
import re
import time
from collections import OrderedDict
from threading import RLock

from .answer import Generator
from .models import Models
from .retrieval import Retriever, decompose, passage, rewrite, words
from .store import Store, identity

LOG = logging.getLogger(__name__)


class ResponseCache:
    def __init__(self, cfg):
        self.local = OrderedDict()
        self.lock = RLock()
        self.redis = None
        if cfg.redis_url:
            import redis

            self.redis = redis.Redis.from_url(
                cfg.redis_url.get_secret_value(), socket_connect_timeout=1, socket_timeout=1
            )

    def get(self, key):
        if self.redis:
            try:
                raw = self.redis.get("kestrel:v1:" + key)
                if raw:
                    return json.loads(raw)
            except Exception:
                LOG.warning("Redis read failed, using memory cache")
        with self.lock:
            if key in self.local:
                ts, value = self.local[key]
                if time.monotonic() - ts < 300:
                    return value

    def put(self, key, value):
        if self.redis:
            try:
                self.redis.setex("kestrel:v1:" + key, 300, json.dumps(value))
                return
            except Exception:
                LOG.warning("Redis write failed, using memory cache")
        with self.lock:
            self.local[key] = (time.monotonic(), value)
            if len(self.local) > 128:
                self.local.popitem(last=False)


class Workspace:
    def __init__(self, cfg, models=None):
        self.cfg = cfg
        self.models = models or Models(cfg)
        self.store = Store(cfg, self.models)
        self.search = Retriever(self.models)
        self.generator = Generator(cfg, self.models)
        self.cache = ResponseCache(cfg)
        if cfg.seed:
            self.store.seed()

    def ask(self, question, collection=None, mode="reranked", k=5, cache=True):
        start = time.perf_counter()
        question = question.strip()
        parts = decompose(question)
        numbers = set()
        sources, selected, seen, groups = [], [], set(), []
        semantic = False
        with self.store.snapshot(collection) as snap:
            cache_id = identity(
                snap.revision,
                collection,
                question,
                mode,
                k,
                self.generator.kind,
                self.cfg.llm_model,
                self.cfg.llm_url,
                str(self.cfg.gguf),
                self.cfg.min_logit,
            )
            if cache and (hit := self.cache.get(cache_id)):
                return hit | {
                    "cache": "exact",
                    "latency_ms": round(1000 * (time.perf_counter() - start), 2),
                    "usage": {},
                }
            for part in parts:
                hits, cached = self.search.retrieve(snap, part, mode, k, cache)
                semantic |= cached
                groups.append(hits)
                if not hits or not words(part):
                    continue
                top = hits[0]
                score = top["scores"]["logit"]
                if score is None:
                    score = self.models.rank(rewrite(part), [passage(top)])[0]
                # Avoid substituting a different incident, version or calendar date.
                numbers = set(re.findall(r"\d+", part))
                if not numbers.issubset(re.findall(r"\d+", passage(top))):
                    continue
                if score >= self.cfg.min_logit and top["id"] not in seen and len(sources) < k:
                    selected.append(len(sources) + 1)
                    seen.add(top["id"])
                    sources.append(top)
            # Round-robin supporting passages across subquestions.
            for pos in range(k):
                for group in groups:
                    if pos < len(group) and group[pos]["id"] not in seen and len(sources) < k:
                        seen.add(group[pos]["id"])
                        sources.append(group[pos])
        # Where the next passage is competitive or supplies context from the
        # same sectioned document, keep it for the verbatim answer or fallback.
        if len(parts) == 1 and selected and len(sources) > 1 and mode == "reranked":
            first, other = sources[:2]
            second = other["scores"]
            similar = (
                first["scores"]["logit"] - second["logit"] <= 2 and (second["cosine"] or 0) >= 0.45
            )
            related = first["doc_id"] == other["doc_id"] and second["logit"] >= -1.5
            if (similar or related) and numbers.issubset(re.findall(r"\d+", passage(other))):
                selected.append(2)
        retrieval_ms = round(1000 * (time.perf_counter() - start), 2)
        claims, kind, usage = self.generator.answer(question, sources, selected)
        result = {
            "question": question,
            "queries": [rewrite(q) for q in parts],
            "mode": mode,
            "claims": claims,
            "sources": sources,
            "generator": kind,
            "usage": usage,
            "cache": "semantic" if semantic else "miss",
            "retrieval_ms": retrieval_ms,
            "latency_ms": round(1000 * (time.perf_counter() - start), 2),
        }
        if cache and kind != "fallback":
            self.cache.put(cache_id, result)
        return result
