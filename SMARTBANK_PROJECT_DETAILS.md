# SmartBank Project Details

## 1. Project Summary

**SmartBank** is an employee-only banking intelligence and reporting platform. It combines a Streamlit user interface, FastAPI backend, SQLAlchemy database layer, banking analytics, a conversational AI assistant, RAG policy retrieval, MCP tools, and downloadable reports.

The platform supports authorized reporting and decision support. It is not intended to:

- Approve or reject loans.
- Execute financial transactions.
- Modify customer balances.
- Change loan records.
- Make autonomous credit decisions.
- Execute arbitrary SQL.

All financial results are expected to come from database queries or authorized analytics services. AI output must not invent missing financial data.

## 2. Technology Stack

### Frontend

- Streamlit
- Custom CSS
- Plotly
- Pandas
- Interactive tables and metrics
- Server-Sent Events for streamed assistant responses

### Backend

- Python
- FastAPI
- Pydantic
- Pydantic Settings
- SQLAlchemy 2.0
- Alembic
- JWT authentication
- PyJWT
- PBKDF2-SHA256 password hashing

### Database

- SQLite for local development
- MySQL 8.4 for Docker deployment
- Relational SQLAlchemy models
- Synthetic seed data
- Alembic migrations

### AI and RAG

- LangChain
- LangGraph
- OpenAI chat model
- OpenAI embeddings
- ChromaDB
- Lexical policy fallback
- Page-aware PDF extraction
- MCP Python SDK

### Reporting and Deployment

- CSV exports
- Excel exports with OpenPyXL
- PDF exports with ReportLab
- Docker
- Docker Compose
- Environment-based configuration

## 3. Implemented Features

### Authentication and Employee Access

- Employee login using email and password.
- JWT bearer-token authentication.
- Admin, Branch Manager, Banking Employee, and Auditor roles.
- Employee profile endpoint.
- Branch-level result restrictions for branch managers and banking employees.
- Passwords are hashed rather than stored as plaintext.
- Legacy plaintext passwords are accepted only outside production through a compatibility setting.

Key file:

- [backend/core/security.py](/Users/chulbul/PycharmProjects/smart-bnking/backend/core/security.py)

### Banking Dashboard

The Streamlit workspace provides:

- Total deposits.
- Total withdrawals.
- Net cash flow.
- Outstanding loan portfolio.
- Active loan count.
- Overdue loan count.
- Cash-flow trends.
- Loan-status distribution.
- Recent transactions.
- A premium navy-and-indigo enterprise interface.

Key file:

- [frontend/app.py](/Users/chulbul/PycharmProjects/smart-bnking/frontend/app.py)

### Database Management APIs

The FastAPI application exposes read-only APIs for:

- Employees.
- Branches.
- Customers.
- Accounts.
- Loans.
- Loan payments.
- Recent transactions.
- Audit logs.
- Banking policies.
- Reports.
- AI assistant operations.

Customer, account, loan, and payment APIs support pagination or filtering.

Key file:

- [backend/api/routes.py](/Users/chulbul/PycharmProjects/smart-bnking/backend/api/routes.py)

### Banking Analytics

The analytics module calculates the following values from SQL queries:

#### Transaction Analytics

- Daily cash inflow.
- Daily cash outflow.
- Daily net cash flow.
- Previous-business-day inflow and outflow.
- Transaction count.
- Monthly transaction summary.
- Monthly transactions grouped by transaction type.
- Deposit and withdrawal comparison.
- Transaction trends across date ranges.

#### Loan Analytics

- Loan summary grouped by status.
- Total outstanding loan amount.
- Active loan count.
- Closed loan count.
- Overdue loan count.
- Overdue loan records.
- Loan outstanding amounts.

#### Branch Analytics

- Branch transaction count.
- Branch transaction volume.
- Branch ranking by verified transaction volume.
- Branch performance exports.

Key implementation:

- [backend/api/routes.py](/Users/chulbul/PycharmProjects/smart-bnking/backend/api/routes.py:212)

