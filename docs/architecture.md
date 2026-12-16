# Architecture

Kestrel is one Python process serving a static client and a synchronous FastAPI API. CPU inference takes place in ONNX Runtime. Uploads are committed only after all embeddings are ready. Reads use a consistent database snapshot. Generation runs after the read transaction closes.

```mermaid
flowchart TD
    A["File upload or batch import"] --> B["Parse pages and headings"]
    B --> C["Split passages and embed"]
    C --> D[("SQLite or PostgreSQL")]
    Q["Question and collection"] --> R["Check revision and exact cache"]
    R -->|Hit| U["Cited response"]
    R -->|Miss| W["Expand and split question"]
    W --> S["BM25"]
    W --> V["Cosine similarity"]
    D --> S
    D --> V
    S --> F["Reciprocal rank fusion"]
    V --> F
    F --> X["Cross-encoder"]
    X --> H{"Enough evidence?"}
    H -->|No| Z["Abstain"]
    H -->|Yes| G["Extract or generate"]
    G --> T["Validate sources and claims"]
    T --> U
```

## Implementation map

| File | Responsibility |
| --- | --- |
| `app/main.py` | HTTP routes, request validation, workspace token and static assets |
| `app/config.py` | Environment settings, collection names and index version |
| `app/ingest.py` | Text extraction, section boundaries and chunking |
| `app/models.py` | Pinned file hashes, tokenization, embeddings, rank scores and entailment |
| `app/store.py` | Schema, atomic writes, revision control and vector queries |
| `app/retrieval.py` | Query rewriting, BM25, vector candidate reuse, RRF and reranking |
| `app/service.py` | Multi-question orchestration, answer eligibility and exact result cache |
| `app/answer.py` | Verbatim evidence, local inference, chat API and quote checks |
| `app/evaluate.py` | Isolated development set, rank metrics, timings and answer checks |
| `app/cli.py` | Folder and S3 imports |
| `app/local_model.py` | Optional local generator download |
| `app/static/` | Browser interface with no frontend build step |

## Ingestion choices

A stable document identifier is computed from the collection and case-folded filename. The index fingerprint includes file bytes and a version string. An unchanged import returns immediately. Changing a file prepares new embeddings for that document only. The database transaction replaces its passages, updates metadata and changes the revision. A deletion cascades through its passages.

Text is divided by PDF page and Markdown or DOCX heading. Long sections use sentence boundaries and adjacent sentence embedding similarity. After at least 300 characters, a cosine similarity below 0.34 starts a new passage. The maximum passage length is 650 characters. Recursive splitting handles long sentences. Tokenizers truncate at 256 input tokens for embedding and 512 for pair models. Unusually dense text or code can still exceed that budget.

The upload limits are 8 MiB, 100 PDF pages, 300,000 extracted characters and 500 passages. DOCX table rows follow paragraphs. Physical page numbers are available for PDF. Text, Markdown and DOCX use logical page 1. Scan-only PDFs require OCR outside this project.

## Retrieval

1. The service optionally splits a compound question into up to three queries and expands common acronyms such as RTO and DLQ. The expansion is deterministic and visible in Search details.
2. BM25 uses document length normalization with `k1 = 1.5` and `b = 0.75`. The dense encoder produces a normalized 384-dimensional vector by pooling non-padding tokens. The two retrievers each return up to 36 candidates.
3. For hybrid retrieval, reciprocal rank fusion adds `1 / (60 + rank)` for each list containing a candidate. Rank starts at one. A passage appearing high on both lists gains weight regardless of the scale of each score.
4. The optional cross-encoder jointly scores the query and each of the top 16 fused passages. The service returns up to ten passages. The raw model logit measures relevance on an arbitrary scale.
5. The answer path checks the leading passage for each subquestion and interleaves additional sources. The default relevance threshold is a logit of -4. A number present in a question must occur in the lead passage or its metadata. These are conservative heuristics. A date or unrelated numeral can still cause a mismatch. Even when ranking by BM25 alone, the answer endpoint applies a relevance check to the leading candidate. The search endpoint returns the unmodified selected ranking.

## Storage and cache behavior

The local database stores float32 vectors as blobs. Cosine similarity is the dot product of normalized vectors. PostgreSQL stores `vector(384)` and uses pgvector's cosine distance operator. Both perform exact scans. The PostgreSQL connection needs the vector extension available. Provision it separately if the application role cannot create extensions.

A bounded in-process BM25 index is keyed by revision and collection. The exact response cache lasts five minutes and includes the revision, query, retrieval settings and generator configuration. The SQLite path can also reuse up to 72 dense candidates for a similar query within the same revision, collection and numeric context. It requires cosine similarity of at least 0.985 and recomputes scores against the new vector. It never reuses a generated claim solely because two vectors are close.

Redis is optional for exact results. The client falls back to an in-memory cache if Redis is unavailable. Changing the corpus makes old entries unreachable by new queries. Previous plaintext values can remain in cache until expiration or eviction. The in-memory candidate cache is bounded by entry count. For sensitive data, define explicit purge and retention policies.

## Generation and verification

The default path quotes eligible source text directly. Close alternatives or a related passage from the same document can accompany the first excerpt. The local GGUF generator uses a single leading passage for a concise response. Multi-part requests with several selected answers can use the verbatim fallback. The chat API receives up to five sources and must supply a source number and exact quote for every claim.

For generated text, the service validates the source index, quote membership, numeric consistency and lexical overlap. It checks each sentence with a local natural language inference model. A minimum entailment score below 0.65 triggers a fallback. Entailment scores are model judgments and can miss a misleading or incomplete claim. Review the cited passage before acting on an answer.

### Model sources

| Purpose | Source |
| --- | --- |
| Embeddings | [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) |
| Ranking | [cross-encoder/ms-marco-MiniLM-L-6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-6-v2) |
| Entailment | [cross-encoder/nli-deberta-v3-xsmall](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall) |
| Local generation | [Qwen2.5 1.5B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) |

The repository contains download code and hashes. Model weights are downloaded separately. Review the applicable upstream model terms before redistributing weights. A hash mismatch stops installation. If the upstream repository changes, review the new artifact and evaluate it before changing a hash or rebuilding vectors.

## Scaling beyond the demonstration

Measure indexing throughput and query latency with representative documents before changing the stack. The current implementation loads matching passages for BM25 and opens a connection per operation. At greater scale, move sparse search to a persistent inverted index, introduce connection pooling and asynchronous ingestion, and evaluate a pgvector HNSW index against exact search. Keep metadata and permissions attached to every retrieval path and every cache key. Preserve an exact baseline to detect recall losses after changes.
