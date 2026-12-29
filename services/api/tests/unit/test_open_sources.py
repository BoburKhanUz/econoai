"""Sources of ADR-032 (DOAJ, OpenAIRE, HAL, World Bank OKR, OpenAlex of Uzbekistan, ZiyoNET) on recorded
real responses."""

import json

import httpx
import pytest

from app.connectors.doaj import DoajConnector
from app.connectors.hal import HalConnector
from app.connectors.openaire import OpenAireConnector
from app.connectors.openalex import OpenAlexUzConnector
from app.connectors.registry import enabled_sources
from app.connectors.types import SearchQuery
from app.connectors.uzbek import has_root, roots, to_cyrillic, to_latin
from app.connectors.worldbank_okr import WorldBankOkrConnector
from app.connectors.ziyonet import TYPES, ZiyonetConnector
from app.core.config import Settings
from app.search.query_builder import Concept, ConceptSet, local_terms
from tests.unit.test_connectors import UA, fixture, transport


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def ask(cls, name, q):
    seen: list[httpx.Request] = []
    page = await cls(user_agent=UA, transport=transport(200, fixture(name), seen)).search(q)
    assert page.status == "ok" and page.works
    for w in page.works:
        assert w.title and w.url and w.url.startswith("https://")
        assert w.provenance.source == cls.source and not w.provenance.is_sample
    return page, seen


Q = SearchQuery(text="investment: growth (panel)", year_from=2020, limit=3)


@pytest.mark.anyio
async def test_doaj():
    page, seen = await ask(DoajConnector, "doaj_search.json", Q)
    assert page.total == 2170 and page.works[0].abstract and page.works[0].year == 2022
    assert page.works[0].doi == "10.1186/s43093-022-00177-x"
    assert httpx.URL(seen[0].url).path.endswith("(investment growth panel) AND bibjson.year:[2020 TO 2100]")


@pytest.mark.anyio
async def test_openaire_offers_only_open_copies():
    page, seen = await ask(OpenAireConnector, "openaire_search.json", Q)
    assert page.total == 146 and seen[0].url.params["fromPublicationDate"] == "2020-01-01"
    first, _, closed = page.works
    assert first.doi == "10.55439/eced/vol24_iss6/a4" and first.open_access_url
    assert closed.cited_by == 7 and closed.open_access_url is None and closed.pdf_url is None


@pytest.mark.anyio
async def test_worldbank_repository_names_the_licence():
    page, seen = await ask(WorldBankOkrConnector, "worldbank_okr_search.json", Q)
    assert (
        len(page.works) == 3 and page.total and seen[0].url.params["f.dateIssued"] == "[2020 TO 2100],equals"
    )
    assert all(w.license.startswith("CC BY") and w.abstract and w.year >= 2020 for w in page.works)


@pytest.mark.anyio
async def test_hal():
    page, seen = await ask(HalConnector, "hal_search.json", Q)
    assert seen[0].url.params["q"] == "investment growth panel"
    assert seen[0].url.params["fq"] == "producedDateY_i:[2020 TO *]"
    assert len(page.works) == 3 and all(w.abstract and w.authors and w.year >= 2020 for w in page.works)


@pytest.mark.anyio
async def test_openalex_of_uzbekistan():
    q = Q.model_copy(update={"terms_uz": ["investitsiya", "iqtisodiy oʻsish", "a", "b"]})
    _, seen = await ask(OpenAlexUzConnector, "openalex_uz_search.json", q)
    assert seen[0].url.params["search"] == "investitsiya iqtisodiy o'sish a"
    assert seen[0].url.params["filter"] == "language:uz,publication_year:>2019"
    _, seen = await ask(OpenAlexUzConnector, "openalex_uz_search.json", SearchQuery(text="investment"))
    assert seen[0].url.params["filter"] == "institutions.country_code:UZ"


@pytest.mark.anyio
async def test_ziyonet_keeps_citable_works_about_the_question():
    q = SearchQuery(text="investment", terms_uz=["investitsiya"], limit=10)
    page, seen = await ask(ZiyonetConnector, "ziyonet_search.json", q)
    assert {r.url.params["search"] for r in seen} == {"investitsiya", "инвестиция"}
    kinds = {b["type"] for b in json.loads(fixture("ziyonet_search.json"))["data"]["books"]}
    for w in page.works:
        assert w.type.lower() in TYPES and w.url.startswith("https://library.ziyonet.uz/uz/book/")
        assert "investi" in to_latin(f"{w.title} {w.abstract}")
    assert len(page.works) <= len(json.loads(fixture("ziyonet_search.json"))["data"]["books"]) and kinds


@pytest.mark.anyio
async def test_ziyonet_down_is_a_status():
    page = await ZiyonetConnector(user_agent=UA, transport=transport(503, b"")).search(
        SearchQuery(text="pul")
    )
    assert page.status == "unavailable" and page.works == []


def test_uzbek_scripts():
    assert to_cyrillic("iqtisodiy o‘sish") == "иқтисодий ўсиш" and to_cyrillic("eksport") == "экспорт"
    assert to_cyrillic("yo‘l") == "йўл" and to_cyrillic("yangi") == "янги"
    assert to_cyrillic("economic growth") == "эcономиc гроwтҳ", "English does not fail"
    assert to_latin("Иқтисодий ўсиш") == "iqtisodiy o'sish"
    assert roots("Investitsiyalarni jalb") == ["invest", "jalb"]
    assert has_root("xorijiy investitsiya", "invest") and not has_root("reinvestitsiya", "invest")


def test_e_words_are_one_word():
    """Real model, 2026-12-29: «Business Ready 2025» was third among the works on «e-business»."""
    assert roots("e-business") == ["e-busine"] and roots("e-commerce adoption") == ["e-commer", "adopti"]
    for same in ("moving to e-business", "ebusiness models", "electronic business", "e‑business"):
        assert has_root(same, "e-busine"), same
    for other in ("business ready 2025", "the business", "electronic health business"):
        assert not has_root(other, "e-busine"), other
    assert has_root(to_latin("Электрон тижорат"), roots("e-tijorat")[0])


def test_country_is_not_a_term_for_local_sources():
    names = ["O‘zbekiston iqtisodiyoti", "Investitsiya", "GDP"]
    cs = ConceptSet(concepts=[Concept(name=n, synonyms_en=["x"]) for n in names])
    assert local_terms(cs) == ["Investitsiya", "GDP"]


def test_added_sources_have_their_own_settings():
    on = enabled_sources(Settings(_env_file=None, search_sources="openalex"))
    assert on == [
        "openalex",
        "openalex_uz",
        "doaj",
        "openaire",
        "hal",
        "worldbank_okr",
        "ziyonet",
        "uz_journals",
    ]
    off = {"search_extra_sources": "", "search_local_sources": "", "search_journals": False}
    s = Settings(_env_file=None, search_sources="openalex", **off)
    assert enabled_sources(s) == ["openalex"]
