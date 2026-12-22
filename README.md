# Folio

Folio answers questions about PDF, Word, Markdown and plain text files. Compare sources side by side, follow a citation to its highlighted passage, or ask a follow-up. A fictional study workspace comes ready to explore. The default setup runs a small language model on CPU without an API key.

[Watch the 45-second walkthrough](docs/demo.mp4) · [Chat](docs/chat.png) · [Compare](docs/compare.png) · [Evidence](docs/evidence.png) · [Mobile](docs/mobile.png) · [AWS design](docs/production.md)

![Folio workspace with three sample files and suggested questions](docs/home.png)

## Run the application

### Docker on x86-64

```sh
docker build -t folio .
docker run --rm -p 127.0.0.1:8000:8000 -v folio-data:/data folio
```

Open [Folio](http://127.0.0.1:8000). The image fetches pinned models during the build. Allow space for the 1.12 GB Qwen weights, retrieval models and dependencies. A non-root process starts the API and a private loopback inference server. The named volume persists the database. For a smaller build without generation use `docker build --target excerpts -t folio .` with the same run command.

### Native Python on Windows or Linux x64

Use Python 3.11 and internet access during installation. From the project root in PowerShell run

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m folio.local --install
.\.venv\Scripts\python.exe -m folio.local
```

On recent Ubuntu x64, create the environment with `python3.11 -m venv .venv` and substitute `.venv/bin/python` for the executable above. Use Python 3.11.4 or later on Linux for archive filtering. Open [Folio](http://127.0.0.1:8000). Subsequent launches only require the last command. Models and runtime files stay in the ignored `.models/` directory. Installation verifies SHA-256 digests against pins in [models.py](folio/models.py) and [local.py](folio/local.py).

### Lightweight setup

With the virtual environment activated and dependencies installed, run these commands for local search and cited excerpts. The download is about 47 MB. This is also the mode for other platforms with compatible Python wheels.

```sh
python -m folio.models
python -m uvicorn folio.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

### Try it in a minute

1. Select **When does enrollment close?** The answer cites line 5 of the timeline. Open the citation and check the dates.
2. Ask **When is the first data quality review?** and then **Who owns it?** Keep the same sources selected.
3. Ask **What is the study budget?** The samples contain no budget. Folio should decline to answer.
4. Click **Compare** to see one result from each selected file. For a focused comparison, type a topic such as *release dates* before clicking **Compare**. The assistant flags files where it finds no matching evidence.
5. Drop a UTF-8 text file or a text-based PDF into the window. Uploading deselects the samples. Use the source picker to include them again. Open a source to remove it and its associated conversations.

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
  Gate -->|Yes| Answer[Local Qwen or cited excerpts]
  Answer --> Cite[Answer with source links]
```

**Ingestion.** [ingest.py](folio/ingest.py) uses pypdf and python-docx. Each passage stays on a single PDF page, Word paragraph or table row, or text line. Sentences are grouped near 240 characters. Long runs split at a word boundary when possible, with a hard limit of 420 characters. This makes the citation easy to verify. A trade-off is that a heading can be separated from its list. If the best match looks like a short heading, retrieval also brings back up to three following passages. Repeated headers, complex tables and multi-column PDFs can still be confusing.

**Search.** [search.py](folio/search.py) combines lexical BM25 with 384-dimensional [MiniLM embeddings](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2). The encoder uses masked pooling and unit normalization. For up to 3,600 chunks, an exact NumPy scan over the selected files avoids a second database and makes file filtering explicit. The shortlist score is 72% cosine similarity and 28% normalized BM25. Exact terms help with names and codes. Semantic matching helps when the question uses different wording. The [MS MARCO cross-encoder](https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2) scores the best eight question-passage pairs jointly. The two pinned models share the same WordPiece vocabulary and tokenizer pipeline.

**Evidence quality.** An early version answered a missing-budget question with unrelated study facts. The second model now drops scores below −4.5 or more than three points below the best result. These are empirical logit thresholds for the demo, not confidence probabilities. This extra CPU work buys a relevance check. Ambiguous questions can still retrieve the wrong passage or miss a paraphrase. The general overview shortcut samples substantial passages across files, and the key-date shortcut looks for dates or years. These two paths bypass the reranker. They provide a limited preview, especially with more than three sources.

**Conversation and comparisons.** A chat holds up to 40 turns. A pronoun or follow-up phrase can reuse the last two questions, up to 200 characters total. The context stops at an unrelated thread, an unanswered turn or a changed selection. Model replies never become evidence. Compare mode searches two to four selected files independently so one file cannot consume the whole shortlist. It keeps one passage per matching file. A general comparison uses the first substantial passage in each file. A topical comparison uses the reranker. The result is a limited view of the sources, especially when several sections in a document discuss the same issue.

**Generation.** The main path uses [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) in Q4_K_M format with [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13638). It fits a CPU demo, avoids per-request charges and keeps question text on the host. A larger hosted model might improve multi-step synthesis but would require separate data-egress and cost decisions. The explicit retrieval and generation functions fit this read-only task. There are no agent tools to execute document instructions.

**Guardrails.** [answers.py](folio/answers.py) sends the current question, limited prior context and up to eight numbered passages. The system prompt treats source text as untrusted, prohibits outside facts and asks for an empty claim list when support is missing. The model runs at temperature zero with a 384-token output cap. Pydantic checks the response schema, then the app checks citation bounds and digit sequences against the cited passage. A comparison must reference each matching source once, in order. Unusable output and timeouts fall back to labeled excerpts. No hits or an empty response in ordinary Q&A produce an abstention. This validation cannot prove that a claim preserves meaning, tense or negation. Open the source before relying on a generated answer.

**Alternative Ollama service.** With Ollama running locally, run `ollama pull qwen2.5:1.5b` and set `$env:OLLAMA_MODEL = "qwen2.5:1.5b"` in PowerShell before starting the lightweight Uvicorn command. This uses the [structured output API](https://docs.ollama.com/capabilities/structured-outputs) on loopback port 11434. Unset the variable to return to excerpts. The Docker default uses its bundled runtime and does not require Ollama.

## Verification

Run with the project virtual environment active. The browser test uses Chrome and port 8899, starts a temporary server, and writes screenshots to `test-results/`.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check folio tests
python -m ruff format --check folio tests
python -m pytest -q
python -m pytest tests/test_retrieval.py -v
python -m tests.browser
python -m tests.benchmark
```

The **32 tests** include eight answerable retrieval questions and four unsupported ones, checked against real parsers and both quantized retrieval models. The suite checks the top citation, its location, the expected fact and verbatim evidence. These cases informed tuning, so they cannot estimate general accuracy. API coverage includes workspace isolation, deletion, two-turn context, comparisons, malformed uploads and simulated model failures.

The [main workflow](.github/workflows/check.yml) also runs Chromium on desktop and mobile layouts, builds the full image, then checks a live generated answer and its exact citation over HTTP. With the full app running on port 8000, run `python -m tests.smoke` to repeat that last check. Run `python -m tests.live` with the development dependencies installed to check all 12 sample questions over HTTP. [Ollama verification](.github/workflows/ollama.yml) is a separate workflow. The walkthrough shows a real local model and shortens wait times between actions.

**Operations.** `GET /healthz` checks database connectivity after model startup. API completion logs include the route template, status, latency, request ID, hit count and answer mode. The application logger omits questions, filenames and document bodies. The startup commands disable Uvicorn access logs. Review parser warnings separately before collecting production logs.

**Limits.** English text works best. Files are limited to 5 MiB, 80 PDF pages, 25 MB of expanded DOCX data and 300 chunks. The workspace holds 12 files including samples. Two uploads may index concurrently per process. OCR, authenticated sharing, versioned sources and exhaustive document comparisons remain future work. Large or hostile parser inputs still require isolation. [Production planning](docs/production.md) covers capacity, security and deployment.

## AI-assisted development

Codex read the assignment, researched the company, drafted the implementation and technical documentation, ran tests and inspected browser screenshots. The choice of a study operations demo reflects [Newpage’s work on hybrid retrieval and source citations](https://newpage.io/artificial-intelligence-and-data/). The sample documents are fictional. No employer documents are bundled.

The development loop used concrete acceptance examples, real model inference and browser checks. One correction came from the budget false positive. Another came from a Word heading that initially returned no list items. Both cases now have regression coverage. The test suite, model checksums, formatting checks and CI workflow make that process repeatable.

The longer-term design goal is to serve millions of users. The first decision was to separate that capacity goal from the evidence available for this prototype. The [capacity exercise](docs/production.md) states its assumptions and reports a measured local baseline. SQLite and exact search keep this assessment reproducible. A production launch would need access controls, isolated ingestion and realistic load testing before adding tenants.

The working rule for AI assistance was to use generated code to propose a change, then check it against observable behavior. One live answer preserved the age threshold but omitted smartphone access and written consent. The retrieval test had passed because the cited paragraph contained all three. Folio now quotes results containing explicit mandatory language such as “must” and “requires” in full. This is a conservative heuristic and can miss implicit conditions. The regression check inspects the displayed answer as well as the underlying citation. A small synthetic evaluation cannot establish safety for real study documents. The next evaluation should use independently labeled questions on unseen files and measure unsupported claims, including cases where a generated answer changes the tense of a planned event.

The bundled Inter font is distributed under its [OFL license](web/Inter-LICENSE.txt).
