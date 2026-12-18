from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.models import ConversationTurn, Employee
from backend.services.conversation import create_session, get_owned_session, recent_context, serialize_turn
from database.connection import Base


def test_conversation_helpers_scope_and_order() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    db = sessions()
    employee = Employee(name="Test Employee", email="test@example.com", password_hash="test", role="Admin")
    db.add(employee)
    db.commit()
    db.refresh(employee)

    conversation = create_session(db, employee, "Loan review")
    db.add_all([
        ConversationTurn(session_id=conversation.id, role="user", content="Show loan totals", sources_json="[]", data_json="null"),
        ConversationTurn(session_id=conversation.id, role="assistant", content="Verified result", sources_json="[]", data_json='{"total": 1}'),
    ])
    db.commit()

    assert get_owned_session(db, employee, conversation.id).title == "Loan review"
    context = recent_context(db, conversation)
    assert [turn["role"] for turn in context] == ["user", "assistant"]
    assert serialize_turn(db.query(ConversationTurn).first())["content"] == "Show loan totals"
    db.close()
