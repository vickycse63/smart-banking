"""LangChain read-only tools used by the assistant supervisor."""

from datetime import date, timedelta

from langchain_core.tools import tool
from sqlalchemy import func, select

from backend.models import Loan, Transaction
from database.connection import SessionLocal
from rag.retriever import search_policies


@tool
def search_banking_policies_tool(query: str) -> list[dict]:
    """Retrieve the single best-matched internal policy citation."""
    return search_policies(query, limit=1)


@tool
def get_loan_summary_tool() -> dict:
    """Read-only loan portfolio summary grouped by status."""
    db = SessionLocal()
    try:
        rows = db.execute(select(Loan.status, func.count(Loan.id), func.coalesce(func.sum(Loan.outstanding_amount), 0)).group_by(Loan.status)).all()
        return {status: {"count": count, "outstanding": float(amount)} for status, count, amount in rows}
    finally:
        db.close()


@tool
def get_daily_cash_flow_tool(as_of: str = "") -> dict:
    """Read-only daily inflow/outflow calculation."""
    target = date.fromisoformat(as_of) if as_of else date.today()
    previous = target - timedelta(days=1)
    db = SessionLocal()
    try:
        def total(types: list[str], day: date):
            return float(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.status == "Completed", Transaction.transaction_date == day, Transaction.transaction_type.in_(types))) or 0)
        inflow = total(["Deposit", "Transfer In"], target)
        outflow = total(["Withdrawal", "Transfer Out"], target)
        return {"date": target, "inflow": inflow, "outflow": outflow, "net_cash_flow": inflow - outflow, "previous_day": previous}
    finally:
        db.close()


def banking_tools():
    return [search_banking_policies_tool, get_loan_summary_tool, get_daily_cash_flow_tool]
