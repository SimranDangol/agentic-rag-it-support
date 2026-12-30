# Agentic RAG IT Support Copilot

[![CI](https://github.com/SimranDangol/agentic-rag-it-support/actions/workflows/ci.yml/badge.svg)](https://github.com/SimranDangol/agentic-rag-it-support/actions/workflows/ci.yml)

**Self-correcting LangGraph IT helpdesk copilot with hybrid retrieval, evidence grading, and grounding verification — streaming answers over SSE with persistent multi-turn threads.**

**[Try Live Demo →](https://agentic-rag-it-support-sandy.vercel.app/) · [Explore FastAPI Docs →](https://agentic-rag-it-support-98ga.onrender.com/docs)**

- **What it does:** Classifies incoming support messages and routes them across a sample IT knowledge base (`KB`), Tavily web search (`WEB`), direct small-talk (`DIRECT`), or a non-grounded fallback (`FALLBACK`).
- **What makes it technically interesting:** Explicit **LangGraph state machine** with bounded grounding retries (`MAX_RETRIES = 1`), hybrid **BM25 + Pinecone vector + RRF + Cross-Encoder reranking**, **SSE token streaming**, **SQLite thread persistence**, and **LangSmith** tracing.
- **Strongest measured result:** Enabling evidence grading and grounding verification cut the **unsupported-claim estimate from `10.6%` to `0.8%`** on the small synthetic KB (with **97.2%** retrieval hit@4 and **98.9%** routing accuracy).

<p align="center">
  <img src="docs/screenshots/path_kb.jpg" alt="Agentic RAG IT Support Copilot — Main Application Interface (KB Answer with Citations)" width="840" />
</p>

> **Demo notice:** This project uses a fictional sample IT knowledge base. The sign-in screen is for demonstration only; the FastAPI chat endpoint is public and does not enforce authentication or roles. Do not enter real credentials or confidential support data.
>
> **Cold starts:** The hosted Render service may sleep when idle, so the first response can be delayed. Actual latency varies; the recorded offline benchmark averaged 12.72 seconds.

---

## Architecture

The agent is a **LangGraph state machine** with conditional edges. Every question is classified first; IT questions enter the retrieval pipeline, while small talk gets a direct reply. Retrieved evidence is graded before generation. When `USE_GROUNDING=1`, generated KB and web answers are checked by a grounding node; direct replies bypass retrieval, and fallback replies are not grounded.

<p align="center">
  <img src="docs/architecture.svg" alt="System Architecture" width="550" />
</p>

### Answer paths

| Badge | Trigger | Description |
|---|---|---|
| `KB` | KB evidence grades as sufficient | Answer generated from the sample knowledge base |
| `WEB` | KB grades as insufficient → web search returns results | Answer generated from Tavily web search results |
| `FALLBACK` | KB + web both insufficient, or grounding fails twice | Best-effort answer with a notice that it could not be verified; not source-grounded |
| `DIRECT` | Router classifies question as `small_talk` | Friendly reply, no retrieval |

### Demo Screenshots & LangSmith Trace

<table>
  <tr>
    <td align="center"><strong>KB Answer with Citations (<code>KB</code>)</strong><br/><img src="docs/screenshots/path_kb.jpg" alt="Knowledge Base Answer with Citations" width="420" /></td>
    <td align="center"><strong>Web Search Fallback (<code>WEB</code>)</strong><br/><img src="docs/screenshots/path_web.jpg" alt="Web Search Fallback" width="420" /></td>
  </tr>
  <tr>
    <td align="center"><strong>Best Effort (<code>FALLBACK</code>)</strong><br/><img src="docs/screenshots/path_fallback.jpg" alt="Best Effort Fallback Path" width="420" /></td>
    <td align="center"><strong>Quick Reply (<code>DIRECT</code>)</strong><br/><img src="docs/screenshots/path_direct.png" alt="Direct Reply Path" width="420" /></td>
  </tr>
</table>

#### LangSmith Execution Trace
<p align="center">
  <img src="docs/screenshots/langsmith_trace.jpg" alt="LangSmith Execution Trace Waterfall" width="840" />
</p>

---

## Stack

| Component | Tool |
|---|---|
| LLM (router / grader) | Groq — `openai/gpt-oss-20b` |
| LLM (generator / judge) | Groq — `openai/gpt-oss-120b` |
| Vector store | Pinecone Starter (384-dim, cosine) |
| Embeddings | `all-MiniLM-L6-v2` (local, sentence-transformers) |
| Reranker | `ms-marco-MiniLM-L-6-v2` cross-encoder (local) |
| BM25 | rank-bm25 |
| Fusion | Reciprocal Rank Fusion (RRF) |
| Web search | Tavily Search API |
| Agent graph | LangGraph |
| API | FastAPI |
| UI | Next.js 15 + React 19 + TypeScript |
| Tracing | LangSmith |
| Evaluation | Custom harness (`eval/run_eval.py`) |
| CI | GitHub Actions |

---

## Evaluation Snapshot

**Key result:** Enabling evidence grading and the grounding check (`USE_GROUNDING=1`) reduced the **unsupported-claim estimate from 10.6% to 0.8%** on this **small synthetic IT knowledge base** (24 fictional documents, 87 evaluation questions).

These are offline results recorded in `eval/results.jsonl`, not production traffic or a formal user study.

<p align="center">
  <img src="docs/eval_comparison.svg" alt="Baseline vs Final Evaluation Comparison" width="840" />
</p>

### Baseline vs. Final Comparison

| Metric | Baseline (`OFF`) | Final (`ON`) | Delta | Dataset & Scope |
|---|---:|---:|---:|---|
| **Unsupported claims*** | 10.6% | **0.8%** | *not matched* | Small synthetic KB · Baseline vs. 15-question grounded sample (`sample` tag) |
| **Retrieval hit rate@4** | 100.0% (72/72) | **97.2%** (70/72) | −2.8 pp | **Matched** · 72 KB queries (CI smoke-gated at `≥ 0.75`) |
| **Routing accuracy** | 100.0% (87/87) | **98.9%** (86/87) | −1.1 pp | **Matched** · 87-question dataset (checked locally with `--gate`, not CI) |
| **Average answer latency** | 7.74 s | **12.72 s** | +4.98 s | Offline run; extra time reflects reranking & grounding checks |

*Settings:* **Baseline** = `USE_HYBRID=0`, `USE_RERANK=0`, `USE_GROUNDING=0`; **Final** = `USE_HYBRID=1`, `USE_RERANK=1`, `USE_GROUNDING=1`. The `sample` run (15-question grounded sample with final settings) recorded 93.3% hit rate@4, 100.0% routing accuracy, 12.72 s average latency, and 0.8% unsupported claims.

### Why Baseline Beat Final on Retrieval & Routing (and Latency Trade-off)

- **Retrieval (`100.0%` vs `97.2%`, 72/72 vs 70/72):** On a small, clean 24-document synthetic corpus (127 chunks), dense vector search already achieves 100% recall@4. Adding BM25 + RRF + Cross-Encoder reranking reorders the top-20 candidates, which pushed 2 queries' expected document just outside the top 4. Hybrid search and reranking are worthwhile on **larger, noisier production corpora** with exact error codes and overlapping guides, but on this 24-document corpus they are **not worth the extra ~5 s latency and ~800 MB RAM** on their own — whereas the **grounding check** is what drove the drop in unsupported claims.
- **Routing (`100.0%` vs `98.9%`, 87/87 vs 86/87):** The router (`gpt-oss-20b`) runs *before* retrieval and grounding, so `USE_HYBRID`/`USE_RERANK`/`USE_GROUNDING` have no effect on it. The 1-question difference (`1/87 = 1.1%`) reflects LLM non-determinism on a borderline prompt across separate runs.

*\*Caveat:* The baseline and final unsupported-claim figures were **not** produced from a matched, independently judged sample, so they should not be presented as a controlled percentage improvement. The judge uses the same 120B model as answer generation; its score is heuristic and should be manually audited.

---

## Quality Gates and Operational Metrics

- CI runs a 10-row retrieval smoke evaluation and gates **only** `hit_rate_at_4` at `≥ 0.75`. It does not run the full 87-question benchmark or call Groq/Tavily.
- `routing_acc ≥ 0.90` is defined in `eval/thresholds.json`; it is checked when a full evaluation is run with `--gate`, not by the CI smoke job.
- Unsupported-claim estimates and latency are recorded metrics, not CI-enforced thresholds. They need repeated, comparable runs before being treated as service-level targets.
- The repository has 8 deterministic unit tests; those tests are not a substitute for end-to-end tests against deployed providers.

For a real service, monitor retrieval quality, route errors, unsupported-answer audits, provider failures, latency percentiles, and cost. Define alert thresholds from observed production baselines rather than treating this small offline dataset as an SLO.

---

## Design Decisions

### Why Python?
Python is the standard language for ML/AI pipelines. Every relevant library — LangChain, LangGraph, sentence-transformers, Pinecone, Tavily, FastAPI — has a mature, well-maintained Python SDK. Using anything else would mean writing adapter layers from scratch.

### Why LangGraph?
LangGraph models the agent as a **typed state machine with conditional edges**, which makes the control flow explicit and debuggable. The alternative (bare LangChain `AgentExecutor`) uses a black-box loop that is hard to trace, test, or constrain. LangGraph lets us:
- Define exactly when to retry (bounded `MAX_RETRIES = 1`).
- Add a grounding check as a first-class graph node rather than a prompt hack.
- Visualise the graph and trace every node's latency via `steps`.

### Why Groq?

The project uses Groq's hosted, OpenAI-compatible API for routing, grading, generation, and evaluation. Keeping inference hosted avoids managing GPU infrastructure for this prototype. End-to-end response time includes multiple model calls, retrieval, and optional reranking; the recorded benchmark averaged 12.72 seconds. Provider pricing, rate limits, model availability, and latency depend on the account and can change.

### Why Pinecone?

Pinecone provides managed vector search, so the prototype does not need to operate its own vector database. Service limits and pricing depend on the current plan; the demo's configuration should not be treated as a production capacity or cost estimate.

### Why local sentence-transformers (not an API)?

Running `all-MiniLM-L6-v2` locally means:
1. **No per-request embedding API charge** — embedding runs on the app's CPU, which still has compute and memory costs.
2. **Consistent re-indexing** — the same model produces compatible vectors when rebuilding the Pinecone index; the BM25 corpus and vector index still need to be updated together.
3. **Fewer provider dependencies** — the smoke evaluation does not call an embedding API, but still needs the model available locally and network access to Pinecone.

### Why Hybrid BM25 + Vector + RRF?
Dense vector search targets semantic matches; BM25 helps surface exact terms such as error codes and product names. The project combines their rankings with Reciprocal Rank Fusion (RRF); the offline benchmark measures the configured pipeline, but does not establish that the hybrid setup always outperforms either component on other datasets.

### Why a Cross-Encoder reranker?
The Cross-Encoder scores each query-document pair among the top candidates from RRF. This adds inference work and is intended to improve ordering; its effect should be measured with matched ablations on the target corpus.

### Why FastAPI?

FastAPI provides automatic OpenAPI docs (`/docs`) and Pydantic request validation for a small health-and-chat API. Django would add capabilities the prototype does not currently need.

### Why Next.js 15 + TypeScript (not Streamlit)?

Next.js and TypeScript provide a responsive UI and typed API contracts. The `/api/chat` route proxies requests server-side, so the backend URL is not bundled into the browser. This proxy is not an authorization boundary: the FastAPI endpoint itself remains publicly reachable and must be protected separately before production use.

---

## UML Diagrams

### Sequence Diagram — Query Flow

<p align="center">
  <img src="docs/sequence_diagram.svg" alt="Sequence Diagram" width="800" />
</p>

### Class Diagram — Core Components

<p align="center">
  <img src="docs/class_diagram.svg" alt="Class Diagram" width="550" />
</p>

---

## Reflection

### What I'd design differently

**1. Streaming responses instead of blocking HTTP**
The current `/chat` endpoint blocks until the full answer is generated (~12 s average). A streaming response (Server-Sent Events or WebSocket) would let the UI render the answer token-by-token, dramatically improving perceived performance. FastAPI supports `StreamingResponse` natively; LangGraph supports `astream_events`. This would be the first change in a production version.

**2. Persistent conversation history**
The agent treats every question as independent. A real IT copilot needs multi-turn memory — if a user says "I did step 3, now what?", the agent has no context. I would add a `thread_id`-based message store (Redis or a database) and pass conversation history into the router's context window.

**3. Separate embedding service**
Loading `all-MiniLM-L6-v2` and the Cross-Encoder at startup adds ~30 s cold-start time and ~800 MB RAM. In production I would run these as a dedicated microservice (e.g. a FastAPI sidecar) with a warm model, so the main API process starts instantly and scales independently of the ML models.

**4. Authentication before real users or data**
The sign-in screen is a demo gate, not real identity verification; the chat API has no authentication and does not enforce the forwarded role headers. Before using real accounts, add an identity provider, validate signed sessions server-side, and enforce authorization in the API. A UI role label or proxy header must never be treated as proof of identity.

**5. Structured KB with metadata filters**
All 24 KB documents are searched together. For a larger corpus (thousands of documents), queries about VPN should not search printer guides. I would add category metadata to each chunk at ingest time and pass a Pinecone namespace or metadata filter with every query so retrieval is scoped to the relevant topic area.

**6. Human-in-the-loop escalation**
Currently the FALLBACK node appends "contact the helpdesk (ext. 4357)" as plain text. A proper escalation path would open a ticket in a ticketing system (Jira Service Management, ServiceNow) via API, attach the conversation transcript, and return a ticket number to the user — turning a failed RAG lookup into a productive support interaction.

---

### 1. Clone and install

```bash
git clone https://github.com/SimranDangol/agentic-rag-it-support.git
cd agentic-rag-it-support
uv venv .venv --python 3.11
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

uv pip install torch --index-url https://download.pytorch.org/whl/cpu
uv pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and fill in your keys
```

On Windows PowerShell, use:

```powershell
Copy-Item .env.example .env
```

Required for normal chat and vector retrieval:

```
GROQ_API_KEY=...        # https://console.groq.com
PINECONE_API_KEY=...    # https://app.pinecone.io
```

`TAVILY_API_KEY` enables the web-search path; without it, that path falls back instead of searching. `LANGSMITH_API_KEY` is optional and enables tracing when LangSmith tracing is configured. Provider keys and plan limits are subject to change.

### 3. Ingest the knowledge base

```bash
python -m app.ingest
```

Embeds the 24 Markdown documents in `data/kb/`, uploads 127 chunks to the Pinecone `it-support-kb` index, and writes `data/chunks.json` for local BM25. Re-run ingestion when the corpus changes. Commit `data/chunks.json` with the matching corpus; each deployed environment still needs access to a populated Pinecone index for vector search.

### 4. Run the API

```bash
uvicorn app.api:app --reload
```

Open http://localhost:8000/docs to explore the endpoints.

### 5. Run the UI

```bash
cd web
pnpm install
pnpm dev
```

Open http://localhost:3000. The Next.js dev server proxies `/api/chat` to the FastAPI backend at `http://127.0.0.1:8000`. To point at a hosted backend, set `API_URL` in `web/.env.local` and restart.

### 6. Run evaluation

```bash
# Full evaluation (all metrics, requires all API keys)
python -m eval.run_eval --tag full

# CI smoke test (retrieval only, no Groq API calls, ~60 s)
python -m eval.run_eval --limit 10 --tag ci --gate

# Baseline (no hybrid / rerank / grounding)
$env:USE_HYBRID='0'; $env:USE_RERANK='0'; $env:USE_GROUNDING='0'
python -m eval.run_eval --tag baseline

# Final (everything on)
python -m eval.run_eval --tag final
```

Results are appended to `eval/results.jsonl`. Pass `--gate` when running locally to fail with exit code 1 if `hit_rate_at_4` or `routing_acc` misses its threshold in `eval/thresholds.json` (note: CI only runs the 10-question retrieval smoke test and gates `hit_rate_at_4 ≥ 0.75` alone).

---

## Testing

Run these checks from the project root after installing the Python dependencies:

```powershell
# Unit tests (no external services required)
python -m pytest -q tests

# Python lint (install Ruff first if needed: uv pip install ruff)
ruff check .
```

The unit tests cover the API health/validation responses, Markdown chunking, and retrieval ranking. They do not send a real chat request to the LLM.

Check the frontend separately:

```powershell
cd web
pnpm install --frozen-lockfile
pnpm lint
pnpm build
```

For an end-to-end manual check, start the API and UI in separate terminals. First configure `.env`, ingest the knowledge base (Setup step 3), and start the API from the project root:

```powershell
uvicorn app.api:app --reload
```

Check API availability in another terminal:

```powershell
Invoke-RestMethod http://localhost:8000/health
# Expected: status = ok

Invoke-RestMethod -Method Post `
  -Uri http://localhost:8000/chat `
  -ContentType "application/json" `
  -Body '{"message":"How do I reset my password?"}'
```

The chat response should include an `answer`, a `path`, and a `sources` list. Then start the frontend from the `web/` directory with `pnpm dev`, open http://localhost:3000, and submit a suggested question. The UI should display the answer and its source/path metadata. Resize the browser to a phone-sized viewport to check that the header, new-conversation button, chat, and composer fit without horizontal scrolling. To check that multi-part procedures are returned completely, ask: `According to Acme IT, what should I do if GlobalProtect keeps disconnecting every few minutes?` The answer should use the knowledge base and preserve the troubleshooting steps in the VPN guide's order. If the API is hosted elsewhere, set `API_URL` in `web/.env.local` and restart the frontend.

The retrieval smoke evaluation uses the Pinecone index and downloads/loads the local embedding model, but makes no Groq calls:

```powershell
python -m eval.run_eval --limit 10 --tag ci --gate
```

Run the full evaluation only when the required services and API keys are configured; it makes live LLM/search calls, can be rate-limited, and appends results to `eval/results.jsonl`:

```powershell
python -m eval.run_eval --tag full
```

---

## CI

GitHub Actions runs on pushes to `main` and pull requests targeting `main`:

1. **Lint** — `ruff check .`
2. **Unit tests** — `pytest -q tests` (8 tests)
3. **Smoke eval** — `python -m eval.run_eval --limit 10 --tag ci --gate`
   - Runs retrieval hit rate@4 only (uses the local embedding model and configured retrieval pipeline; no Groq calls)
   - Gates: `hit_rate_at_4 ≥ 0.75`

The smoke evaluation needs `PINECONE_API_KEY` and access to the embedding model; it does not call Groq or Tavily. Configure `GROQ_API_KEY` for routing and answer-quality evaluation, and `TAVILY_API_KEY` to test the web-search path. `LANGSMITH_API_KEY` is optional for tracing.

---

## Project structure

```
agentic-rag-it-support/
├── app/
│   ├── config.py        # env vars, feature flags (USE_HYBRID, USE_RERANK, USE_GROUNDING)
│   ├── graph.py         # LangGraph state machine
│   ├── nodes.py         # route, retrieve, grade_evidence, generate, check_grounding, fallback
│   ├── retrieval.py     # hybrid BM25 + vector + RRF + cross-encoder rerank
│   ├── llm.py           # Groq LLM setup
│   ├── ingest.py        # KB ingestion pipeline
│   └── api.py           # FastAPI endpoints
├── web/                 # Next.js 15 frontend
├── docs/                # Architecture and UML diagrams (SVG)
├── data/
│   ├── kb/              # 24 Markdown knowledge-base documents
│   └── chunks.json      # BM25 corpus (committed after ingestion)
├── eval/
│   ├── dataset.jsonl    # 87-question evaluation dataset
│   ├── run_eval.py      # evaluation harness
│   ├── thresholds.json  # quality gate thresholds
│   └── results.jsonl    # appended eval results
├── tests/               # pytest unit tests
├── .github/workflows/
│   └── ci.yml           # GitHub Actions CI
├── Dockerfile
└── requirements.txt
```

---

## Production Readiness

**Status: demo/prototype, not ready for production users or confidential data.** The following are prerequisites, not features already delivered:

1. **Real identity and authorization:** Replace demo sign-in with an identity provider and signed, validated sessions. The current sign-in does not verify identities and its base64 session cookie is unsigned. Enforce roles and tenant boundaries in the backend; UI profiles and forwarded headers do not restrict access.
2. **Protect and limit the API:** Require authentication on `/chat`, add per-user/IP rate limits, request-size limits, timeouts, and safe error responses. Add an explicit CORS allowlist if browsers will call the API directly.
3. **Review data handling:** Replace the fictional KB with approved, maintained documents. Define access control, retention, redaction, and deletion rules. Questions and retrieved context may be sent to Groq; the web-search path sends the question to Tavily. Review provider terms and LangSmith trace contents before using sensitive data.
4. **Operate for reliability:** Use hosting sized for the local embedding and reranker models, avoid relying on free-tier sleep for an availability target, and monitor provider failures, latency percentiles, and cost. Make readiness checks verify required dependencies; the current `/health` endpoint only reports a static status.
5. **Validate quality continuously:** Expand the benchmark with representative, reviewed questions; use a held-out set and independent human review for answer support and citations. The current CI smoke test gates retrieval only and is not a full production quality check.
6. **Test abuse and recovery:** Exercise prompt injection, retrieval poisoning, invalid/oversized inputs, provider outages, key rotation, backups, and re-indexing before onboarding users.

## Current Limitations

- **Synthetic sample corpus:** 24 fictional-company documents are useful for a demo, not a real organization's policies.
- **Unverified fallback:** The fallback can generate best-effort text without retrieved sources. Its disclaimer is not a guarantee that the text is correct.
- **Heuristic evaluation:** The 120B judge is also used for answer generation; the unsupported-claim estimate is from a 15-question sample, not an independent production audit.
- **Cold starts and latency:** Hosted free-tier services may sleep when idle. The recorded 12.72-second average is from an offline evaluation run and is not an availability or latency guarantee.
- **No real auth, RBAC, or multi-tenancy:** The UI's demo sign-in is not a security boundary; the public FastAPI `/chat` endpoint accepts requests without authenticating a user.
