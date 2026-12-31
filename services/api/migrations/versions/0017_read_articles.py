"""read_articles: full texts of openly licensed articles the program has read (ADR-043)

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-31

Downgrade drops the table: the articles are read again when they are found.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "read_articles",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("work", postgresql.JSONB(), nullable=False),
        sa.Column("year", sa.Integer()),
        sa.Column("pdf_url", sa.Text(), nullable=False),
        sa.Column("license", sa.Text(), nullable=False),
        sa.Column("pages", postgresql.JSONB(), nullable=False),
        sa.Column("n_pages", sa.Integer(), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("search", postgresql.TSVECTOR(), nullable=False),
    )
    op.create_index("ix_read_articles_search", "read_articles", ["search"], postgresql_using="gin")
    op.create_index("ix_read_articles_retrieved_at", "read_articles", ["retrieved_at"])


def downgrade() -> None:
    op.drop_table("read_articles")
