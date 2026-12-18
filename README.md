# SmartBank

SmartBank is an employee-only banking intelligence platform for authorized reporting, analytics, policy retrieval, and AI-assisted decision support.

## Phase 1: architecture and environment foundation

The initial architecture is organized as modular application boundaries:

- `backend/` — FastAPI application, API routes, services, repositories, and domain models.
- `frontend/` — Streamlit application, pages, reusable components, styles, and assets.
- `database/` — SQLAlchemy connection/session code, seed data, and Alembic migrations.
- `ai/` — LLM configuration, LangGraph workflows, prompts, and read-only tools.
- `rag/` — PDF ingestion, chunking, embeddings, ChromaDB storage, and retrieval.
- `mcp_server/` — separately runnable, read-only MCP banking tools.
- `documents/` — synthetic/internal policy documents only.
- `reports/` — generated report output (ignored by Git).
- `tests/` — unit and integration tests.

The application includes the core database, authentication, read-only analytics, policy retrieval and management, audit logging, report exports, assistant routing, MCP boundaries, Docker configuration, and a premium Streamlit workspace. The local deterministic path remains usable without secrets; OpenAI and Chroma adapters are available for production RAG/LLM configuration.

## Dependencies

Runtime dependencies are pinned in `requirements.txt` and cover the planned stack: FastAPI, Streamlit, SQLAlchemy/Alembic, MySQL, Pydantic settings, LangChain/LangGraph, ChromaDB, OpenAI, Plotly, MCP, and report export. Install them in a project virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and provide local values before connecting external services. No secrets are committed.

## Run locally

```bash
uvicorn backend.main:app --reload
```

Then open `http://127.0.0.1:8000/docs` or request `http://127.0.0.1:8000/health`.

Seed synthetic data with `python -m database.seed_data`, then launch the dashboard with `streamlit run frontend/app.py`. Demo accounts use `admin@smartbank.example.com` and `employee@smartbank.example.com`, both with password `demo-password`; change these credentials before any shared deployment.

The dashboard includes Overview, AI Banking Assistant, Transaction Analytics, Loan Management, Branch Performance, Reports & Downloads, Banking Policy Centre, and Audit Logs. Reports support date ranges and CSV, Excel, and PDF downloads, plus specialized branch, loan, and overdue exports. Assistant history is persisted per employee, the API exposes an SSE streaming endpoint, suggested prompts display tool-routing status, and policy answers show the single best-matched citation.

The API also provides paginated read-only customer, account, loan, and payment endpoints. Policy administrators can upload and delete PDF documents; extracted PDF pages are searchable with source/page citations, and the Chroma adapter can index them when configured.

### Conversation sessions

Phase 11 adds employee-scoped conversation sessions without changing the legacy `assistant_messages` table. The new session APIs are:

- `GET/POST /api/v1/assistant/sessions`
- `GET/DELETE /api/v1/assistant/sessions/{session_id}/messages`
- `DELETE /api/v1/assistant/sessions/{session_id}`

Follow-up requests pass `session_id` to `/assistant/query` or `/assistant/stream`. Session ownership is checked at the backend boundary, and the additive Alembic migration is [0002_conversation_sessions.py](./database/migrations/versions/0002_conversation_sessions.py).

Run the tests with:

```bash
pytest
```

