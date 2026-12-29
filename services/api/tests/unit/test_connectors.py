"""Connector parsers and error mapping, using recorded real responses (tests/fixtures/connectors)."""

import json
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from app.connectors.arxiv import ArxivConnector
from app.connectors.crossref import CrossrefConnector
from app.connectors.openalex import OpenAlexConnector, abstract_from_inverted_index
from app.connectors.registry import build_connectors, enabled_sources
from app.connectors.scopus import ScopusConnector
from app.connectors.semantic_scholar import SemanticScholarConnector
from app.connectors.service import merge_pages
from app.connectors.types import SearchPage, SearchQuery, normalize_doi

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "connectors"
UA = "EconoAI-test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


def transport(status: int, body: bytes, seen: list[httpx.Request] | None = None, headers=None):
    def handler(req: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(req)
        return httpx.Response(status, content=body, headers=headers or {})

    return httpx.MockTransport(handler)


def fixture(name: str) -> bytes:
    return (FIX / name).read_bytes()


def test_normalize_doi():
    assert normalize_doi("https://doi.org/10.1234/ABC.def") == "10.1234/abc.def"
    assert normalize_doi("doi:10.5/x") == "10.5/x"
    assert normalize_doi("not-a-doi") is None
    assert normalize_doi(None) is None
    assert normalize_doi("DOI: 10.1016/J.WORLDDEV.2010.10.006.") == "10.1016/j.worlddev.2010.10.006"
    assert normalize_doi("https://www.doi.org/10.1093/qje/qjx024") == "10.1093/qje/qjx024"
    assert normalize_doi("doi.org/10.1093/qje/qjx024") == "10.1093/qje/qjx024"
    assert normalize_doi("10.1002%2Fjae.1") == "10.1002/jae.1"
    assert normalize_doi("10.1002/(SICI)1099-1255(199601)11:1<1::AID-JAE1>3.0.CO;2-Y") == (
        "10.1002/(sici)1099-1255(199601)11:1<1::aid-jae1>3.0.co;2-y"
    )
    for bad in ("10.", "10.1234", "10.1234/", "10.abc/x", "10.1/a b", "  "):
        assert normalize_doi(bad) is None, bad


def test_work_doi_is_normalized_whatever_the_origin():
    from datetime import UTC, datetime

    from app.connectors.types import Provenance, Work

    prov = Provenance(source="openalex", retrieved_at=datetime.now(UTC))
    w = Work(source_id="x", title="T", doi="https://doi.org/10.1/ABC", provenance=prov)
    assert w.doi == "10.1/abc"
    assert Work(source_id="x", title="T", doi="not a doi", provenance=prov).doi is None


def test_abstract_from_inverted_index():
    assert abstract_from_inverted_index({"world": [1], "hello": [0], "again": [2]}) == "hello world again"
    assert abstract_from_inverted_index(None) is None


@pytest.mark.anyio
async def test_openalex_parses_recorded_response_and_keeps_key_out_of_provenance():
    seen: list[httpx.Request] = []
    c = OpenAlexConnector(
        api_key=SecretStr("secret-key"),
        user_agent=UA,
        transport=transport(200, fixture("openalex_search.json"), seen),
    )
    page = await c.search(SearchQuery(text="remittances household consumption", year_from=2015, limit=3))
    assert page.status == "ok" and page.total and page.total > 1000
    assert len(page.works) == 3
    w = page.works[0]
    assert w.title.startswith("REMITTANCES, HOUSEHOLD CONSUMPTION")
    assert w.doi and w.doi.startswith("10.") and w.url == f"https://doi.org/{w.doi}"
    assert w.authors and w.authors[0].name
    assert w.abstract and w.abstract.startswith("This study examines")
    assert w.provenance.source == "openalex" and not w.provenance.is_sample and not w.provenance.cached
    # the key is sent but never recorded
    assert seen[0].url.params["api_key"] == "secret-key"
    assert seen[0].url.params["filter"] == "publication_year:>2014"
    assert "secret-key" not in (w.provenance.request_url or "")


@pytest.mark.anyio
async def test_crossref_parses_and_strips_jats_and_hides_mailto():
    seen: list[httpx.Request] = []
    c = CrossrefConnector(
        mailto="someone@example.org",
        user_agent=UA,
        transport=transport(200, fixture("crossref_search.json"), seen),
    )
    c.min_interval_seconds = 0
    page = await c.search(SearchQuery(text="remittances household consumption", limit=3))
    assert page.status == "ok" and page.total and page.total > 1000
    assert page.works, "expected parsed works"
    w = page.works[0]
    assert w.abstract and "<jats" not in w.abstract and w.abstract.startswith("This paper examines")
    assert w.doi and w.url == f"https://doi.org/{w.doi}"
    assert seen[0].url.params["mailto"] == "someone@example.org"
    assert "example.org" not in (w.provenance.request_url or "")


@pytest.mark.anyio
async def test_arxiv_parses_atom_and_builds_category_query():
    seen: list[httpx.Request] = []
    c = ArxivConnector(user_agent=UA, transport=transport(200, fixture("arxiv_search.xml"), seen))
    c.min_interval_seconds = 0
    page = await c.search(SearchQuery(text="inflation targeting", year_from=2015, limit=3))
    assert page.status == "ok" and page.total == 18 and len(page.works) == 3
    w = page.works[2]
    assert w.title.startswith("Justifying the Adoption")
    assert [a.name for a in w.authors][0] == "Nana Kwame Akosah"
    assert w.year == 2018 and w.type == "preprint"
    assert w.open_access_url == "https://arxiv.org/pdf/1805.11562v1"
    q = seen[0].url.params["search_query"]
    assert "all:inflation AND all:targeting" in q and "cat:econ.*" in q and "submittedDate:[201501010000" in q


@pytest.mark.anyio
async def test_arxiv_rejects_doctype():
    body = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><feed xmlns="http://www.w3.org/2005/Atom"/>'
    c = ArxivConnector(user_agent=UA, transport=transport(200, body))
    c.min_interval_seconds = 0
    page = await c.search(SearchQuery(text="inflation"))
    assert page.status == "error"


@pytest.mark.anyio
async def test_semantic_scholar_without_key_is_not_configured_and_sends_nothing():
    seen: list[httpx.Request] = []
    c = SemanticScholarConnector(user_agent=UA, transport=transport(200, b"{}", seen))
    page = await c.search(SearchQuery(text="inflation"))
    assert page.status == "not_configured" and not seen


@pytest.mark.anyio
async def test_semantic_scholar_rate_limit_maps_to_status():
    c = SemanticScholarConnector(
        api_key=SecretStr("k"), user_agent=UA, transport=transport(429, fixture("s2_rate_limited.json"))
    )
    c.min_interval_seconds = 0
    page = await c.search(SearchQuery(text="inflation"))
    assert page.status == "rate_limited" and "429" in (page.detail or "")


@pytest.mark.anyio
async def test_semantic_scholar_parser_documented_schema():
    # Payload written from the documented Graph API schema
    # (no recorded successful response exists: see fixtures README).
    body = json.dumps(
        {
            "total": 1,
            "data": [
                {
                    "paperId": "abc",
                    "title": "T",
                    "year": 2020,
                    "externalIds": {"DOI": "10.1/X"},
                    "authors": [{"authorId": "1", "name": "A B"}],
                    "venue": "",
                    "citationCount": 3,
                    "openAccessPdf": {"url": "", "status": None},
                }
            ],
        }
    ).encode()
    seen: list[httpx.Request] = []
    c = SemanticScholarConnector(api_key=SecretStr("k"), user_agent=UA, transport=transport(200, body, seen))
    c.min_interval_seconds = 0
    page = await c.search(SearchQuery(text="xx"))
    w = page.works[0]
    assert w.doi == "10.1/x" and w.venue is None and w.open_access_url is None and w.cited_by == 3
    assert seen[0].headers["x-api-key"] == "k"


@pytest.mark.anyio
async def test_scopus_without_key_never_calls_and_with_bad_key_is_unauthorized():
    seen: list[httpx.Request] = []
    c = ScopusConnector(user_agent=UA, transport=transport(401, fixture("scopus_no_key.json"), seen))
    assert await c.check() == ("not_configured", c.not_configured_reason())
    page = await c.search(SearchQuery(text="inflation"))
    assert page.status == "not_configured" and page.works == [] and not seen
    keyed = ScopusConnector(
        api_key=SecretStr("bad"), user_agent=UA, transport=transport(401, fixture("scopus_no_key.json"), seen)
    )
    status, detail = await keyed.check()
    assert status == "unauthorized" and "AUTHENTICATION_ERROR" in detail
    assert seen[0].headers["X-ELS-APIKey"] == "bad"


@pytest.mark.anyio
async def test_server_error_and_network_error_map_to_unavailable():
    c = OpenAlexConnector(user_agent=UA, transport=transport(503, b"down"))
    assert (await c.search(SearchQuery(text="xx"))).status == "unavailable"

    def boom(req):
        raise httpx.ConnectError("no route", request=req)

    c2 = OpenAlexConnector(user_agent=UA, transport=httpx.MockTransport(boom))
    assert (await c2.search(SearchQuery(text="xx"))).status == "unavailable"


@pytest.mark.anyio
async def test_merge_dedupes_by_doi_and_interleaves_sources():
    oa = await OpenAlexConnector(
        user_agent=UA, transport=transport(200, fixture("openalex_search.json"))
    ).search(SearchQuery(text="xx", limit=3))
    dup = oa.works[0].model_copy(deep=True)
    dup.provenance = dup.provenance.model_copy(update={"source": "crossref"})
    other = SearchPage(source="crossref", status="ok", works=[dup])
    merged = merge_pages([oa, other])
    assert len(merged) == 3
    assert merged[0].sources == ["openalex", "crossref"]
    assert merged[0].work.provenance.source == "openalex"


def test_registry_respects_settings(monkeypatch):
    from app.core.config import Settings

    off = {"search_extra_sources": "", "search_local_sources": "", "search_journals": False}
    s = Settings(search_sources="openalex, arxiv ,bogus", **off)
    assert enabled_sources(s) == ["openalex", "arxiv"]
    assert set(build_connectors(s)) == {"openalex", "arxiv"}


@pytest.mark.anyio
async def test_broken_cache_falls_back_to_live_and_broken_source_does_not_fail_others():
    from app.connectors.service import run_search

    def broken_factory():
        raise RuntimeError("database is down")

    oa = OpenAlexConnector(user_agent=UA, transport=transport(200, fixture("openalex_search.json")))

    class Exploding(CrossrefConnector):
        async def search(self, q):
            raise RuntimeError("bug in a parser")

    cr = Exploding(user_agent=UA, transport=transport(200, b"{}"))
    res = await run_search(
        SearchQuery(text="xx", limit=3),
        {"openalex": oa, "crossref": cr},
        session_factory=broken_factory,
        ttl_hours=1,
        overall_timeout=5,
    )
    status = {s.source: (s.status, s.cached) for s in res.sources}
    assert status == {"openalex": ("ok", False), "crossref": ("error", False)}
    assert len(res.works) == 3 and all(m.sources == ["openalex"] for m in res.works)
