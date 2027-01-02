"""read_articles.embedding: what a read article is about, for questions that do not ask for articles (ADR-050)

Revision ID: 0019
Revises: 0018
Create Date: 2027-01-02

The vector of the title and the abstract, by the local embedding model; untyped like document_chunks.embedding.
NULL: not computed yet (`python -m app.cli reembed-documents` or the next questions fill it in). Downgrade
drops both columns: they are computed again.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("read_articles", sa.Column("embedding_model", sa.String(200)))
    op.execute("ALTER TABLE read_articles ADD COLUMN embedding vector")


def downgrade() -> None:
    op.execute("ALTER TABLE read_articles DROP COLUMN embedding")
    op.drop_column("read_articles", "embedding_model")
