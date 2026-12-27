"""messages.tool and messages.tool_data: tools the AI picks inside a chat conversation

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-27

A chat turn can search the academic databases or answer from the user's documents (ADR-028). `tool` names what
produced an assistant message (NULL = plain chat or an attached-dataset analysis); `tool_data` keeps what the
answer cites (works with their provenance, document excerpts), so a reopened conversation shows the same sources.
For a user message `tool_data` holds the attached document ids.
Downgrade drops both columns (the conversation text stays).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("tool", sa.String(16), nullable=True))
    op.add_column("messages", sa.Column("tool_data", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "tool_data")
    op.drop_column("messages", "tool")
