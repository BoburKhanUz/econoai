import pytest
from alembic import command
from sqlalchemy import text

pytestmark = pytest.mark.integration


def test_pgvector_extension_works(session):
    """Not only installed: a real cosine-distance query must work (ADR-003)."""
    session.execute(text("CREATE TEMP TABLE v (id int, e vector(3))"))
    session.execute(text("INSERT INTO v VALUES (1, '[1,0,0]'), (2, '[0,1,0]'), (3, '[0.9,0.1,0]')"))
    rows = session.execute(text("SELECT id FROM v ORDER BY e <=> '[1,0,0]' LIMIT 2")).scalars().all()
    assert rows == [1, 3]
    session.rollback()


def test_migrations_downgrade_and_upgrade_roundtrip(migrated_db, alembic_cfg):
    command.downgrade(alembic_cfg, "base")
    with migrated_db.connect() as c:
        assert c.execute(text("SELECT to_regclass('public.jobs')")).scalar() is None
    command.upgrade(alembic_cfg, "head")
    with migrated_db.connect() as c:
        assert c.execute(text("SELECT to_regclass('public.jobs')")).scalar() == "jobs"
