"""messages.analysis_run_id and messages.dataset_id: analysis turns inside a chat conversation

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-27

A chat conversation can now hold analysis turns (chat-first UI): the user message names the attached
dataset, the assistant message links the computed run (its table and chart come from the run). Both keys are
SET NULL on delete, so deleting a dataset or a run keeps the conversation text.
Downgrade drops both columns (the conversation text stays).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column(
            "analysis_run_id",
            sa.BigInteger(),
            sa.ForeignKey("analysis_runs.id", ondelete="SET NULL", name="messages_analysis_run_id_fkey"),
            nullable=True,
        ),
    )
    op.add_column(
        "messages",
        sa.Column(
            "dataset_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("datasets.id", ondelete="SET NULL", name="messages_dataset_id_fkey"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "dataset_id")
    op.drop_column("messages", "analysis_run_id")
