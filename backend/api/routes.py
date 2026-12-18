"""Versioned REST endpoints and read-only analytics."""

import json
from pathlib import Path
from datetime import date, timedelta
from decimal import Decimal

import jwt
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from fastapi.responses import StreamingResponse

from backend.models import Account, AssistantMessage, AuditLog, Branch, ConversationSession, ConversationTurn, Customer, Employee, Loan, LoanPayment, Transaction
from backend.services.conversation import create_session, get_owned_session, recent_context, serialize_turn
from backend.core.security import verify_password
from ai.llm import grounded_response
from ai.graph import build_assistant_graph
from config.settings import get_settings
from database.connection import get_db
from rag.retriever import search_policies
from rag.ingestion import index_policy_pdf, list_policy_documents, store_policy_pdf
from reports.service import excel_bytes, pdf_bytes, report_summary, rows_csv, transaction_csv

router = APIRouter()
settings = get_settings()
bearer = HTTPBearer(auto_error=False)
RESTRICTED_ROLES = {"Branch Manager", "Banking Employee"}


def branch_restriction(employee: Employee, column):
    """Return a query predicate enforcing branch-level visibility for staff roles."""
    return column == employee.branch_id if employee.role in RESTRICTED_ROLES else None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class EmployeeResponse(BaseModel):
    id: int
    name: str
    email: str
    role: str
    branch_id: int | None

    model_config = ConfigDict(from_attributes=True)


class ConversationCreate(BaseModel):
    title: str = "New conversation"


