# Folio

Ask questions across PDF, Word, Markdown and plain text files. Follow a citation to the highlighted passage and check the surrounding text. A fictional study workspace comes ready to explore.

[Watch the 32-second walkthrough](docs/demo.mp4) · [Chat](docs/chat.png) · [Evidence viewer](docs/evidence.png) · [Mobile](docs/mobile.png) · [AWS design](docs/production.md)

![Folio workspace with three sample files and suggested questions](docs/home.png)

## Run locally

Use Python 3.11, a current browser and an internet connection for the initial install. Run these commands from the project root in PowerShell.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m folio.models
.\.venv\Scripts\python.exe -m uvicorn folio.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

On Linux or macOS, create the environment with `python3.11 -m venv .venv`, then substitute `.venv/bin/python` for the Python executable above.

Open [localhost:8000](http://127.0.0.1:8000). The model setup downloads about 47 MB of pinned ONNX weights and tokenizer data to `.models/` and verifies SHA-256 checksums. Startup verifies those files again. The default workflow runs locally without API keys or a GPU.

### Docker

```sh
docker build -t folio .
docker run --rm -p 127.0.0.1:8000:8000 -v folio-data:/data folio
```

The image fetches its own weights during build. A non-root process serves both the API and static UI. The named volume retains the SQLite database. The container uses excerpt mode by default.

### Try it in a minute

1. Select **When does enrollment close?** The answer cites line 5 of the timeline. Open the citation and check the dates.
2. Ask **When is the first data quality review?** and then **Who owns it?** Keep the same sources selected.
3. Ask **What is the study budget?** The samples contain no budget. Folio should decline to answer.
4. Drop a UTF-8 text file or a text-based PDF into the window. Uploading deselects the samples. Use the source picker to include them again. Open a source to remove it and its associated conversations.

Use fictional, non-sensitive documents. The app stores extracted text, vectors, questions and replies in `.data/folio.db` by default. Set `FOLIO_DB` to use a different path. Keep this database outside synced folders if local-only storage matters. A random HTTP-only cookie selects a workspace for seven days. Expiry does not delete server data. Anyone who has the cookie or database can read that workspace. The demo has no identity provider, retention service or clinical validation.

## How answers work

```mermaid
flowchart LR
  UI[Browser] --> API[FastAPI]
  API --> Parse[Parse and locate text]
  Parse --> Embed[MiniLM on CPU]
  Embed --> DB[(SQLite)]
  API --> Scope[Resolve selected files]
  DB --> Scope
  Scope --> Search[BM25 and cosine search]
  Search --> Rank[Cross-encoder reranking]
  Rank --> Gate{Enough evidence?}
  Gate -->|No| Decline[Ask for more evidence]
  Gate -->|Yes| Answer[Excerpts or optional Ollama]
  Answer --> Cite[Answer with source links]
```

**Ingestion.** [ingest.py](folio/ingest.py) uses pypdf and python-docx. Each passage stays on a single PDF page, Word paragraph or table row, or text line. Sentences are grouped near 240 characters. Long runs split at a word boundary when possible, with a hard limit of 420 characters. This makes the citation easy to verify. A trade-off is that a heading can be separated from its list. If the best match looks like a short heading, retrieval also brings back up to three following passages. Repeated headers, complex tables and multi-column PDFs can still be confusing.

**Search.** [search.py](folio/search.py) combines lexical BM25 with 384-dimensional [MiniLM embeddings](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). The encoder uses masked pooling and unit normalization. For up to 3,600 chunks, an exact NumPy scan over the selected files avoids a second database and makes file filtering explicit. The shortlist score is 72% cosine similarity and 28% normalized BM25. Exact terms help with names and codes. Semantic matching helps when the question uses different wording. The [MS MARCO cross-encoder](https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2) scores the best eight question-passage pairs jointly. The two pinned models share the same WordPiece vocabulary and tokenizer pipeline.

**Evidence quality.** An early version answered a missing-budget question with unrelated study facts. The second model now drops scores below −4.5 or more than three points below the best result. These are empirical logit thresholds for the demo, not confidence probabilities. This extra CPU work buys a relevance check. Ambiguous questions can still retrieve the wrong passage or miss a paraphrase. The general overview shortcut samples substantial passages across files, and the key-date shortcut looks for dates or years. These two paths bypass the reranker. They provide a limited preview, especially with more than three sources.

**Conversation.** Up to 40 turns are stored per chat. A pronoun or follow-up phrase can include the prior question in retrieval. Changing the source set drops that context. The assistant gives up long-range memory to limit irrelevant context and keep previous model answers out of the evidence. Simple factual questions can return just the matching sentence. A citation always opens the full passage.

**Answer policy.** Default mode is extractive QA. The answer consists of up to three quoted passages or sentences with normalized whitespace. This provides a reproducible review path and keeps the demo useful without an LLM service. The optional generative path supports synthesis. Hosted generation and remote embeddings would introduce document egress, service credentials and per-request costs. A small explicit Python pipeline fits a single retrieval and answer step. A general agent framework and tool loop would add failure modes without an action for the agent to take.

### Optional local generation

Start Ollama on the same host, pull a local instruction model with structured output support, then set the model name **before** starting Uvicorn. For example, in PowerShell run `ollama pull qwen2.5:3b` and `$env:OLLAMA_MODEL = "qwen2.5:3b"`. Use the native Python setup for this mode. Loopback inside a container refers to that container. Unset the variable and restart to restore excerpt mode.

[answers.py](folio/answers.py) sends the current question, up to 200 characters of the prior in-scope question and numbered evidence to the loopback [Ollama chat endpoint](https://docs.ollama.com/capabilities/structured-outputs). The system prompt treats file text as untrusted, forbids outside knowledge and requests an empty result when unsupported. Generation is capped at 512 tokens with temperature zero. Pydantic checks up to three claims, citation bounds and whether each digit sequence occurs in the cited evidence. An invalid response or timeout falls back to excerpts. Empty claims produce an abstention. Citation validation cannot prove entailment or prevent every prompt injection. No tools execute model output. Inspect the evidence before relying on any answer.

## Verification

Run with the project virtual environment active. The browser test uses Chrome and port 8899, starts a temporary server, and refreshes the screenshots in `docs/`.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check folio tests
python -m ruff format --check folio tests
python -m pytest -q
python -m pytest tests/test_retrieval.py -v
python -m tests.browser
python -m tests.benchmark
```

The local run passed **28 tests** and the desktop and mobile Chrome workflow. The retrieval suite checks the first citation, exact location and expected fact for eight answerable questions and abstention on four unsupported questions. It uses the real parsers and both quantized models. These 12 cases informed tuning, so they cannot estimate general accuracy. API tests cover isolation, source changes, deletion, follow-ups, bad uploads and mocked model failures. A live Ollama model, Docker build and hosted GitHub Actions run remain unverified. The [workflow](.github/workflows/check.yml) includes a container smoke test.

**Operations.** `GET /healthz` checks database connectivity after model startup. API completion logs include the route template, status, latency, request ID, hit count and answer mode. The application logger omits questions, filenames and document bodies. The startup commands disable Uvicorn access logs. Review parser warnings separately before collecting production logs.

**Limits.** English text works best. Files are limited to 5 MiB, 80 PDF pages, 25 MB of expanded DOCX data and 300 chunks. The workspace holds 12 files including samples. Two uploads may index concurrently per process. OCR, authenticated sharing, versioned sources and robust document comparisons remain future work. Large or hostile parser inputs still require isolation. [Production planning](docs/production.md) covers capacity, security and deployment.

## AI-assisted development

Codex read the assignment, researched the company, drafted the implementation and technical documentation, ran tests and inspected browser screenshots. The choice of a study operations demo reflects [Newpage’s work on hybrid retrieval and source citations](https://newpage.io/artificial-intelligence-and-data/). The sample documents are fictional. No employer documents are bundled.

The development loop used concrete acceptance examples, real model inference and browser checks. One correction came from the budget false positive. Another came from a Word heading that initially returned no list items. Both cases now have regression coverage. The test suite, model checksums, formatting checks and CI workflow make that process repeatable.

This is an AI-assisted technical record. Personal judgments about the trade-offs, acceptable use of generated code and next priorities belong to the candidate.

The bundled Inter font is distributed under its [OFL license](web/Inter-LICENSE.txt). Model weights are fetched from the pinned sources in [models.py](folio/models.py).
