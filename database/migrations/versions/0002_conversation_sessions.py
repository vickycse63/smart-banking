"""Add employee-scoped conversation sessions and turns.

This migration is additive and does not alter or delete existing banking data
or the legacy assistant_messages table.
"""

from alembic import op

from backend.models import banking  # noqa: F401
from database.connection import Base

revision = "0002_conversation_sessions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    for table in (banking.ConversationSession.__table__, banking.ConversationTurn.__table__):
        if not bind.dialect.has_table(bind, table.name):
            table.create(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    banking.ConversationTurn.__table__.drop(bind=bind, checkfirst=True)
    banking.ConversationSession.__table__.drop(bind=bind, checkfirst=True)
