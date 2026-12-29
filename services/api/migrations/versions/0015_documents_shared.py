"""documents.shared: books an admin opened to every user (faculty library)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-29

Existing documents stay private (ADR-037). The audit log gets the two actions of sharing.
Downgrade makes every document private again and removes the audit entries of sharing (the older check does not
allow them).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = ("user_created", "role_changed", "deactivated", "activated", "password_reset")
NEW = ("document_shared", "document_unshared")
CHECK = "admin_audit_log_action_check"


def upgrade() -> None:
    op.add_column(
        "documents", sa.Column("shared", sa.Boolean(), server_default=sa.text("false"), nullable=False)
    )
    op.create_index("ix_documents_shared", "documents", ["created_at"], postgresql_where=sa.text("shared"))
    op.drop_constraint(CHECK, "admin_audit_log")
    op.create_check_constraint(CHECK, "admin_audit_log", f"action IN {OLD + NEW}")


def downgrade() -> None:
    op.execute("DELETE FROM admin_audit_log WHERE action IN ('document_shared', 'document_unshared')")
    op.drop_constraint(CHECK, "admin_audit_log")
    op.create_check_constraint(CHECK, "admin_audit_log", f"action IN {OLD}")
    op.drop_index("ix_documents_shared", table_name="documents")
    op.drop_column("documents", "shared")
