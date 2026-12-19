"""Postgres cache for successful search pages. Keys exclude secrets (api keys, contact addresses)."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.connectors.types import SearchPage
from app.db.models import ConnectorCache


def cache_key(source: str, path: str, params: dict[str, Any]) -> str:
    raw = json.dumps({"s": source, "p": path, "q": params}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def get_cached(db: Session, key: str, now: datetime | None = None) -> SearchPage | None:
    now = now or datetime.now(UTC)
    row = db.scalar(select(ConnectorCache).where(ConnectorCache.key == key, ConnectorCache.expires_at > now))
    if row is None:
        return None
    page = SearchPage.model_validate(row.payload)
    for w in page.works:
        w.provenance.cached = True  # retrieved_at stays the original fetch time
    return page


def put_cached(db: Session, key: str, page: SearchPage, ttl_hours: float, request_url: str) -> None:
    if page.status != "ok" or ttl_hours <= 0:
        return
    now = datetime.now(UTC)
    values = {
        "key": key,
        "source": page.source,
        "request_url": request_url,
        "payload": page.model_dump(mode="json"),
        "retrieved_at": now,
        "expires_at": now + timedelta(hours=ttl_hours),
    }
    stmt = insert(ConnectorCache).values(**values)
    stmt = stmt.on_conflict_do_update(index_elements=["key"], set_={k: stmt.excluded[k] for k in values})
    db.execute(stmt)
    db.execute(delete(ConnectorCache).where(ConnectorCache.expires_at <= now))
    db.commit()


def get_payload(db: Session, key: str, now: datetime | None = None) -> tuple[dict[str, Any], datetime] | None:
    """Generic cached JSON payload (used by data connectors such as World Bank)."""
    now = now or datetime.now(UTC)
    row = db.scalar(select(ConnectorCache).where(ConnectorCache.key == key, ConnectorCache.expires_at > now))
    return (row.payload, row.retrieved_at) if row is not None else None


def put_payload(
    db: Session, key: str, source: str, payload: dict[str, Any], ttl_hours: float, request_url: str
) -> None:
    if ttl_hours <= 0:
        return
    now = datetime.now(UTC)
    values = {
        "key": key,
        "source": source,
        "request_url": request_url,
        "payload": payload,
        "retrieved_at": now,
        "expires_at": now + timedelta(hours=ttl_hours),
    }
    stmt = insert(ConnectorCache).values(**values)
    stmt = stmt.on_conflict_do_update(index_elements=["key"], set_={k: stmt.excluded[k] for k in values})
    db.execute(stmt)
    db.commit()
