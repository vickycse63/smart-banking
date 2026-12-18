"""Read-only MCP server exposing approved banking analytics tools."""

from datetime import date, timedelta

from mcp.server.fastmcp import FastMCP
from sqlalchemy import func, select

from backend.models import Account, Branch, Customer, Loan, Transaction
from database.connection import SessionLocal
from rag.retriever import search_policies
from reports.service import report_summary

mcp = FastMCP("SmartBank Read-Only Banking Tools")


def _cash_flow(end: date) -> dict:
    db = SessionLocal()
    try:
        start = end - timedelta(days=1)
        completed = Transaction.status == "Completed"
        inflow = db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(completed, Transaction.transaction_date == end, Transaction.transaction_type.in_(["Deposit", "Transfer In"]))) or 0
        outflow = db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(completed, Transaction.transaction_date == end, Transaction.transaction_type.in_(["Withdrawal", "Transfer Out"]))) or 0
        count = db.scalar(select(func.count(Transaction.id)).where(completed, Transaction.transaction_date == end)) or 0
        previous = db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(completed, Transaction.transaction_date == start)) or 0
        return {"date": end, "inflow": float(inflow), "outflow": float(outflow), "net": float(inflow - outflow), "transaction_count": count, "previous_day_volume": float(previous)}
    finally:
        db.close()


@mcp.tool()
def get_daily_cash_flow(as_of: str | None = None) -> dict:
    """Return verified daily cash-flow metrics; read-only."""
    return _cash_flow(date.fromisoformat(as_of) if as_of else date.today())


@mcp.tool()
def get_monthly_transaction_summary(year: int, month: int) -> dict:
    """Return verified monthly transaction totals."""
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1) - timedelta(days=1)
    db = SessionLocal()
    try:
        rows = db.execute(select(Transaction.transaction_type, func.count(Transaction.id), func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.status == "Completed", Transaction.transaction_date.between(start, end)).group_by(Transaction.transaction_type)).all()
        return {"start": start, "end": end, "by_type": [{"type": kind, "count": count, "amount": float(amount)} for kind, count, amount in rows]}
    finally:
        db.close()


@mcp.tool()
def get_branch_performance() -> list[dict]:
    """Return read-only branch transaction performance."""
    db = SessionLocal()
    try:
        rows = db.execute(select(Branch.name, func.count(Transaction.id), func.coalesce(func.sum(Transaction.amount), 0)).join(Transaction, Transaction.branch_id == Branch.id).where(Transaction.status == "Completed").group_by(Branch.id).order_by(func.sum(Transaction.amount).desc())).all()
        return [{"branch": name, "transactions": count, "volume": float(volume)} for name, count, volume in rows]
    finally:
        db.close()


@mcp.tool()
def get_loan_summary() -> dict:
    """Return read-only loan portfolio totals by status."""
    db = SessionLocal()
    try:
        rows = db.execute(select(Loan.status, func.count(Loan.id), func.coalesce(func.sum(Loan.outstanding_amount), 0)).group_by(Loan.status)).all()
        return {status: {"count": count, "outstanding": float(amount)} for status, count, amount in rows}
    finally:
        db.close()


@mcp.tool()
def get_overdue_loan_report() -> list[dict]:
    """Return read-only overdue loan records."""
    db = SessionLocal()
    try:
        return [{"id": row.id, "customer_id": row.customer_id, "outstanding": float(row.outstanding_amount), "status": row.status} for row in db.scalars(select(Loan).where(Loan.status == "Overdue").order_by(Loan.outstanding_amount.desc()))]
    finally:
        db.close()


@mcp.tool()
def get_customer_account_summary(customer_id: int) -> dict:
    """Return an authorized, read-only account summary for a customer ID."""
    db = SessionLocal()
    try:
        customer = db.get(Customer, customer_id)
        if not customer:
            return {"error": "Customer not found"}
        accounts = db.scalars(select(Account).where(Account.customer_id == customer_id)).all()
        return {"customer_id": customer_id, "customer_number": customer.customer_number, "account_count": len(accounts), "accounts": [{"account_number": row.account_number, "balance": float(row.balance), "status": row.status} for row in accounts]}
    finally:
        db.close()


@mcp.tool()
def compare_monthly_deposits(year: int, month: int) -> dict:
    """Compare deposits in the requested month with the preceding month."""
    current = date(year, month, 1)
    previous = current - timedelta(days=1)
    db = SessionLocal()
    try:
        def total(start: date, end: date):
            return float(db.scalar(select(func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.status == "Completed", Transaction.transaction_type == "Deposit", Transaction.transaction_date.between(start, end))) or 0)
        current_end = date(year + (month == 12), 1 if month == 12 else month + 1, 1) - timedelta(days=1)
        previous_start = previous.replace(day=1)
        return {"current_month": total(current, current_end), "previous_month": total(previous_start, previous), "change": total(current, current_end) - total(previous_start, previous)}
    finally:
        db.close()


@mcp.tool()
def search_banking_policies(query: str) -> list[dict]:
    """Search internal policy documents and return citations."""
    return search_policies(query, limit=1)


@mcp.tool()
def generate_daily_operations_report(as_of: str | None = None) -> dict:
    """Return a read-only structured daily operations report."""
    day = date.fromisoformat(as_of) if as_of else date.today()
    db = SessionLocal()
    try:
        return report_summary(db, day, day)
    finally:
        db.close()


if __name__ == "__main__":
    mcp.run()
