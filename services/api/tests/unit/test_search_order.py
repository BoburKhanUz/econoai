"""Order of the works in the chat answer (measured on eight topics with real databases, 2026-12-29)."""

from datetime import UTC, datetime

from app.chat.tool_turn import (
    LOCAL_FIRST,
    LOCAL_WORKS,
    MAX_WORKS,
    SUMMARY_WORKS,
    about_uzbekistan,
    best_local,
    number_works,
    plain_markers,
    rank_works,
    relevant_works,
    shown_works,
)
from app.connectors.service import MergedWork, merge_pages
from app.connectors.types import Provenance, SearchPage, Work
from app.search.query_builder import is_place

TRADE = ["Elektron tijorat", "e-commerce", "electronic commerce"]
COUNTRY = ["O‘zbekiston", "Uzbekistan"]


def work(title: str, cited: int | None = None, year: int = 2020, source: str = "openalex", **kw) -> Work:
    prov = Provenance(source=source, retrieved_at=datetime.now(UTC))
    return Work(source_id=f"{source}:{title}", title=title, year=year, cited_by=cited, provenance=prov, **kw)


def merged(*works: Work) -> list[MergedWork]:
    return [MergedWork(work=w, sources=[w.provenance.source], most_cited_by=w.cited_by) for w in works]


def titles(works: list[MergedWork]) -> list[str]:
    return [m.work.title for m in works]


def test_works_that_share_only_the_country_are_left_out():
    walnut = work("Genetic Structure of Common Walnut Populations", abstract="Samples from Uzbekistan.")
    ours = work("Elektron tijoratni rivojlantirish", source="ziyonet")
    works = merged(walnut, work("E-commerce in Uzbekistan"), ours, work("Business Ready 2025"))
    assert titles(relevant_works(works, [TRADE, COUNTRY])) == ["E-commerce in Uzbekistan", ours.title]
    assert relevant_works(works, [["Yapon tili", "Japanese language"]]) == works, "never an empty list"
    assert relevant_works(works, [COUNTRY]) == [works[0], works[1]], "a question about the country itself"


def test_cited_works_come_first_among_equals():
    famous = work("Value creation in e-commerce", 7900, 2001)
    recent = work("E-commerce and trust", 200, 2024)
    unknown = work("E-commerce projects", None, source="worldbank_okr")
    nobody = work("E-commerce today", 0)
    other = work("Theory of the firm", 90000, 1990)
    works = merged(nobody, other, unknown, recent, famous)
    order = titles(rank_works(works, [TRADE], year=2026))
    assert order == [famous.title, recent.title, unknown.title, nobody.title, other.title]


def test_the_highest_count_of_the_sources_is_used():
    pages = [
        SearchPage(source="hal", status="ok", works=[work("A", None, source="hal", doi="10.1/a")]),
        SearchPage(source="openalex", status="ok", works=[work("A", 50, doi="10.1/a")]),
        SearchPage(source="crossref", status="ok", works=[work("A", 40, source="crossref", doi="10.1/a")]),
    ]
    [m] = merge_pages(pages)
    assert m.most_cited_by == 50 and m.work.cited_by is None, "the shown work keeps one provenance"


def test_local_works_keep_their_places():
    foreign = merged(*(work(f"Foreign {i}", 100) for i in range(30)))
    local = merged(*(work(f"Mahalliy {i}", source="ziyonet") for i in range(6)))
    shown = titles(shown_works(foreign + local))
    assert len(shown) == MAX_WORKS and shown[-LOCAL_WORKS:] == [f"Mahalliy {i}" for i in range(LOCAL_WORKS)]
    assert shown[: MAX_WORKS - LOCAL_WORKS] == [f"Foreign {i}" for i in range(MAX_WORKS - LOCAL_WORKS)]
    assert shown_works(local) == local and shown_works([]) == []


def test_works_of_the_country_come_first_when_it_is_asked_about():
    about = "Elektron tijorat bozori tahlil qilingan. " * 6
    foreign = merged(*(work(f"E-commerce in country {i}", 100, abstract=about) for i in range(9)))
    ours = merged(*(work(f"Elektron tijorat {i}", source="uz_journals", abstract=about) for i in range(6)))
    card = merged(work("Elektron tijorat", source="ziyonet", abstract="Elektron tijorat."))
    other = merged(work("Elektron hukumat", source="uz_journals", abstract="Elektron xizmatlar haqida. " * 9))
    first = best_local(foreign + card + other + ours, [TRADE, COUNTRY])
    assert titles(first) == titles(ours)[:LOCAL_FIRST]
    assert best_local(foreign, [TRADE]) == []

    read = {m.work.source_id: {"passages": []} for m in foreign[5:8]}  # read before, or read faster
    keep = {m.work.source_id for m in first}
    rows = number_works(first + foreign, read, keep)
    given = [r["work"]["title"] for r in rows[:SUMMARY_WORKS]]
    assert given == titles(first) + titles(foreign)[5:7], "our works keep their places"
    assert len(rows) == len(first + foreign)


def test_questions_about_uzbekistan():
    for q in (
        "O'zbekistonda inflyatsiya",
        "Ўзбекистон банклари",
        "Mamlakatimizda eksport",
        "Jizzax viloyati",
    ):
        assert about_uzbekistan(q), q
    for q in ("Inflyatsiya nima?", "Qozog‘istonda eksport", "Alisher Navoiy haqida"):
        assert not about_uzbekistan(q), q


def test_a_marker_with_a_page_becomes_a_plain_one():
    assert plain_markers("Tizim zarur [3, 54-bet]. Yana [12, 5–7-bet].") == "Tizim zarur [3]. Yana [12]."
    assert plain_markers("Ikki manba [3, 5], bet [54-bet].") == "Ikki manba [3, 5], bet [54-bet]."


def test_places():
    for place in (
        COUNTRY,
        ["Qozog‘iston", "Kazakhstan"],
        ["Markaziy Osiyo", "Central Asia"],
        ["Developing countries"],
    ):
        assert is_place(place), place
    for subject in (TRADE, ["Turizm", "Tourism"], ["Individual tadbirkorlik", "Individual entrepreneurship"]):
        assert not is_place(subject), subject
