"""Reference library API on real PostgreSQL. Crossref answers from recorded fixtures (MockTransport)."""

import uuid
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.connectors.crossref import CrossrefConnector
from app.main import create_app
from app.references.deps import get_crossref

pytestmark = pytest.mark.integration
PW = "library-test-parol-1"
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "references"
FILES = {
    "10.1016/j.worlddev.2010.10.006": "crossref_10_1016_j_worlddev_2010_10_006.json",
    "10.4324/9780429423765": "crossref_10_4324_9780429423765.json",
}

SEARCH_WORK = {
    "source_id": "https://openalex.org/W1",
    "title": "Remittances and household consumption instability in developing countries",
    "authors": [{"name": "Jean-Louis Combes"}, {"name": "Christian Ebeke"}],
    "year": 2011,
    "venue": "World Development",
    "doi": "10.1016/j.worlddev.2010.10.006",
    "abstract": "We study remittances and consumption instability.",
    "type": "article",
    "provenance": {"source": "openalex", "retrieved_at": "2026-12-19T10:00:00Z", "request_url": "https://x"},
}


@pytest.fixture
def state():
    return {"calls": [], "fail": False}


@pytest.fixture
def client(session, migrated_db, state):
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE connector_cache"))
    create_user(session, "lib@uni.uz", PW)
    create_user(session, "other@uni.uz", PW)

    def handler(req: httpx.Request) -> httpx.Response:
        state["calls"].append(str(req.url))
        if state["fail"]:
            return httpx.Response(503, text="down")
        doi = req.url.path.removeprefix("/works/")
        name = FILES.get(httpx.URL("https://x/" + doi).path.lstrip("/"))
        if name is None:
            return httpx.Response(404, text="Resource not found.")
        return httpx.Response(200, content=(FIX / name).read_bytes())

    conn = CrossrefConnector(user_agent="t", transport=httpx.MockTransport(handler))
    conn.min_interval_seconds = 0
    app = create_app()
    app.dependency_overrides[get_crossref] = lambda: conn
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": "lib@uni.uz", "password": PW}).status_code == 200
    return c


def test_save_search_result_enriched_from_crossref(client, state):
    r = client.post("/api/library", json={"work": SEARCH_WORK})
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["created"] is True
    assert item["meta_provenance"]["source"] == "crossref"
    assert item["meta_provenance"]["basis"] == "crossref_doi"
    assert item["work_source"] == "openalex"
    assert item["has_abstract"] is True
    assert "World Development, 39(7), 1076–1089." in item["formatted"]["text"]
    assert len(state["calls"]) == 1

    again = client.post("/api/library", json={"work": SEARCH_WORK})
    assert again.status_code == 200 and again.json()["created"] is False
    assert again.json()["id"] == item["id"]

    gost = client.get("/api/library", params={"style": "gost"}).json()
    assert gost["style"] == "gost"
    assert [i["id"] for i in gost["items"]] == [item["id"]]
    assert (
        "// World Development. – 2011. – Vol. 39, No. 7. – P. 1076–1089."
        in gost["items"][0]["formatted"]["text"]
    )


def test_crossref_failure_falls_back_to_search_metadata(client, state):
    state["fail"] = True
    r = client.post("/api/library", json={"work": SEARCH_WORK})
    assert r.status_code == 201
    item = r.json()
    assert item["meta_provenance"]["basis"] == "search_result"
    assert item["meta_provenance"]["source"] == "openalex"
    assert item["meta_provenance"]["enrichment_error"] == "crossref: unavailable"
    assert item["formatted"]["text"].startswith("Combes, J.-L., & Ebeke, C. (2011).")


def test_save_by_doi_uses_cache_and_reports_errors(client, state):
    r = client.post("/api/library/doi", json={"doi": "https://doi.org/10.4324/9780429423765"})
    assert r.status_code == 201, r.text
    assert r.json()["title"].startswith("Panel Data Econometrics: Common Factor")
    item_id = r.json()["id"]
    assert client.delete(f"/api/library/{item_id}").status_code == 204
    again = client.post("/api/library/doi", json={"doi": "10.4324/9780429423765"})
    assert again.status_code == 201
    assert again.json()["meta_provenance"]["cached"] is True
    assert len(state["calls"]) == 1  # second lookup came from connector_cache

    assert client.post("/api/library/doi", json={"doi": "10.9999/unknown"}).status_code == 404
    bad = client.post("/api/library/doi", json={"doi": "not-a-doi"})
    assert bad.status_code == 422 and "DOI" in bad.json()["detail"]
    state["fail"] = True
    assert client.post("/api/library/doi", json={"doi": "10.1016/j.worlddev.2010.10.006"}).status_code == 503


def test_work_without_doi_and_ownership(client):
    w = {
        **SEARCH_WORK,
        "doi": None,
        "source_id": "2401.00001",
        "url": "https://arxiv.org/abs/2401.00001",
        "provenance": {**SEARCH_WORK["provenance"], "source": "arxiv"},
    }
    r = client.post("/api/library", json={"work": w})
    assert r.status_code == 201
    item_id = r.json()["id"]
    assert r.json()["meta_provenance"]["basis"] == "search_result"

    other = TestClient(client.app)
    assert other.post("/api/auth/login", json={"email": "other@uni.uz", "password": PW}).status_code == 200
    assert other.get("/api/library").json()["items"] == []
    assert other.delete(f"/api/library/{item_id}").status_code == 404
    assert client.delete(f"/api/library/{uuid.uuid4()}").status_code == 404
    assert client.get("/api/library", params={"style": "mla"}).status_code == 422


def test_requires_login(client):
    anon = TestClient(client.app)
    assert anon.get("/api/library").status_code == 401


def test_work_with_doi_url_is_one_item_with_save_by_doi(client, state):
    """A client-sent work whose DOI is a URL in upper case is stored under the normalized DOI, so saving the
    same DOI again (by DOI or as a search result) finds it instead of creating a duplicate."""
    w = {**SEARCH_WORK, "doi": "https://doi.org/10.1016/J.WORLDDEV.2010.10.006"}
    r = client.post("/api/library", json={"work": w})
    assert r.status_code == 201, r.text
    assert r.json()["doi"] == "10.1016/j.worlddev.2010.10.006"
    assert r.json()["meta_provenance"]["basis"] == "crossref_doi"
    again = client.post("/api/library/doi", json={"doi": "10.1016/j.worlddev.2010.10.006"})
    assert again.status_code == 200 and again.json()["id"] == r.json()["id"]
