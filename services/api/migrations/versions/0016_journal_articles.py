"""journal_articles: descriptions of articles harvested from open journals of Uzbekistan (ADR-039)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-29

Downgrade drops both tables; `python -m app.cli harvest-journals` fills them again.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "journal_articles",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("journal", sa.String(32), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("authors", postgresql.JSONB(), nullable=False),
        sa.Column("year", sa.Integer()),
        sa.Column("doi", sa.Text()),
        sa.Column("url", sa.Text()),
        sa.Column("pdf_url", sa.Text()),
        sa.Column("license", sa.String(40)),
        sa.Column("abstract", sa.Text()),
        sa.Column("title_text", sa.Text(), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("author_text", sa.Text(), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('simple', title_text), 'A') || "
                "setweight(to_tsvector('simple', left(body_text, 200000)), 'C')",
                persisted=True,
            ),
        ),
        sa.Column(
            "author_search",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple', author_text)", persisted=True),
        ),
    )
    op.create_index("ix_journal_articles_search", "journal_articles", ["search"], postgresql_using="gin")
    op.create_index(
        "ix_journal_articles_author_search", "journal_articles", ["author_search"], postgresql_using="gin"
    )
    op.create_table(
        "journal_harvests",
        sa.Column("journal", sa.String(32), primary_key=True),
        sa.Column("harvested_until", sa.String(32), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("journal_harvests")
    op.drop_table("journal_articles")