### AI Banking Assistant

The assistant supports:

- Natural-language questions.
- Suggested prompts.
- Verified database answers.
- Streaming responses.
- Chat-history persistence.
- Employee-scoped conversations.
- Follow-up question context.
- Best-matched policy citations.
- Interactive data tables.
- Loading and routing status.

Example supported queries include:

- Show today's cash inflow and outflow.
- Show customers with overdue loans.
- What is the personal loan procedure?
- Show the 30-day banking overview.
- Search internal policy documents.

Key implementation:

- [backend/api/routes.py](/Users/chulbul/PycharmProjects/smart-bnking/backend/api/routes.py:407)
- [ai/graph.py](/Users/chulbul/PycharmProjects/smart-bnking/ai/graph.py)
- [ai/llm.py](/Users/chulbul/PycharmProjects/smart-bnking/ai/llm.py)

### Conversation Sessions

Each employee can:

- Create a named conversation.
- Retrieve conversation messages.
- Continue follow-up questions.
- Search conversations by title.
- Archive conversations.
- Prevent access to another employee's sessions.

Conversation ownership is enforced at the backend boundary.

Key implementation:

- [backend/services/conversation.py](/Users/chulbul/PycharmProjects/smart-bnking/backend/services/conversation.py)
- [database/migrations/versions/0002_conversation_sessions.py](/Users/chulbul/PycharmProjects/smart-bnking/database/migrations/versions/0002_conversation_sessions.py)

### Banking Policy RAG

The RAG subsystem provides:

- Internal policy document storage.
- PDF upload and validation.
- Page-aware text extraction.
- Lexical policy search.
- Optional ChromaDB semantic retrieval.
- Optional OpenAI embeddings.
- Source filenames and page numbers.
- Relevant policy excerpts.
- Policy upload and deletion with authorization.

The included synthetic policy documents cover:

- Personal loan policy.
- Home loan policy.
- KYC guidelines.
- Account opening procedure.
- Transaction monitoring policy.
- Employee banking guidelines.

Key implementation:

- [rag/retriever.py](/Users/chulbul/PycharmProjects/smart-bnking/rag/retriever.py)
- [rag/ingestion.py](/Users/chulbul/PycharmProjects/smart-bnking/rag/ingestion.py)
- [rag/vector_store.py](/Users/chulbul/PycharmProjects/smart-bnking/rag/vector_store.py)
- [documents/banking_policies](/Users/chulbul/PycharmProjects/smart-bnking/documents/banking_policies)

### MCP Banking Tools

The separate MCP server exposes the following read-only tools:

- `get_daily_cash_flow`
- `get_monthly_transaction_summary`
- `get_branch_performance`
- `get_loan_summary`
- `get_overdue_loan_report`
- `get_customer_account_summary`
- `compare_monthly_deposits`
- `search_banking_policies`
- `generate_daily_operations_report`

The MCP tools do not expose transaction execution or account modification operations.

Key file:

- [mcp_server/server.py](/Users/chulbul/PycharmProjects/smart-bnking/mcp_server/server.py)

### Report Generation

The application supports:

- Transaction CSV exports.
- Excel transaction reports.
- Daily operations PDF reports.
- Branch-performance CSV reports.
- Loan-portfolio CSV reports.
- Overdue-loan CSV reports.
- Date ranges and generated report summaries.

Key file:

- [reports/service.py](/Users/chulbul/PycharmProjects/smart-bnking/reports/service.py)

### Audit Logging

The system records:

- Employee assistant queries.
- Conversation query executions.
- Policy PDF uploads.
- Policy PDF deletions.
- Employee, action, resource, details, and timestamps.

Audit logs are restricted to Admin and Auditor roles.

Key model:

- [backend/models/banking.py](/Users/chulbul/PycharmProjects/smart-bnking/backend/models/banking.py)

## 4. Database Design

The synthetic domain models include:

