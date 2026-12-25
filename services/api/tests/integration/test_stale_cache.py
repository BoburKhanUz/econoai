"""Stale-if-error on the real Postgres cache: when a live request fails, the last real response is served
(marked cached, original retrieved_at); with nothing saved the failure is reported as before.
HTTP is an httpx MockTransport serving recorded fixtures, so no network is used."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.connectors.cache import STALE_KEEP_DAYS, cache_key, put_payload
from app.connectors.crossref import CrossrefConnector
from app.connectors.openalex import OpenAlexConnector
from app.connectors.service import run_search
from app.connectors.types import ConnectorError, SearchQuery
from app.references.crossref import lookup_doi
from app.research.topics import fetch_cached
from tests.integration.test_worldbank_import import BODY, env, login  # noqa: F401 (env is a fixture)

pytestmark = pytest.mark.integration
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "connectors"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def switchable(ok_body: bytes, mode: dict, calls: list[str]):
    def handler(req: httpx.Request):
        calls.append(str(req.url))
        if mode["down"] == "connect":
            raise httpx.ConnectError("no network", request=req)
        if mode["down"]:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, content=ok_body)

    return httpx.MockTransport(handler)


def same_time(a, b) -> bool:
    """The cache row's retrieved_at is taken next to the provenance time, microseconds apart."""
    a, b = (datetime.fromisoformat(x) if isinstance(x, str) else x for x in (a, b))
    return abs((a - b).total_seconds()) < 1


def fetched_before(t, cutoff: datetime) -> bool:
    """A stale answer keeps the original fetch time, which is older than the moment the row expired."""
    return (datetime.fromisoformat(t) if isinstance(t, str) else t) < cutoff


def expire_all(db, days: float = 1) -> datetime:
    cutoff = datetime.now(UTC)
    with db.begin() as c:
        c.execute(
            text("UPDATE connector_cache SET expires_at = now() - make_interval(days => :d)"), {"d": days}
        )
    return cutoff


@pytest.fixture
def clean(migrated_db):
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE connector_cache"))
    return sessionmaker(bind=migrated_db, expire_on_commit=False)


@pytest.mark.anyio
@pytest.mark.parametrize("failure", ["connect", "http503"])
async def test_search_serves_expired_page_when_live_request_fails(migrated_db, clean, failure):
    mode, calls = {"down": False}, []
    oa = OpenAlexConnector(
        user_agent="t", transport=switchable((FIX / "openalex_search.json").read_bytes(), mode, calls)
    )
    q = SearchQuery(text="remittances household consumption", limit=3)
    first = await run_search(q, {"openalex": oa}, session_factory=clean, ttl_hours=1, overall_timeout=10)
    assert first.sources[0].status == "ok" and not first.sources[0].stale

    expire_all(migrated_db)
    mode["down"] = "connect" if failure == "connect" else True
    res = await run_search(q, {"openalex": oa}, session_factory=clean, ttl_hours=1, overall_timeout=10)
    s = res.sources[0]
    assert len(calls) == 2  # the expired row did not hide the live attempt
    assert s.status == "ok" and s.cached and s.stale and "Jonli so‘rov bajarilmadi" in s.detail
    assert len(res.works) == 3
    w, w0 = res.works[0].work, first.works[0].work
    assert w.provenance.cached and not w.provenance.is_sample
    assert w.provenance.retrieved_at == w0.provenance.retrieved_at  # the age stays visible

    # Network back: a live answer replaces the stale one.
    mode["down"] = False
    live = await run_search(q, {"openalex": oa}, session_factory=clean, ttl_hours=1, overall_timeout=10)
    assert not live.sources[0].cached and not live.sources[0].stale


@pytest.mark.anyio
async def test_search_without_saved_response_still_reports_the_failure(clean):
    oa = OpenAlexConnector(user_agent="t", transport=switchable(b"", {"down": True}, []))
    res = await run_search(
        SearchQuery(text="nothing cached", limit=3),
        {"openalex": oa},
        session_factory=clean,
        ttl_hours=1,
        overall_timeout=10,
    )
    assert res.sources[0].status == "unavailable" and not res.sources[0].stale and res.works == []


