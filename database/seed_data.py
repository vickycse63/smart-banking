"""Generate deterministic synthetic banking data for local development."""

import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from backend.models import Account, AccountType, Branch, Customer, Department, Employee, Loan, LoanPayment, Transaction
from backend.core.security import hash_password
from database.connection import Base, SessionLocal, engine


def seed() -> None:
    random.seed(42)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    if db.scalar(select(Employee).limit(1)):
        db.close()
        return
    departments = [Department(name=x) for x in ["Operations", "Loans", "Compliance", "Technology"]]
    branches = [Branch(code=f"BR-{i:03}", name=f"SmartBank {city}", city=city, region=region) for i, (city, region) in enumerate([("Mumbai", "West"), ("Pune", "West"), ("Delhi", "North"), ("Jaipur", "North"), ("Bengaluru", "South"), ("Chennai", "South"), ("Hyderabad", "South"), ("Kolkata", "East"), ("Ahmedabad", "West"), ("Kochi", "South")], 1)]
    types = [AccountType(name="Savings", minimum_balance=500), AccountType(name="Current", minimum_balance=1000), AccountType(name="Salary", minimum_balance=0)]
    db.add_all(departments + branches + types)
    db.flush()
    db.add(Employee(name="Aarav Sharma", email="admin@smartbank.example.com", password_hash=hash_password("demo-password"), role="Admin", branch_id=branches[0].id, department_id=departments[0].id))
    db.add(Employee(name="Priya Nair", email="employee@smartbank.example.com", password_hash=hash_password("demo-password"), role="Banking Employee", branch_id=branches[0].id, department_id=departments[0].id))
    customers = [Customer(customer_number=f"CUS-{i:05}", full_name=f"Synthetic Customer {i}", email=f"customer{i}@smartbank.example.com", phone=f"90000{i:05}") for i in range(1, 101)]
    db.add_all(customers)
    db.flush()
    accounts = [Account(account_number=f"SB{i:012}", customer_id=c.id, branch_id=random.choice(branches).id, account_type_id=random.choice(types).id, balance=Decimal(random.randint(5000, 250000))) for i, c in enumerate((customers * 2)[:150], 1)]
    db.add_all(accounts)
    db.flush()
    today = date.today()
    for i in range(500):
        kind = random.choice(["Deposit", "Withdrawal", "Transfer In", "Transfer Out"])
        db.add(Transaction(account_id=random.choice(accounts).id, branch_id=random.choice(branches).id, transaction_type=kind, amount=Decimal(random.randint(500, 50000)), transaction_date=today - timedelta(days=random.randint(0, 365)), description=f"Synthetic {kind.lower()}"))
    loans = []
    for i in range(100):
        principal = Decimal(random.randint(50000, 1000000))
        status = random.choice(["Active", "Active", "Closed", "Overdue"])
        loans.append(Loan(customer_id=random.choice(customers).id, branch_id=random.choice(branches).id, loan_type=random.choice(["Personal", "Home", "Business"]), principal_amount=principal, disbursed_amount=principal, outstanding_amount=principal if status != "Closed" else Decimal(0), status=status, disbursement_date=today - timedelta(days=random.randint(0, 720))))
    db.add_all(loans)
    db.flush()
    for loan in loans:
        for n in range(3):
            due = today - timedelta(days=random.randint(1, 180))
            db.add(LoanPayment(loan_id=loan.id, amount=Decimal(random.randint(1000, 25000)), due_date=due, paid_date=None if loan.status == "Overdue" else due, status="Overdue" if loan.status == "Overdue" else "Paid"))
    db.commit()
    db.close()


if __name__ == "__main__":
    seed()
