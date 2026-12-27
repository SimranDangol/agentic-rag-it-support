# Building Agentic RAG Apps and Using Coding Agents

This write-up covers two related but different things: how I use coding agents while developing, and how the agents inside my apps are designed and evaluated. The coding-agent workflow comes first; the rest is a deeper look at the projects.

## How I Use Coding Agents

I give coding agents focused tasks with the outcome, relevant files, constraints, and checks. I use them to trace bugs, make contained changes, and draft focused tests; I keep product requirements, architecture, and security decisions in my hands.

I don't have committed custom `AGENTS.md`/Cursor rules or reusable agent skills in this repo; I give task-specific instructions instead.

For example, when changing retrieval, I ask the agent to preserve existing answer paths and add focused tests. I decide what counts as sufficient evidence and check security boundaries; generated code and passing tests still need my review.

My review loop is to read the diff, check that it solves the requested behavior without weakening existing paths, and run the project's checks:

```bash
ruff check .
python -m pytest -q tests
```

For retrieval changes, I also use the evaluation harness and its retrieval smoke gate:

```bash
python -m eval.run_eval --limit 10 --tag ci --gate
```

That smoke evaluation requires the configured Pinecone access and local embedding model; it gates retrieval hit rate, not the quality of every generated answer. GitHub Actions runs the lint, unit tests, and smoke evaluation on pushes and pull requests. I use those checks as evidence to review—not as a replacement for reviewing the diff and the behavior myself.

---

## How the Agents in My Apps Work

When I start an agentic AI project, I don't jump straight into wiring up LangGraph or picking a vector database. I treat it like building any other software product: figure out the actual problem first, research the constraints, build the simplest working version, break it with evals, and then fix what fails.

Here is my process, walked through with two live agentic RAG projects I built:

