"""Employee-scoped conversation persistence helpers."""

import json

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import ConversationSession, ConversationTurn, Employee


def get_owned_session(db: Session, employee: Employee, session_id: int) -> ConversationSession:
    session = db.scalar(select(ConversationSession).where(ConversationSession.id == session_id, ConversationSession.employee_id == employee.id, ConversationSession.is_archived.is_(False)))
    if not session:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return session


def create_session(db: Session, employee: Employee, title: str = "New conversation") -> ConversationSession:
    session = ConversationSession(employee_id=employee.id, title=title[:160] or "New conversation")
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def serialize_turn(turn: ConversationTurn) -> dict:
    return {"id": turn.id, "role": turn.role, "content": turn.content, "sources": json.loads(turn.sources_json or "[]"), "data": json.loads(turn.data_json or "null"), "created_at": turn.created_at}


def recent_context(db: Session, session: ConversationSession, limit: int = 8) -> list[dict]:
    turns = db.scalars(select(ConversationTurn).where(ConversationTurn.session_id == session.id).order_by(ConversationTurn.created_at.desc()).limit(limit)).all()
    return [serialize_turn(turn) for turn in reversed(turns)]
