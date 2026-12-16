"""Evaluate a clean, isolated copy of the synthetic fixture. Caches are bypassed."""

import argparse
import json
import math
import statistics
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from .config import MODES, ROOT, Settings
from .service import Workspace

BENCH = ROOT / "benchmarks"


def relevance_metrics(ranked, relevant, k=5):
    relevant = set(relevant)
    if not relevant:
        raise ValueError("Evaluate unanswerable questions separately.")
    ranks = [idx for idx, key in enumerate(ranked[:k], 1) if key in relevant]
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
    return {
        "recall": len(ranks) / len(relevant),
        "mrr": 1 / ranks[0] if ranks else 0.0,
        "ndcg": sum(1 / math.log2(i + 1) for i in ranks) / ideal,
    }


def passage_key(row):
    return f"{Path(row['name']).stem}:{row['position']}"


def evaluate(cfg, models=None, use_generator=False):
    cases = json.loads((BENCH / "questions.json").read_text(encoding="utf8"))
    with tempfile.TemporaryDirectory() as temp:
        overrides = dict(data=Path(temp), seed=True, database_url=None, redis_url=None, token=None)
        if not use_generator:
            overrides.update(gguf=None, llm_url="", llm_model="", llm_key=None)
        w = Workspace(cfg.model_copy(update=overrides), models)
        with w.store.snapshot() as snap:
            ids = {passage_key(r) for r in snap.rows().values()}
            if not all(set(c["relevant"]) <= ids for c in cases):
                raise ValueError("A benchmark label has no matching passage.")
            report = dict(
                created=datetime.now(UTC).isoformat(),
                k=5,
                documents=len(w.store.documents()),
                passages=len(ids),
                questions=sum(bool(c["relevant"]) for c in cases),
                negatives=sum(not c["relevant"] for c in cases),
                modes={},
            )
            for mode in MODES:
                times, metrics, details = [], [], []
                for c in cases:
                    if not c["relevant"]:
                        continue
                    start = time.perf_counter()
                    hits, _ = w.search.retrieve(snap, c["question"], mode, 5, cache=False)
                    times.append((time.perf_counter() - start) * 1000)
                    ranked = [passage_key(r) for r in hits]
                    m = relevance_metrics(ranked, c["relevant"])
                    metrics.append(m)
                    details.append(
                        {
                            "question": c["question"],
                            "ranked": ranked,
                            "relevant": c["relevant"],
                            **m,
                        }
                    )
                row = {k: round(statistics.mean(m[k] for m in metrics), 5) for k in metrics[0]}
                row["p95_ms"] = round(float(np.percentile(times, 95)), 2)
                report["modes"][mode] = row | {"details": details}
        answers = []
        for c in cases:
            result = w.ask(c["question"], cache=False)
            claims = result["claims"]
            text = " ".join(item["answer"] for item in claims)
            quoted = [
                item["quote"] in result["sources"][item["source"] - 1]["body"] for item in claims
            ]
            passed = (
                all(phrase.casefold() in text.casefold() for phrase in c["expected"])
                if c["relevant"]
                else not claims
            )
            answers.append(
                dict(
                    question=c["question"],
                    answerable=bool(c["relevant"]),
                    passed=passed,
                    expected=c["expected"],
                    answer=text,
                    quotes=quoted,
                    generator=result["generator"],
                    usage=result["usage"],
                    entailment=[
                        c.get("entailment") for c in claims if c.get("entailment") is not None
                    ],
                )
            )
        quotes = [q for a in answers for q in a["quotes"]]
        nli = [score for a in answers for score in a["entailment"]]
        report["answers"] = {
            "generator": w.generator.kind,
            "keyword_passes": sum(a["passed"] and a["answerable"] for a in answers),
            "correct_abstentions": sum(a["passed"] and not a["answerable"] for a in answers),
            "mean_accepted_entailment": round(statistics.mean(nli), 4) if nli else None,
            "generated_claims": len(nli),
            "verified_quotes": sum(quotes),
            "total_quotes": len(quotes),
            "fallbacks": sum(a["generator"] == "fallback" for a in answers),
            "details": answers,
        }
        return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--generator", action="store_true", help="Use the configured LLM. Calls may incur costs."
    )
    p.add_argument("--output", type=Path, default=None)
    args = p.parse_args()
    cfg = Settings()
    args.output = args.output or cfg.data / "evaluation.json"
    result = evaluate(cfg, use_generator=args.generator)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    for mode, m in result["modes"].items():
        print(
            f"{mode:10} Recall@5 {m['recall']:.3f}  MRR@5 {m['mrr']:.3f}  nDCG@5 {m['ndcg']:.3f}  p95 {m['p95_ms']:.1f} ms"
        )
    print({k: v for k, v in result["answers"].items() if k != "details"})


if __name__ == "__main__":
    main()
