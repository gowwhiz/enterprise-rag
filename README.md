# Kestrel · Enterprise RAG knowledge retrieval

Kestrel helps engineers search runbooks, policies and incident reviews. Ask **“What caused the checkout timeouts in INC-231?”** and follow a numbered citation to the exact passage, the original section and the retrieval scores. Change the search method to see how ranking changes.

The project includes a browser client, a FastAPI service, a reproducible retrieval benchmark and an optional local language model. All 18 included documents are fictional. No employer or customer records are included.

![Kestrel search workspace](docs/workspace.png)

## Run locally

Use **64-bit Python 3.12** and an internet connection for initial setup. Run all commands from the directory containing this README. The CPU demo was tested on Linux x86-64. The first start downloads two checksum-verified ONNX models and their tokenizers, about 47 MB in total. The default installation runs on CPU with SQLite and needs no API key.

### Windows PowerShell

```powershell
.\start.ps1
```

If PowerShell script execution is restricted, run these commands directly.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### macOS or Linux

```bash
sh start.sh
```

Open [the workspace](http://127.0.0.1:8000) after startup. The [interactive API reference](http://127.0.0.1:8000/docs) and [OpenAPI schema](http://127.0.0.1:8000/openapi.json) run on the same port. Stop the server with Ctrl+C. The following Python commands assume the virtual environment is active. You can also replace `python` with `.\.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on macOS and Linux.

## Try it in two minutes

1. Select the missing settlement file question. Click **1** beside the answer and open **View document**. Compare the answer with the recovery procedure.
2. Ask **“What are the RPO and RTO for orders?”** Open **Search details** to see the acronym expansion.
3. Switch **Hybrid + rerank** to **BM25** and ask the same question again. Expand a source to see which scores are available.
4. Ask **“What caused INC-999?”** The sample contains no matching incident. Kestrel should decline to answer.
5. Open **Documents** and upload a Markdown, UTF-8 TXT, DOCX or searchable PDF. Select the collection in **Ask**. Upload a revised file with the same name and check the answer again.
6. Open **Evaluation** and run the benchmark. Expand a missed case to inspect the output and expected phrases. The benchmark uses a separate copy of the fixtures, so workspace edits do not affect it.

![Answer with evidence and ranking scores](docs/answer.png)

## Choose an answer mode

| Mode | Enable | What the user receives |
| --- | --- | --- |
| Cited excerpts | Default | Verbatim passages with references. All processing stays local after model setup. |
| Local generation | Qwen GGUF with llama.cpp | A short generated answer from the top passage, with a source citation and local entailment checks. |
| Chat API | Compatible Chat Completions endpoint | A JSON list of claims with source numbers and supporting quotes. This sends questions and up to five passages to the configured endpoint. |

When a generated answer fails validation or a provider times out, Kestrel displays **Verbatim fallback**. A query with insufficient evidence can return no answer. A fallback and an abstention are different outcomes in the reports.

### Local generation with Docker Compose

Docker Compose includes PostgreSQL with pgvector and Redis. Stop the Python server first if it is using port 8000. Use a recent Docker installation with Compose v2 and BuildKit. In PowerShell, enable the local LLM with the following commands.

```powershell
$env:KESTREL_IMAGE = "generative"
docker compose up --build
```

On macOS or Linux, use `KESTREL_IMAGE=generative docker compose up --build`. The generative target builds llama.cpp and downloads Qwen2.5 1.5B Instruct Q4_K_M plus a DeBERTa entailment model. Allow several GB for build tools, image layers and weights. Use `docker compose down` to stop services and retain the database.

For a smaller Compose installation, run `docker compose up --build` with `KESTREL_IMAGE` unset. To clear that variable in PowerShell, run `Remove-Item Env:KESTREL_IMAGE`. The Compose database and the standalone SQLite database are independent. Only the app port is published to localhost.

### Local generation without Docker

Install a C++ build toolchain suitable for llama-cpp-python. On Windows, the Docker build avoids native compiler setup. In an active Python environment, run the following commands.

```bash
python -m pip install llama-cpp-python==0.3.16
python -m app.local_model
```

Add `RAG_GGUF=models/qwen15.gguf` to a local `.env` file and restart the Python server. Check **System details** for `gguf`. The script verifies each downloaded file by SHA-256. See [architecture and models](docs/architecture.md) for model sources.

### Use a chat endpoint

Copy `.env.example` to `.env` and set `RAG_LLM_URL` to a trusted API base ending in `/v1`, `RAG_LLM_MODEL` to a model available there, and `RAG_LLM_KEY` if required. The endpoint must support `POST /chat/completions` with JSON object output. Leave `RAG_GGUF` unset. The first run in this mode downloads an additional local entailment model. Use only data you are authorized to send to that service.

## What the benchmark measures

The development set has **24 answerable questions and 5 unanswerable questions** over **54 passages in 18 documents**. The numbers below come from [the recorded run](benchmarks/results.json). Similar questions and deliberately confusable documents are included. The same set was used while tuning retrieval and guardrails. It is small and results should be described as development-set measurements.

| Retrieval method | Recall@5 | MRR@5 | nDCG@5 | p95 retrieval time |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 91.7% | 0.781 | 0.817 | 0.18 ms |
| MiniLM vectors | 95.8% | 0.823 | 0.849 | 4.26 ms |
| Hybrid fusion | 95.8% | 0.847 | 0.868 | 3.99 ms |
| Hybrid + cross-encoder | 100.0% | 0.917 | 0.938 | 154.54 ms |

Reranking improved MRR@5 from 0.847 to 0.917, at the cost of additional CPU time. Four queries still had a first relevant result at rank two. The default answers passed **22 of 24 keyword checks** and abstained on **5 of 5** unanswerable questions. The two missed answers were conservative refusals. A correct retrieval does not guarantee a useful answer.

The recorded [local generator run](benchmarks/gguf.json) includes per-question outputs, fallback counts, accepted entailment scores and available token usage. Keyword checks are literal, so paraphrases can miss and longer extracts can pass while including distracting details. The measured p95 covers retrieval within a warm process on SQLite. HTTP, model startup, generation and external services are excluded. Expect small timing differences, especially between the two fast vector-based methods.

![Evaluation dashboard](docs/benchmark.png)

```bash
python -m app.evaluate
python -m app.evaluate --generator --output data/generator-run.json
```

The first command runs the default benchmark and updates the dashboard on refresh. The second uses the configured generator and may incur provider charges. See [the evaluation guide](docs/evaluation.md) for label format and interpretation.

## Import documents

The web uploader handles one document at a time. For batch imports, use the CLI.

```bash
python -m app.cli --folder ./corpus/Runbooks --collection Runbooks
python -m pip install -r requirements-services.txt
python -m app.cli --bucket example-bucket --prefix engineering/ --collection Engineering
```

Replace the example bucket with one you control. The S3 reader uses boto3 credentials, object listing and read access. It prefixes each filename with a stable hash of the bucket and object key. A local folder import reads only the files directly in that directory. Repeated imports skip unchanged files and replace modified files transactionally. Removing an object from the source does not delete it from the workspace.

Use `RAG_SEED=false` before first startup for an empty workspace. Seeding happens once per database. Sample documents deleted in the UI stay deleted. The original uploaded binary is discarded after parsing. Store a separate copy if you need the original file.

## API examples

```powershell
$body = @{ question = "What caused INC-231?"; mode = "reranked"; k = 5 } | ConvertTo-Json
$result = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/ask" -Method Post -ContentType "application/json" -Body $body
$result.claims
$result.sources[0].scores
```

```bash
curl -s http://127.0.0.1:8000/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What caused INC-231?","collection":"Incidents","mode":"reranked","k":5}'
```

| Route | Function |
| --- | --- |
| `GET /health` | Process health after startup |
| `GET /api/workspace` | Model names, document counts, storage and answer mode |
| `GET /api/documents` | List indexed files |
| `POST /api/documents` | Multipart `file` and `collection` |
| `GET /api/documents/{id}` | Parsed text grouped by page and heading |
| `DELETE /api/documents/{id}` | Delete document and its vectors |
| `POST /api/search` | Ranked passages and raw stage scores |
| `POST /api/ask` | Claims, quotes, sources, timings and cache state |
| `GET /api/evaluation` | Latest report or bundled reference run |
| `POST /api/evaluation` | Rebuild the isolated sample benchmark using excerpts |

Search modes are `bm25`, `dense`, `hybrid` and `reranked`. Set `cache` to `false` to bypass response and candidate reuse. Use an integer `k` from 1 to 10. Omit `collection` to search all collections. Each claim’s `source` is a one-based index into the response’s `sources` array.

## Development and verification

```bash
python -m app.models
python -m unittest discover -v
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
python -m tests.browser
```

The browser suite starts a private server against a fresh temporary database. It checks search modes, citations, PDF page references, uploads, deletion, JSON downloads and responsive layouts. Use `CHROMIUM_PATH` for a system Chromium binary.

The PostgreSQL and Redis integration test runs when both `TEST_DATABASE_URL` and `TEST_REDIS_URL` are set. Use **disposable test services** and install `requirements-services.txt` first. The test writes sample data. The GitHub Actions workflow provisions test services, checks formatting, runs retrieval tests, uploads a report and smoke-tests the default Compose stack.

## Operating boundaries

This is a single-workspace reference application for local use. Use synthetic or approved documents. The default localhost setup has no authentication. Set `RAG_TOKEN` to require a shared bearer token on `/api/*`. The browser keeps it in session storage. All token holders have the same permissions, including deletion. Collection filters organize search results and provide no user-level isolation.

Before a shared deployment, add identity and document-level authorization, isolate parsing workers, control request sizes at the proxy, configure TLS and request limits, set backups and retention rules, and test under realistic load. The current BM25 implementation scans an in-memory index and exact vector search targets modest corpora. See [implementation notes](docs/architecture.md) for scaling considerations.
