from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    # 30 connections for one process: PostgreSQL allows 100, the worker has a pool of its own.
    return create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)


def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency. Used with scope="function": the session closes when the endpoint returns, not when
    the response has been sent. An AI answer streams for minutes, and with the default scope each one kept a
    connection for all that time: 15 people asking at once would have stopped the whole application."""
    with get_sessionmaker()() as session:
        yield session
