"""documents.ocr_pages: how many pages were read by OCR (scanned PDFs, ADR-020)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-24

NULL for documents parsed before this revision (and for documents not parsed yet); 0 = no OCR. Downgrade drops
the column: the parsed text and chunks stay, only the "read by OCR" note is lost.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("ocr_pages", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("documents", "ocr_pages")