- **Agentic RAG IT Support Copilot:** [GitHub](https://github.com/SimranDangol/agentic-rag-it-support) · [Live Demo](https://agentic-rag-it-support-sandy.vercel.app/)
- **Campus Knowledge Assistant:** [GitHub](https://github.com/SimranDangol/Campus_Knowledge_Assistant_RAG) · [Live Demo](https://campus-rag-web-lake.vercel.app/)

---

## Step 1: Start With the Problem & Gather Requirements

Before writing any code, I write down who is using this, what goes wrong if the AI messes up, and what the system is **not** allowed to do.

- **For the IT Support Copilot**, the real frustration is that a plain chatbot either hallucinates IT fixes or searches the knowledge base for simple greetings like *"hi"*. My requirements were simple:
  - Answer from internal IT docs when there is real evidence.
  - Search the web when internal docs don't cover the question.
  - Reply normally to small talk without wasting a retrieval call.
  - Be honest and fall back when neither source can verify the answer.
- **For the Campus Knowledge Assistant**, the stakes were different—it's about **trust and access**:
  - A student should never be able to see faculty grading notes or admin disciplinary reports, even by phrasing a question cleverly.
  - Every policy answer needs a source document and page citation.
  - Old policies need to stay around for audit history without leaking into current answers.
  - If no authorized document supports an answer, the assistant has to refuse.

---

## Step 2: Research & Pick the Simplest Stack That Fits

Once the requirements are clear, I research trade-offs around cost, hosting limits, latency, and control—not whatever is hyped that week.

- **Why LangGraph instead of a black-box agent loop:** A bare `AgentExecutor` is hard to debug when it loops or calls the wrong tool. Modeling the flow as a typed state machine meant I could explicitly draw every path (`KB`, `WEB`, `DIRECT`, `FALLBACK`), cap retries (`MAX_RETRIES = 1`), and trace every node.
- **Why hybrid search instead of vector-only:** Semantic search misses exact error codes, policy numbers, and product names. Combining dense vectors with keyword search (BM25 or PostgreSQL FTS) using Reciprocal Rank Fusion (RRF) covers both cases.
- **Why different databases for the two projects:**
  - In the **IT Support Copilot**, I wanted to move fast on a prototype without running a database, so I used **Pinecone Starter** + local `all-MiniLM-L6-v2` embeddings and a cross-encoder reranker.
  - In the **Campus Assistant**, permissions were the whole point. Putting users, vectors (`pgvector`), full-text search, and metadata inside **PostgreSQL** meant SQL `WHERE` clauses became my real permission boundary.
- **Why Groq & Next.js + FastAPI:** Hosted Groq models avoided GPU management, FastAPI gave me typed Pydantic validation and instant `/docs`, and Next.js + TypeScript gave me a clean UI instead of a generic Streamlit page.

---

## Step 3: Map Out the Flow Before Coding

I sketch the user journey and failure paths first so the agent's behavior is predictable.

### IT Support Copilot Flow
Every message gets classified first so I don't pay retrieval latency on small talk. Only IT questions enter retrieval, get reranked, and get graded before generating.

```mermaid
flowchart TD
    Q[User Question] --> R{Router}
    R -->|small_talk| D[DIRECT Reply]
    R -->|IT query| H["Hybrid Search (Pinecone + BM25 + RRF)"]
    H --> RR[Cross-Encoder Rerank]
    RR --> G{Evidence Grader}
    G -->|Sufficient| GEN_KB[Generate KB Answer]
    G -->|Insufficient| W[Tavily Web Search]
    W -->|Results found| GEN_W[Generate WEB Answer]
    W -->|No usable results| FB[FALLBACK Notice]
    GEN_KB --> GR{Grounding Check}
    GEN_W --> GR
    GR -->|Pass| OUT[Final Answer + Badge]
    GR -->|Fail after 1 retry| FB
```

### Campus Knowledge Assistant Flow
Here I kept both a simple default `CHAIN` and an optional `LANGGRAPH` agent mode (retrieve → grade → route → answer or refuse) so I could compare predictable single-pass RAG against explicit agentic gating.

```mermaid
flowchart LR
    PDFs[Policy PDFs] --> INGEST[Docling Ingestion]
    INGEST --> DB[(PostgreSQL + pgvector + FTS)]
    USER[Next.js Web App] --> API[FastAPI + JWT]
    API --> AUTH[(app_users)]
    API --> SEARCH[Role- & Version-Filtered Search]
    DB --> SEARCH
    SEARCH --> RERANK[RRF + Reranker]
    RERANK --> MODE{Selected Pipeline}
    MODE --> CHAIN[CHAIN]
    MODE --> GRAPH[LANGGRAPH]
    CHAIN --> OUT[Cited Answer or Refusal]
    GRAPH --> OUT
```

---

## Step 4: Build a Working Slice, Then Harden It

I usually build the core pipeline first (ingest → retrieve → answer), get it talking to a minimal UI, and *then* layer in the parts that make it reliable:

- **Ingestion details matter more than prompts:** In the Campus Assistant, PDF chunks can span pages, so I used **Docling** and rejected chunks that couldn't be tied back to a real source page.
- **Security isn't a system prompt:** Telling an LLM "don't reveal admin docs" doesn't work. I looked up user roles from `app_users` on every request (never trusting the JWT role blindly) and filtered documents in SQL *before* the model ever saw them.
- **Make the UI explain what the agent did:** Showing path badges (`KB`, `WEB`, `FALLBACK`, `DIRECT`) in the IT Copilot and page citations + engine mode in the Campus Assistant lets users actually trust (or question) the answer.

---

## Step 5: Test, Trace, and Measure Reality

It's easy to make an agent look great on two hand-picked prompts. To know where it actually breaks, I trace runs and build repeatable checks.

- **IT Support Copilot:**
  - Traced every graph node in **LangSmith** to see latency and routing decisions.
  - Built a custom offline eval harness (`eval/run_eval.py`) over **87 synthetic questions** (72 KB, 5 out-of-KB, 10 small talk):
    - Retrieval hit rate@4: **97.2%** (70/72)
    - Routing accuracy: **98.9%** (86/87)
    - Average answer latency: **12.72 s**
    - Unsupported-claim estimate: **0.8%** (separately verified 15-question sample, LLM-judged)
  - Added a **GitHub Actions CI smoke gate** (10-row retrieval test requiring `hit_rate_at_4 >= 0.75`) plus 8 deterministic unit tests.
- **Campus Knowledge Assistant:**
  - Wrote **38 deterministic pytest tests** covering role filters, document versioning, auth, rate limiting, admin endpoints, and graph routing.
  - Ran a **50-question benchmark** checking answer quality, citations, and refusal behavior (with optional Langfuse tracing and Ragas support).

---

## Step 6: Deploy, Break Things, and Fix Them

Deploying to free/small tiers forces practical engineering decisions that never show up on localhost:

- **Running out of memory:** Full PyTorch embedding/reranking models were too heavy for a 512 MB host on the Campus Assistant, so I switched query-time embeddings and reranking to **ONNX/FastEmbed**.
- **UI & CORS headaches:** When the local frontend needed to talk to the hosted backend without CORS errors, I added a dev-only Next.js rewrite proxy. I also fixed a squeezed layout caused by a Tailwind `.container` class conflict.
- **Benchmarking exposed weak spots:** The Campus benchmark caught poor **table lookups (3/8)** because some PDF chunks lost their column headers—so table-aware chunking is now clearly on my roadmap instead of guessing why answers felt off.

---

## Step 7: Feedback & What I'd Do Next

Early demo feedback on the Campus Assistant already changed the UX—stacking the sign-in fields, clarifying that accounts are admin-created (not public signup), and making agent mode and citations easier to distinguish.

And if I were taking the **IT Support Copilot** into real production, here is what I'd change first:
1. **Stream responses** (SSE via `astream_events`) instead of waiting ~12 s for a blocking response.
2. **Add multi-turn memory** (`thread_id` in Redis or a DB) so follow-ups like *"I did step 3, now what?"* work.
3. **Move embeddings/reranking to a separate warm service** to cut cold starts and memory spikes.
4. **Add real auth & authorization** before touching real user data (the demo sign-in screen is only for show).
5. **Scope retrieval with metadata filters** as the knowledge base grows beyond 24 docs.
6. **Turn `FALLBACK` into a real escalation** by opening a ticket (Jira Service Management / ServiceNow) with the conversation transcript.

---

## Quick Comparison

| Area | Agentic RAG IT Support Copilot | Campus Knowledge Assistant |
|---|---|---|
| Core problem solved | Routing across KB, web search, small talk & fallback | Safe, cited policy Q&A with strict role boundaries |
| Orchestration | LangGraph state machine (4 paths) | Default `CHAIN` + optional `LANGGRAPH` mode |
| Retrieval | Pinecone + BM25 + RRF + cross-encoder | PostgreSQL (`pgvector` + GIN FTS) + RRF + FastEmbed/ONNX |
| Guardrails | Evidence grading + grounding check + 1 retry | SQL-enforced RBAC + versioning + refusal without LLM |
| Observability & Tests | LangSmith, 87-Q eval, CI smoke gate, 8 unit tests | Optional Langfuse, 50-Q benchmark, 38 unit tests |

---