- Departments.
- Branches.
- Employees.
- Customers.
- Account types.
- Accounts.
- Transactions.
- Loans.
- Loan payments.
- Audit logs.
- Assistant messages.
- Conversation sessions.
- Conversation turns.

Relationships use primary keys and foreign keys. Date, status, email, customer number, and transaction indexes support filtering and reporting.

Key file:

- [backend/models/banking.py](/Users/chulbul/PycharmProjects/smart-bnking/backend/models/banking.py)

## 5. Synthetic Seed Data

The seed script generates:

- 10 branches.
- 100 synthetic customers.
- 150 accounts.
- 500 transactions.
- 100 loans.
- 300 loan-payment records.
- Demo employee accounts.
- Account types and departments.

The generated customers and financial records use synthetic values and do not represent real customers.

Key file:

- [database/seed_data.py](/Users/chulbul/PycharmProjects/smart-bnking/database/seed_data.py)

## 6. Security and Guardrails

Implemented controls include:

- JWT authentication.
- Backend permission checks.
- Role-based endpoint authorization.
- Branch-level record filtering.
- Read-only analytics and MCP tools.
- PBKDF2 password hashing.
- Environment-based secrets.
- Parameterized SQLAlchemy queries.
- Date and range validation.
- Policy upload format validation.
- Safe filenames.
- Audit logging.
- Employee-owned conversation sessions.
- System instructions preventing loans, transactions, record changes, and secret disclosure.
- Separation of verified tool results from LLM phrasing.
- Deterministic fallback when OpenAI is unavailable.

The LLM is not the source of banking calculations. Database analytics are calculated before any optional LLM paraphrasing.

## 7. LangGraph and Agent Concepts

The assistant workflow is organized around:

- A supervisor/router.
- Intent classification.
- A policy route.
- An analytics route.
- State managed by LangGraph.
- Conditional routing.
- Optional tool-enabled LLM integration.
- Verified database or retrieval output.
- A final response written in business language.

The current graph is a lightweight routing workflow. The LangChain tool boundary is available for expanding the workflow into a fuller tool-calling agent.

Key file:

- [ai/graph.py](/Users/chulbul/PycharmProjects/smart-bnking/ai/graph.py)

## 8. Main Project Structure

```text
smart-bnking/
├── ai/
│   ├── graph.py
│   ├── llm.py
│   └── tools.py
├── backend/
│   ├── api/
│   ├── core/
│   ├── models/
│   └── services/
├── config/
├── database/
│   ├── migrations/
│   ├── connection.py
│   └── seed_data.py
├── documents/
│   └── banking_policies/
├── frontend/
│   └── app.py
├── mcp_server/
│   └── server.py
├── rag/
│   ├── ingestion.py
│   ├── retriever.py
│   └── vector_store.py
├── reports/
│   └── service.py
├── tests/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## 9. Running the Application

Install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Configure environment values:

```bash
cp .env.example .env
```

Seed local data:

```bash
python -m database.seed_data
```

Start the API:

```bash
uvicorn backend.main:app --reload
```

Open:

- API documentation: `http://127.0.0.1:8000/docs`
- Health endpoint: `http://127.0.0.1:8000/health`

Start the dashboard:

```bash
streamlit run frontend/app.py
```

Open:

- Streamlit dashboard: `http://localhost:8501`

Run tests:

```bash
pytest
```

## 10. Demo Accounts

The seeded demo accounts are:

| Role | Email | Password |
|---|---|---|
| Admin | `admin@smartbank.example.com` | `demo-password` |
| Banking Employee | `employee@smartbank.example.com` | `demo-password` |

Demo credentials must be changed before any shared or production deployment.

## 11. Deployment with Docker

Docker Compose provides:

- A MySQL 8.4 database.
- A FastAPI application container.
- Environment-based database configuration.
- Persistent MySQL storage.

The current Compose file is designed for local or development use. Production deployment should replace demo passwords and JWT secrets and provide managed database credentials.
