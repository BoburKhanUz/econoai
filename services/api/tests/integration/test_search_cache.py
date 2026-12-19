"""Search orchestration with the real Postgres cache (connectors use recorded fixtures, no network)."""

from pathlib import Path

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.connectors.arxiv import ArxivConnector
from app.connectors.openalex import OpenAlexConnector
from app.connectors.scopus import ScopusConnector
from app.connectors.service import run_search
from app.connectors.types import SearchQuery

pytestmark = pytest.mark.integration
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "connectors"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def counting(status: int, body: bytes, calls: list[int]):
    def handler(req):
        calls.append(1)
        return httpx.Response(status, content=body)

    return httpx.MockTransport(handler)


@pytest.mark.anyio
async def test_run_search_caches_ok_pages_only(migrated_db):
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE connector_cache"))
    factory = sessionmaker(bind=migrated_db, expire_on_commit=False)
    oa_calls: list[int] = []
    ax_calls: list[int] = []
    connectors = {
        "openalex": OpenAlexConnector(
            user_agent="t", transport=counting(200, (FIX / "openalex_search.json").read_bytes(), oa_calls)
        ),
        "arxiv": ArxivConnector(user_agent="t", transport=counting(503, b"busy", ax_calls)),
        "scopus": ScopusConnector(user_agent="t"),
    }
    connectors["arxiv"].min_interval_seconds = 0
    q = SearchQuery(text="remittances household consumption", limit=3)

    first = await run_search(q, connectors, session_factory=factory, ttl_hours=1, overall_timeout=10)
    by = {s.source: s for s in first.sources}
    assert by["openalex"].status == "ok" and not by["openalex"].cached and by["openalex"].returned == 3
    assert by["arxiv"].status == "unavailable"
    assert by["scopus"].status == "not_configured"
    assert len(first.works) == 3 and all(m.work.provenance.source == "openalex" for m in first.works)

    second = await run_search(q, connectors, session_factory=factory, ttl_hours=1, overall_timeout=10)
    by2 = {s.source: s for s in second.sources}
    assert by2["openalex"].cached and len(oa_calls) == 1  # served from Postgres
    assert len(ax_calls) == 2  # failures are never cached
    w = second.works[0].work
    assert w.provenance.cached and w.provenance.retrieved_at == first.works[0].work.provenance.retrieved_at

    with migrated_db.connect() as c:
        rows = c.execute(text("SELECT source, request_url FROM connector_cache")).all()
    assert [r.source for r in rows] == ["openalex"]
    assert "api_key" not in rows[0].request_url


def test_cache_migration_downgrade_and_upgrade(migrated_db, alembic_cfg):
    from alembic import command

    command.downgrade(alembic_cfg, "0003")
    with migrated_db.connect() as c:
        assert c.execute(text("SELECT to_regclass('connector_cache')")).scalar() is None
    command.upgrade(alembic_cfg, "head")
    with migrated_db.connect() as c:
        assert c.execute(text("SELECT to_regclass('connector_cache')")).scalar() == "connector_cache"
