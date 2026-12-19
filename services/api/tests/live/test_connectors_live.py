"""Real API calls (rule: never mixed with fixtures). Deselected by default; CI job `live-connectors`.

A source that is rate-limited or unavailable is skipped with its status (a service-side condition);
parse errors, wrong statuses or empty results fail.
"""

import json
from pathlib import Path

import pytest

from app.connectors.registry import build_connectors
from app.connectors.service import run_search
from app.connectors.types import SearchQuery
from app.core.config import Settings

pytestmark = [pytest.mark.live, pytest.mark.anyio]
GOLDEN = json.loads((Path(__file__).parent / "golden_queries.json").read_text())["queries"]
SERVICE_SIDE = {"rate_limited", "unavailable"}


def connectors(*names):
    settings = Settings(_env_file=None, search_sources=",".join(names))
    return build_connectors(settings)


@pytest.mark.parametrize("source", ["openalex", "crossref", "arxiv"])
async def test_keyless_source_returns_real_works(source):
    conn = connectors(source)[source]
    q = "remittances" if source == "arxiv" else "remittances household consumption"
    page = await conn.search(SearchQuery(text=q, limit=5))
    if page.status in SERVICE_SIDE:
        pytest.skip(f"{source}: {page.status} ({page.detail})")
    assert page.status == "ok", page.detail
    assert page.works, "no works returned"
    for w in page.works:
        assert w.title and w.provenance.source == source and w.provenance.is_sample is False
        assert w.provenance.request_url and "api_key" not in w.provenance.request_url


async def test_scopus_without_key_sends_nothing_and_says_not_configured():
    conn = connectors("scopus")["scopus"]
    page = await conn.search(SearchQuery(text="remittances", limit=5))
    assert page.status == "not_configured" and page.works == []


@pytest.mark.parametrize("golden", GOLDEN, ids=[g["text"] for g in GOLDEN])
async def test_golden_query_returns_works_with_doi(golden):
    result = await run_search(
        SearchQuery(text=golden["text"], limit=10),
        connectors("openalex", "crossref"),
        session_factory=None,
        ttl_hours=0,
        overall_timeout=40,
    )
    statuses = {s.source: s.status for s in result.sources}
    if all(st in SERVICE_SIDE for st in statuses.values()):
        pytest.skip(f"all sources service-side unavailable: {statuses}")
    with_doi = [m.work for m in result.works if m.work.doi]
    assert len(with_doi) >= 3, (statuses, [m.work.title for m in result.works])
    titles = " ".join(w.title.lower() for w in with_doi)
    assert any(k in titles for k in golden["keywords"]), titles[:500]
