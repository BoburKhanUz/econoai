"""datasets.source: allow 'imf' (IMF WEO connector imports, ADR-021)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-24

Downgrade: the old constraint does not know 'imf', so IMF imports are relabelled 'upload' first. Their
provenance (source "imf", attribution, terms URL, request URLs) is kept, so the IMF attribution in the UI and
DOCX stays.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("datasets_source_check", "datasets", type_="check")
    op.create_check_constraint(
        "datasets_source_check", "datasets", "source IN ('upload', 'worldbank', 'siat', 'imf')"
    )


def downgrade() -> None:
    op.execute("UPDATE datasets SET source = 'upload' WHERE source = 'imf'")
    op.drop_constraint("datasets_source_check", "datasets", type_="check")
    op.create_check_constraint(
        "datasets_source_check", "datasets", "source IN ('upload', 'worldbank', 'siat')"
    )
