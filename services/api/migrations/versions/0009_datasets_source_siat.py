"""datasets.source: allow 'siat' (SIAT connector imports, ADR-019)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22

Downgrade: the old constraint does not know 'siat', so SIAT imports are relabelled 'upload' first. Their
provenance (source "siat", licence, URLs) is kept, so the SIAT attribution in the UI and DOCX stays.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("datasets_source_check", "datasets", type_="check")
    op.create_check_constraint(
        "datasets_source_check", "datasets", "source IN ('upload', 'worldbank', 'siat')"
    )


def downgrade() -> None:
    op.execute("UPDATE datasets SET source = 'upload' WHERE source = 'siat'")
    op.drop_constraint("datasets_source_check", "datasets", type_="check")
    op.create_check_constraint("datasets_source_check", "datasets", "source IN ('upload', 'worldbank')")
