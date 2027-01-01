"""articles inside an uploaded collection (ADR-048)

Revision ID: 0018
Revises: 0017
Create Date: 2027-01-01

document_chunks.article: {"title", "authors"} of the article a part is from; NULL: not a collection, or not
sure. documents.articles: how many articles were told apart. Downgrade drops both: the citation is then the
title of the file and the page, as before.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("document_chunks", sa.Column("article", postgresql.JSONB()))
    op.add_column("documents", sa.Column("articles", sa.Integer()))


def downgrade() -> None:
    op.drop_column("documents", "articles")
    op.drop_column("document_chunks", "article")