def _token(employee: Employee) -> str:
    return jwt.encode({"sub": str(employee.id), "role": employee.role}, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def current_employee(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), token: str | None = Query(default=None), db: Session = Depends(get_db)) -> Employee:
    """Resolve a JWT from Authorization header or dashboard-compatible query parameter."""
    token = credentials.credentials if credentials else token
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        employee = db.get(Employee, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        employee = None
    if not employee or not employee.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return employee


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    employee = db.scalar(select(Employee).where(Employee.email == payload.email, Employee.is_active.is_(True)))
    if not employee or not verify_password(payload.password, employee.password_hash, allow_legacy=settings.app_env != "production"):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return TokenResponse(access_token=_token(employee))


@router.get("/employees/me", response_model=EmployeeResponse)
def me(employee: Employee = Depends(current_employee)) -> Employee:
    return employee


@router.get("/employees")
def employees(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    if employee.role not in {"Admin", "Auditor", "Branch Manager"}:
        raise HTTPException(status_code=403, detail="Admin, Auditor, or Branch Manager role required")
    query = select(Employee).order_by(Employee.name)
    restriction = branch_restriction(employee, Employee.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    return [{"id": row.id, "name": row.name, "email": row.email, "role": row.role, "branch_id": row.branch_id, "active": row.is_active} for row in db.scalars(query)]


@router.get("/assistant/history")
def assistant_history(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    rows = db.scalars(select(AssistantMessage).where(AssistantMessage.employee_id == employee.id).order_by(AssistantMessage.created_at.asc()).limit(limit)).all()
    return [{"id": row.id, "role": row.role, "content": row.content, "sources": json.loads(row.sources_json or "[]"), "created_at": row.created_at} for row in rows]


@router.delete("/assistant/history")
def clear_assistant_history(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    rows = db.scalars(select(AssistantMessage).where(AssistantMessage.employee_id == employee.id)).all()
    for row in rows:
        db.delete(row)
    db.commit()
    return {"deleted": len(rows)}


@router.get("/assistant/sessions")
def conversation_sessions(search: str | None = None, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(ConversationSession).where(ConversationSession.employee_id == employee.id, ConversationSession.is_archived.is_(False)).order_by(ConversationSession.updated_at.desc())
    if search:
        query = query.where(ConversationSession.title.ilike(f"%{search}%"))
    return [{"id": row.id, "title": row.title, "created_at": row.created_at, "updated_at": row.updated_at} for row in db.scalars(query)]


@router.post("/assistant/sessions", status_code=201)
def new_conversation(payload: ConversationCreate, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    session = create_session(db, employee, payload.title)
    return {"id": session.id, "title": session.title, "created_at": session.created_at, "updated_at": session.updated_at}


@router.get("/assistant/sessions/{session_id}/messages")
def conversation_messages(session_id: int, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    session = get_owned_session(db, employee, session_id)
    turns = db.scalars(select(ConversationTurn).where(ConversationTurn.session_id == session.id).order_by(ConversationTurn.created_at.asc())).all()
    return [serialize_turn(turn) for turn in turns]


@router.delete("/assistant/sessions/{session_id}")
def archive_conversation(session_id: int, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    session = get_owned_session(db, employee, session_id)
    session.is_archived = True
    db.commit()
    return {"id": session.id, "status": "archived"}


@router.get("/branches")
def branches(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(Branch).order_by(Branch.name)
    restriction = branch_restriction(employee, Branch.id)
    if restriction is not None:
        query = query.where(restriction)
    return [{"id": row.id, "code": row.code, "name": row.name, "city": row.city, "region": row.region} for row in db.scalars(query)]


@router.get("/customers")
def customers(search: str | None = None, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(Customer).join(Account, Account.customer_id == Customer.id).order_by(Customer.id).offset(offset).limit(limit).distinct()
    if search:
        query = query.where(Customer.full_name.ilike(f"%{search}%") | Customer.customer_number.ilike(f"%{search}%"))
    restriction = branch_restriction(employee, Account.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    return [{"id": row.id, "customer_number": row.customer_number, "full_name": row.full_name, "email": row.email, "kyc_status": row.kyc_status} for row in db.scalars(query)]


@router.get("/accounts")
def accounts(customer_id: int | None = None, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(Account).order_by(Account.id).offset(offset).limit(limit)
    if customer_id:
        query = query.where(Account.customer_id == customer_id)
    restriction = branch_restriction(employee, Account.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    return [{"id": row.id, "account_number": row.account_number, "customer_id": row.customer_id, "branch_id": row.branch_id, "balance": float(row.balance), "status": row.status} for row in db.scalars(query)]


@router.get("/loans")
def loans(status_filter: str | None = Query(default=None, alias="status"), limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(Loan).order_by(Loan.disbursement_date.desc()).offset(offset).limit(limit)
    if status_filter:
        query = query.where(Loan.status == status_filter)
    restriction = branch_restriction(employee, Loan.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    return [{"id": row.id, "customer_id": row.customer_id, "branch_id": row.branch_id, "loan_type": row.loan_type, "principal_amount": float(row.principal_amount), "outstanding_amount": float(row.outstanding_amount), "status": row.status, "disbursement_date": row.disbursement_date} for row in db.scalars(query)]


@router.get("/loan-payments")
def loan_payments(loan_id: int | None = None, limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(LoanPayment).join(Loan, Loan.id == LoanPayment.loan_id).order_by(LoanPayment.due_date.desc()).limit(limit)
    if loan_id:
        query = query.where(LoanPayment.loan_id == loan_id)
    restriction = branch_restriction(employee, Loan.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    return [{"id": row.id, "loan_id": row.loan_id, "amount": float(row.amount), "due_date": row.due_date, "paid_date": row.paid_date, "status": row.status} for row in db.scalars(query)]


@router.get("/transactions/recent")
def recent_transactions(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(Transaction).order_by(Transaction.transaction_date.desc(), Transaction.id.desc()).limit(limit)
    restriction = branch_restriction(employee, Transaction.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    rows = db.scalars(query).all()
    return [{"id": x.id, "date": x.transaction_date, "type": x.transaction_type, "amount": float(x.amount), "status": x.status, "description": x.description} for x in rows]


@router.get("/analytics/overview")
def overview(as_of: date | None = None, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    end = as_of or date.today()
    start = end - timedelta(days=30)
    completed = Transaction.status == "Completed"
    transaction_scope = branch_restriction(employee, Transaction.branch_id)
    loan_scope = branch_restriction(employee, Loan.branch_id)
    transaction_filters = [completed, Transaction.transaction_date.between(start, end)] + ([transaction_scope] if transaction_scope is not None else [])
    inflow = db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(*transaction_filters, Transaction.transaction_type.in_(["Deposit", "Transfer In"]))) or 0
    outflow = db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(*transaction_filters, Transaction.transaction_type.in_(["Withdrawal", "Transfer Out"]))) or 0
    loan_filters = [Loan.status.in_(["Active", "Overdue"])] + ([loan_scope] if loan_scope is not None else [])
    portfolio = db.scalar(select(func.coalesce(func.sum(Loan.outstanding_amount), 0)).where(*loan_filters)) or 0
    active = db.scalar(select(func.count(Loan.id)).where(Loan.status == "Active", *([loan_scope] if loan_scope is not None else []))) or 0
    overdue = db.scalar(select(func.count(Loan.id)).where(Loan.status == "Overdue", *([loan_scope] if loan_scope is not None else []))) or 0
    return {"period_start": start, "period_end": end, "total_deposits": float(inflow), "total_withdrawals": float(outflow), "net_cash_flow": float(Decimal(str(inflow)) - Decimal(str(outflow))), "loan_portfolio": float(portfolio), "active_loans": active, "overdue_loans": overdue}


@router.get("/analytics/daily-cash-flow")
def daily_cash_flow(as_of: date | None = None, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    day = as_of or date.today()
    previous = day - timedelta(days=1)
    while previous.weekday() >= 5:
        previous -= timedelta(days=1)
    scope = branch_restriction(employee, Transaction.branch_id)
    scope_filters = [Transaction.status == "Completed"] + ([scope] if scope is not None else [])
    def total(kind: str, target: date):
        return float(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(*scope_filters, Transaction.transaction_date == target, Transaction.transaction_type.in_([kind]))) or 0)
    def count(target: date):
        return db.scalar(select(func.count(Transaction.id)).where(*scope_filters, Transaction.transaction_date == target)) or 0
    inflow = total("Deposit", day) + total("Transfer In", day)
    outflow = total("Withdrawal", day) + total("Transfer Out", day)
    previous_inflow = total("Deposit", previous) + total("Transfer In", previous)
    previous_outflow = total("Withdrawal", previous) + total("Transfer Out", previous)
    return {"date": day, "inflow": inflow, "outflow": outflow, "net_cash_flow": inflow - outflow, "transaction_count": count(day), "previous_business_day": previous, "previous_inflow": previous_inflow, "previous_outflow": previous_outflow}


@router.get("/analytics/monthly-transactions")
def monthly_transactions(year: int, month: int = Query(..., ge=1, le=12), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1) - timedelta(days=1)
    query = select(Transaction.transaction_type, func.count(Transaction.id), func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.status == "Completed", Transaction.transaction_date.between(start, end)).group_by(Transaction.transaction_type)
    scope = branch_restriction(employee, Transaction.branch_id)
    if scope is not None:
        query = query.where(scope)
    rows = db.execute(query).all()
    return {"start": start, "end": end, "by_type": [{"type": kind, "count": count, "amount": float(amount)} for kind, count, amount in rows]}


@router.get("/analytics/compare-deposits")
def compare_deposits(year: int, month: int = Query(..., ge=1, le=12), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    current_start = date(year, month, 1)
    current_end = date(year + (month == 12), 1 if month == 12 else month + 1, 1) - timedelta(days=1)
    previous_end = current_start - timedelta(days=1)
    previous_start = previous_end.replace(day=1)
    scope = branch_restriction(employee, Transaction.branch_id)
    def total(start: date, end: date):
        filters = [Transaction.status == "Completed", Transaction.transaction_type == "Deposit", Transaction.transaction_date.between(start, end)] + ([scope] if scope is not None else [])
        return float(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(*filters)) or 0)
    current = total(current_start, current_end); previous = total(previous_start, previous_end)
    return {"current_month": current, "previous_month": previous, "change": current - previous, "change_percent": round((current - previous) / previous * 100, 2) if previous else None}


@router.get("/analytics/branches")
def branch_performance(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(Branch.name, func.count(Transaction.id).label("transactions"), func.coalesce(func.sum(Transaction.amount), 0).label("volume")).join(Transaction, Transaction.branch_id == Branch.id).where(Transaction.status == "Completed").group_by(Branch.id).order_by(func.sum(Transaction.amount).desc())
    restriction = branch_restriction(employee, Branch.id)
    if restriction is not None:
        query = query.where(restriction)
    rows = db.execute(query).all()
    return [{"branch": name, "transactions": count, "volume": float(volume)} for name, count, volume in rows]


@router.get("/analytics/loans")
def loan_summary(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    query = select(Loan.status, func.count(Loan.id), func.coalesce(func.sum(Loan.outstanding_amount), 0)).group_by(Loan.status)
    restriction = branch_restriction(employee, Loan.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    rows = db.execute(query).all()
    return {status: {"count": count, "outstanding": float(amount)} for status, count, amount in rows}


@router.get("/analytics/overdue-loans")
def overdue_loans(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    query = select(Loan).where(Loan.status == "Overdue").order_by(Loan.outstanding_amount.desc())
    restriction = branch_restriction(employee, Loan.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    rows = db.scalars(query).all()
    return [{"id": x.id, "customer_id": x.customer_id, "branch_id": x.branch_id, "outstanding": float(x.outstanding_amount), "disbursement_date": x.disbursement_date} for x in rows]


@router.get("/audit-logs")
def audit_logs(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    if employee.role not in {"Admin", "Auditor"}:
        raise HTTPException(status_code=403, detail="Auditor or Admin role required")
    return [{"id": x.id, "action": x.action, "resource": x.resource, "details": x.details, "created_at": x.created_at} for x in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100))]


@router.get("/policies/search")
def policies(query: str = Query(..., min_length=2), employee: Employee = Depends(current_employee)) -> dict:
    return {"query": query, "results": search_policies(query)}


@router.get("/policies/documents")
def policy_documents(employee: Employee = Depends(current_employee)) -> dict:
    return {"documents": list_policy_documents()}


@router.post("/policies/documents", status_code=201)
def upload_policy(file: UploadFile = File(...), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    if employee.role not in {"Admin", "Auditor"}:
        raise HTTPException(status_code=403, detail="Admin or Auditor role required")
    try:
        filename = store_policy_pdf(file.file, file.filename or "policy.pdf")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(AuditLog(employee_id=employee.id, action="policy_upload", resource=filename, details="Policy PDF uploaded"))
    db.commit()
    indexed = 0
    try:
        indexed = index_policy_pdf((Path(__file__).resolve().parents[2] / "documents" / "banking_policies" / filename))
    except Exception:
        # Lexical/page-aware retrieval remains available when Chroma or embeddings are not configured.
        pass
    return {"filename": filename, "status": "stored", "indexed_chunks": indexed}


@router.delete("/policies/documents/{filename}")
def delete_policy(filename: str, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    if employee.role not in {"Admin", "Auditor"}:
        raise HTTPException(status_code=403, detail="Admin or Auditor role required")
    target = Path(__file__).resolve().parents[2] / "documents" / "banking_policies" / Path(filename).name
    if not target.exists():
        raise HTTPException(status_code=404, detail="Policy document not found")
    target.unlink()
    db.add(AuditLog(employee_id=employee.id, action="policy_delete", resource=target.name, details="Policy document deleted"))
    db.commit()
    return {"filename": target.name, "status": "deleted"}


@router.get("/reports/transactions.csv")
def transaction_report(start: date | None = None, end: date | None = None, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> StreamingResponse:
    return StreamingResponse(iter([transaction_csv(db, start, end)]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=transactions.csv"})


def _date_range(start: date | None, end: date | None) -> tuple[date, date]:
    end = end or date.today()
    return start or end, end


@router.get("/reports/summary")
def report_summary_api(start: date | None = None, end: date | None = None, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    return report_summary(db, start, end)


@router.get("/reports/transactions.xlsx")
def transaction_excel(start: date | None = None, end: date | None = None, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> StreamingResponse:
    return StreamingResponse(iter([excel_bytes(db, start, end)]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=transactions.xlsx"})


@router.get("/reports/operations.pdf")
def operations_pdf(start: date | None = None, end: date | None = None, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> StreamingResponse:
    return StreamingResponse(iter([pdf_bytes(db, start, end)]), media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=operations-report.pdf"})


@router.get("/reports/branch-performance.csv")
def branch_report(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> StreamingResponse:
    data = branch_performance(db, employee)
    return StreamingResponse(iter([rows_csv(["branch", "transactions", "volume"], [[x["branch"], x["transactions"], x["volume"]] for x in data])]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=branch-performance.csv"})


@router.get("/reports/loan-portfolio.csv")
def loan_report(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> StreamingResponse:
    data = loan_summary(db, employee)
    return StreamingResponse(iter([rows_csv(["status", "count", "outstanding"], [[key, value["count"], value["outstanding"]] for key, value in data.items()])]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=loan-portfolio.csv"})


@router.get("/reports/overdue-loans.csv")
def overdue_report(db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> StreamingResponse:
    data = overdue_loans(db, employee)
    return StreamingResponse(iter([rows_csv(["id", "customer_id", "branch_id", "outstanding", "disbursement_date"], [[x["id"], x["customer_id"], x["branch_id"], x["outstanding"], x["disbursement_date"]] for x in data])]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=overdue-loans.csv"})


@router.get("/analytics/trends")
def trends(start: date | None = None, end: date | None = None, db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> list[dict]:
    start, end = _date_range(start, end)
    query = select(Transaction.transaction_date, Transaction.transaction_type, func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.status == "Completed", Transaction.transaction_date.between(start, end)).group_by(Transaction.transaction_date, Transaction.transaction_type).order_by(Transaction.transaction_date)
    restriction = branch_restriction(employee, Transaction.branch_id)
    if restriction is not None:
        query = query.where(restriction)
    rows = db.execute(query).all()
    return [{"date": day, "type": kind, "amount": float(amount)} for day, kind, amount in rows]


@router.post("/assistant/query")
def assistant_query(query: str = Query(..., min_length=2), session_id: int | None = Query(default=None), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> dict:
    """Guarded deterministic assistant router; LLM orchestration can consume these verified tools."""
    conversation = get_owned_session(db, employee, session_id) if session_id is not None else None
    context = recent_context(db, conversation) if conversation else []
    previous_user_question = next((item["content"] for item in reversed(context) if item["role"] == "user"), None)
    lowered = query.lower()
    effective_query = f"{previous_user_question} {query}" if previous_user_question and any(word in lowered for word in ("compare", "same", "those", "it", "them")) else query
    graph_state = build_assistant_graph().invoke({"question": effective_query})
    db.add(AuditLog(employee_id=employee.id, action="assistant_query", resource="assistant", details=f"Routed employee question: {query[:200]}"))
    db.add(AssistantMessage(employee_id=employee.id, role="user", content=query, sources_json="[]"))
    db.commit()
    if graph_state.get("route") == "policy":
        result = {"mode": "policy", "answer": "The best-matched internal policy source is shown below.", "sources": search_policies(effective_query, limit=1)}
    elif "overdue" in lowered:
        result = {"mode": "analytics", "answer": "Verified overdue-loan results are available below.", "data": overdue_loans(db, employee)}
    elif any(word in lowered for word in ["cash inflow", "cash outflow", "today", "daily cash"]):
        result = {"mode": "analytics", "answer": "Verified daily cash-flow metrics, including previous-business-day comparison.", "data": [daily_cash_flow(None, db, employee)]}
    else:
        result = {"mode": "analytics", "answer": "Verified 30-day banking overview.", "data": overview(None, db, employee)}
    try:
        phrased = grounded_response(query, result)
        if phrased:
            result["answer"] = phrased
    except Exception:
        # A missing/invalid provider must never break verified local analytics.
        pass
    if conversation:
        conversation_turns = [
            ConversationTurn(session_id=conversation.id, role="user", content=query, sources_json="[]", data_json="null"),
            ConversationTurn(session_id=conversation.id, role="assistant", content=result["answer"], sources_json=json.dumps(result.get("sources", []), default=str), data_json=json.dumps(result.get("data"), default=str)),
        ]
        db.add_all(conversation_turns)
        db.add(AuditLog(employee_id=employee.id, action="conversation_query", resource=str(conversation.id), details="Authorized conversation turn executed"))
    db.add(AssistantMessage(employee_id=employee.id, role="assistant", content=result["answer"], sources_json=json.dumps(result.get("sources", []), default=str)))
    db.commit()
    return result


@router.post("/assistant/stream")
def assistant_stream(query: str = Query(..., min_length=2), session_id: int | None = Query(default=None), db: Session = Depends(get_db), employee: Employee = Depends(current_employee)) -> StreamingResponse:
    """Stream the verified assistant summary as server-sent events."""
    result = assistant_query(query, session_id, db, employee)
    answer = result["answer"]

    def events():
        for word in answer.split():
            yield f"data: {json.dumps({'token': word + ' '})}\n\n"
        yield f"data: {json.dumps({'done': True, 'mode': result['mode'], 'data': result.get('data'), 'sources': result.get('sources', [])}, default=str)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
