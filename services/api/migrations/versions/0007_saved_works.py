"""saved_works reference library (stage 4)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "saved_works",
        sa.Column(
            "id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(400), nullable=False),
        sa.Column("doi", sa.String(300)),
        sa.Column("reference", postgresql.JSONB(), nullable=False),
        sa.Column("work", postgresql.JSONB()),
        sa.Column("meta_provenance", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ux_saved_works_user_key", "saved_works", ["user_id", "key"], unique=True)
    op.create_index("ix_saved_works_user_created", "saved_works", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_saved_works_user_created", table_name="saved_works")
    op.drop_index("ux_saved_works_user_key", table_name="saved_works")
    op.drop_table("saved_works")
