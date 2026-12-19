import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from tests.conftest import TEST_DB_URL


def _alembic_cfg() -> Config:
    from pathlib import Path

    return Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))


@pytest.fixture(scope="session")
def migrated_db():
    engine = create_engine(TEST_DB_URL)
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except OperationalError as e:
        pytest.skip(f"PostgreSQL not reachable at TEST_DATABASE_URL: {type(e).__name__}")
    command.upgrade(_alembic_cfg(), "head")
    yield engine
    engine.dispose()


@pytest.fixture
def session(migrated_db):
    from sqlalchemy.orm import sessionmaker

    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE jobs, worker_heartbeats, users RESTART IDENTITY CASCADE"))
    with sessionmaker(bind=migrated_db)() as s:
        yield s


@pytest.fixture
def alembic_cfg():
    return _alembic_cfg()