def test_expired_rows_are_kept_for_stale_keep_days_then_removed(migrated_db, clean):
    with clean() as db:
        put_payload(db, "old", "openalex", {"x": 1}, 1, "u")
        put_payload(db, "recent", "openalex", {"x": 2}, 1, "u")
    with migrated_db.begin() as c:
        c.execute(
            text("UPDATE connector_cache SET expires_at = now() - interval '1 day' WHERE key = 'recent'")
        )
        c.execute(
            text(
                "UPDATE connector_cache SET expires_at = now() - make_interval(days => :d) WHERE key = 'old'"
            ),
            {"d": STALE_KEEP_DAYS + 1},
        )
    from app.connectors.cache import put_cached
    from app.connectors.types import SearchPage

    with clean() as db:  # any successful write prunes
        put_cached(db, "new", SearchPage(source="openalex", status="ok"), 1, "u")
    with migrated_db.connect() as c:
        keys = {r[0] for r in c.execute(text("SELECT key FROM connector_cache"))}
    assert keys == {"recent", "new"}


@pytest.mark.anyio
async def test_crossref_doi_lookup_falls_back_to_expired_answer(migrated_db, clean):
    body = json.dumps({"message": {"DOI": "10.1/x", "title": ["T"], "type": "journal-article"}}).encode()
    mode, calls = {"down": False}, []
    cr = CrossrefConnector(user_agent="t", transport=switchable(body, mode, calls))
    cr.min_interval_seconds = 0
    with clean() as db:
        first = await lookup_doi(cr, "10.1/x", db, ttl_hours=1)
    cutoff = expire_all(migrated_db)
    mode["down"] = "connect"
    with clean() as db:
        again = await lookup_doi(cr, "10.1/x", db, ttl_hours=1)
        assert again.provenance["cached"] is True and again.provenance["is_sample"] is False
        assert same_time(again.provenance["retrieved_at"], first.provenance["retrieved_at"])
        assert fetched_before(again.provenance["retrieved_at"], cutoff)
        assert again.reference.title == first.reference.title
        with pytest.raises(ConnectorError):  # an unknown DOI with nothing saved still fails
            await lookup_doi(cr, "10.1/other", db, ttl_hours=1)
    assert len(calls) == 3


@pytest.mark.anyio
async def test_topics_openalex_call_falls_back_to_expired_answer(migrated_db, clean):
    mode, calls = {"down": False}, []
    oa = OpenAlexConnector(user_agent="t", transport=switchable(b'{"group_by": []}', mode, calls))
    params = {"filter": "title_and_abstract.search:x", "group_by": "publication_year"}
    _, prov0 = await fetch_cached(oa, "/works", params, clean, 1)
    assert not prov0.cached
    cutoff = expire_all(migrated_db)
    mode["down"] = True
    body, prov = await fetch_cached(oa, "/works", params, clean, 1)
    assert body == {"group_by": []} and prov.cached and same_time(prov.retrieved_at, prov0.retrieved_at)
    assert fetched_before(prov.retrieved_at, cutoff)
    with pytest.raises(ConnectorError):
        await fetch_cached(oa, "/works", {**params, "filter": "other"}, clean, 1)
    assert cache_key("openalex", "/works", params)  # key derivation unchanged


def test_worldbank_import_uses_expired_cache_when_api_is_down(env, session):  # noqa: F811
    calls, mode = env
    c = login()
    r = c.post("/api/datasets/worldbank", json=BODY)
    assert r.status_code == 201, r.text
    cutoff = datetime.now(UTC)
    session.execute(text("UPDATE connector_cache SET expires_at = now() - interval '1 day'"))
    session.commit()
    mode["down"] = True
    n = len(calls)
    r2 = c.post("/api/datasets/worldbank", json=BODY)
    assert r2.status_code == 201, r2.text
    assert len(calls) > n  # the live request was tried first
    p, p0 = r2.json()["provenance"], r.json()["provenance"]
    assert p["cached"] is True and p["is_sample"] is False
    assert same_time(p["retrieved_at"], p0["retrieved_at"])
    assert fetched_before(p["retrieved_at"], cutoff)
    assert r2.json()["preview"] == r.json()["preview"]
    # Served stale, and it says so: provenance flag (import and per indicator) and a report warning.
    assert p["stale"] is True and p0["stale"] is False
    assert p["indicator_meta"]["FP.CPI.TOTL.ZG"]["stale"] is True
    day = p0["retrieved_at"][:10]
    assert any(
        line.startswith("Diqqat: World Bank hozir javob bermadi") and f"FP.CPI.TOTL.ZG: {day}" in line
        for line in r2.json()["report"]
    )
