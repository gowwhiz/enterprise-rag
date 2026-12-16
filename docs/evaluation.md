# Reproducing and interpreting the evaluation

## Setup

Run `python -m app.evaluate` from the project root. This creates a fresh temporary SQLite database using only `corpus/`. The service disables candidate and response caching. BM25 statistics may be reused within the run. The UI reruns this same examination even when an LLM is configured for interactive use.

Run `python -m app.evaluate --generator --output data/generator-run.json` with an LLM configured to exercise the complete generation path. Verify that `answers.generator` reports `gguf` or `chat`. Only the second command can call an external generator. The optional native run included here used Qwen2.5 1.5B Instruct Q4_K_M on CPU.

## Reading the results

| Measure | Interpretation |
| --- | --- |
| Recall@5 | For each question, fraction of all labeled relevant passages returned in the top five, averaged across questions |
| MRR@5 | Mean reciprocal rank of the first relevant passage, zero for a miss |
| nDCG@5 | Binary relevance discounted by log base two of rank plus one, normalized against the best possible order |
| p95 | 95th percentile of retrieval time in milliseconds across the answerable cases |
| Answer keyword checks | All required phrases occur in the response, case-insensitively |
| Verified quotes | The quoted span appears in the cited passage |
| Correct abstentions | The question has no labeled evidence and the service returned no claims |
| Mean accepted entailment | Average of the minimum per-sentence score for each accepted generated claim. Excludes rejected drafts, verbatim excerpts and abstentions |

The input consists of 24 positive cases, including two with multiple relevant passages, and five negative cases. Retrieval metrics exclude the negatives. The first four ranking runs use each complete question. The separate answer evaluation exercises the full request path, including query decomposition and evidence checks.

## Results worth investigating

- The cross-encoder moved relevant passages into the top five for every positive question. Four questions still placed a relevant passage second. For example, a question about the cause of duplicate adjustments retrieved the impact before the cause.
- The default settings abstained on two answerable paraphrases about historical Airflow runs and queue backlog. Their best passages passed the rank test but fell below the answer threshold. Lowering that threshold may also increase unsupported answers.
- The extractive run passed 22 of 24 phrase checks. The local GGUF run passed 17 of 24 and used verbatim fallback nine times. It accepted 13 generated claims, with mean accepted entailment of 0.910. Some generated answers omitted a required step or paraphrased a phrase. A high entailment score can coexist with an incomplete answer.
- Both runs declined all five unsupported questions. Five examples are too few to estimate behavior across unknown topics.

Compare [results.json](../benchmarks/results.json) with [gguf.json](../benchmarks/gguf.json) for per-question evidence. The checked-in timing values are from individual CPU runs. They do not measure concurrent users or production traffic.

## Adding labels

Edit [questions.json](../benchmarks/questions.json) in a development branch. Each positive row has a question, relevant passage keys and the phrases that must appear in the answer.

```json
{
  "question": "Who approves a production rollback?",
  "relevant": ["rollback:0"],
  "expected": ["incident commander"]
}
```

A passage key concatenates the file stem, a colon and a zero-based chunk position. Use distinct file stems in the sample corpus. Recheck positions after any chunking change. Use empty arrays for both labels on negative cases. Keep a separate holdout set for a future generalization estimate. For higher-stakes evaluation, add independent human relevance judgments and check correctness, completeness and appropriate refusal separately.

## Rehearsing a technical walkthrough

1. Show how a known incident number helps lexical search and a paraphrase benefits from embeddings.
2. Open Search details and show the individual source scores. Explain why reciprocal rank fusion operates on ranks.
3. Change the method in the same session. Explain why reranking costs more CPU time and where it improves ranking.
4. Walk through an unanswerable question and an answerable question that was declined. Discuss the tradeoff between coverage and unsupported answers.
5. Replace a document and repeat the same question. Explain the transaction and revision-aware cache keys.

A precise description of the measured improvement is “On a 24-question synthetic development set, cross-encoder reranking raised MRR@5 from 0.847 to 0.917 over hybrid retrieval.” State the dataset size and baseline whenever citing these numbers.
