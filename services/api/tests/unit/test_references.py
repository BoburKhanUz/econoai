"""Citation records and styles (APA 7, GOST R 7.0.100-2018) on recorded Crossref responses."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.connectors.types import Author, Provenance, Work
from app.references.model import Name, Reference, reference_from_crossref, reference_from_work, split_name
from app.references.styles import format_apa, format_gost, sort_key

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "references"


def crossref(name: str) -> Reference:
    return reference_from_crossref(json.loads((FIX / name).read_text())["message"])


ARTICLE = "crossref_10_1016_j_worlddev_2010_10_006.json"
CHAPTER = "crossref_10_1093_acprof_oso_9780198736912_003_0030.json"
BOOK = "crossref_10_4324_9780429423765.json"


def test_crossref_article_fields():
    r = crossref(ARTICLE)
    assert r.type == "article"
    assert [(a.family, a.given) for a in r.authors] == [("Combes", "Jean-Louis"), ("Ebeke", "Christian")]
    assert (r.year, r.container, r.volume, r.issue, r.pages) == (
        2011,
        "World Development",
        "39",
        "7",
        "1076–1089",
    )
    assert r.doi == "10.1016/j.worlddev.2010.10.006"


def test_crossref_book_place_from_edition_statement_and_subtitle():
    r = crossref(BOOK)
    assert r.type == "book"
    assert r.place == "New York"  # parsed from "1 Edition. | New York : Routledge, 2019."
    assert r.subtitle == "Common Factor Analysis for Empirical Researchers"
    assert r.container is None


def test_apa_article():
    f = format_apa(crossref(ARTICLE))
    assert f.text == (
        "Combes, J.-L., & Ebeke, C. (2011). Remittances and Household Consumption Instability in "
        "Developing Countries. World Development, 39(7), 1076–1089. "
        "https://doi.org/10.1016/j.worlddev.2010.10.006"
    )
    italic = [t for t, i in f.segments if i]
    assert italic == ["World Development", "39"]


def test_apa_book_and_chapter():
    assert format_apa(crossref(BOOK)).text == (
        "Sul, D. (2019). Panel Data Econometrics: Common Factor Analysis for Empirical Researchers. "
        "Routledge. https://doi.org/10.4324/9780429423765"
    )
    ch = format_apa(crossref(CHAPTER))
    assert ch.text == (
        "Pesaran, M. H. (2015). Spatial Panel Econometrics. In Time Series and Panel Data Econometrics "
        "(pp. 797–816). Oxford University Press. https://doi.org/10.1093/acprof:oso/9780198736912.003.0030"
    )
    assert [t for t, i in ch.segments if i] == ["Time Series and Panel Data Econometrics"]


def test_gost_article_book_chapter():
    assert format_gost(crossref(ARTICLE)).text == (
        "Combes, J.-L. Remittances and Household Consumption Instability in Developing Countries / "
        "J.-L. Combes, C. Ebeke // World Development. – 2011. – Vol. 39, No. 7. – P. 1076–1089. – "
        "DOI 10.1016/j.worlddev.2010.10.006."
    )
    assert format_gost(crossref(BOOK)).text == (
        "Sul, D. Panel Data Econometrics : Common Factor Analysis for Empirical Researchers / D. Sul. – "
        "New York : Routledge, 2019. – DOI 10.4324/9780429423765."
    )
    assert format_gost(crossref(CHAPTER)).text == (
        "Pesaran, M. H. Spatial Panel Econometrics / M. H. Pesaran // Time Series and Panel Data "
        "Econometrics. – [S. l.] : Oxford University Press, 2015. – P. 797–816. – "
        "DOI 10.1093/acprof:oso/9780198736912.003.0030."
    )


def test_gost_cyrillic_labels_and_author_rules():
    names = [
        Name(family=f, given=g)
        for f, g in [
            ("Иванов", "Иван Иванович"),
            ("Петров", "Пётр"),
            ("Сидоров", "С."),
            ("Каримов", "Алишер"),
        ]
    ]
    ref = Reference(
        type="article",
        title="Инфляция и денежная масса",
        authors=names[:1],
        year=2020,
        container="Вопросы экономики",
        volume="5",
        issue="2",
        pages="10-20",
    )
    assert format_gost(ref).text == (
        "Иванов, И. И. Инфляция и денежная масса / И. И. Иванов // Вопросы экономики. – 2020. – "
        "Т. 5, № 2. – С. 10–20."
    )
    four = format_gost(ref.model_copy(update={"authors": names})).text
    assert four.startswith("Инфляция и денежная масса / И. И. Иванов, П. Петров, С. Сидоров, А. Каримов //")
    five = format_gost(ref.model_copy(update={"authors": [*names, Name(family="Х", given="Y")]})).text
    assert "/ И. И. Иванов, П. Петров, С. Сидоров [и др.] //" in five


def test_dataset_citation_with_access_date():
    wb = Reference(
        type="dataset",
        title="World Development Indicators",
        organization="World Bank",
        year=2026,
        publisher="World Bank",
        place="Washington, DC",
        medium="Data set",
        url="https://databank.worldbank.org/source/world-development-indicators",
        accessed="2026-12-19",
    )
    assert format_apa(wb).text == (
        "World Bank. (2026). World Development Indicators [Data set]. Retrieved December 19, 2026, from "
        "https://databank.worldbank.org/source/world-development-indicators"
    )
    assert format_gost(wb).text == (
        "World Development Indicators : [Data set] / World Bank. – Washington, DC : World Bank, 2026. – "
        "URL: https://databank.worldbank.org/source/world-development-indicators "
        "(murojaat sanasi: 19.12.2026)."
    )


def test_apa_author_list_rules_and_no_date():
    many = [Name(family=f"A{i}", given="B") for i in range(22)]
    text = format_apa(Reference(type="other", title="T", authors=many)).text
    assert text.startswith("A0, B., A1, B.,")
    assert ", . . . A21, B. (n.d.). T." in text
    assert "A19," not in text and "A20," not in text
    assert format_apa(Reference(type="other", title="Untitled report", year=2020)).text == (
        "Untitled report. (2020)."
    )


@pytest.mark.parametrize(
    ("raw", "family", "given", "initials"),
    [
        ("Jean-Louis Combes", "Combes", "Jean-Louis", "J.-L."),
        ("Combes, Jean-Louis", "Combes", "Jean-Louis", "J.-L."),
        ("Ludwig van der Berg", "van der Berg", "Ludwig", "L."),
        ("M. Hashem Pesaran", "Pesaran", "M. Hashem", "M. H."),
        ("UNESCO", "UNESCO", "", ""),
        ("World Bank", "World Bank", "", ""),
        ("Asian Development Bank", "Asian Development Bank", "", ""),
        ("International Monetary Fund", "International Monetary Fund", "", ""),
        ("Central Bank of Uzbekistan", "Central Bank of Uzbekistan", "", ""),
        ("Tashkent State University of Economics", "Tashkent State University of Economics", "", ""),
        ("John Bank", "Bank", "John", "J."),  # a person
    ],
)
def test_split_name(raw, family, given, initials):
    n = split_name(raw)
    assert (n.family, n.given, n.initials()) == (family, given, initials)


def test_reference_from_search_result_without_doi():
    prov = Provenance(source="arxiv", retrieved_at=datetime(2026, 12, 19, tzinfo=UTC))
    w = Work(
        source_id="2401.00001",
        title="Inflation targeting",
        authors=[Author(name="Ann Lee")],
        year=2024,
        url="https://arxiv.org/abs/2401.00001",
        provenance=prov,
    )
    r = reference_from_work(w)
    assert (r.type, r.container, r.url, r.authors[0].family) == ("paper", "arXiv", w.url, "Lee")
    assert (
        format_apa(r).text == "Lee, A. (2024). Inflation targeting. arXiv. https://arxiv.org/abs/2401.00001"
    )


def test_sort_key_alphabetical_by_first_author():
    refs = [crossref(ARTICLE), crossref(BOOK), crossref(CHAPTER)]
    assert [r.authors[0].family for r in sorted(refs, key=sort_key)] == ["Combes", "Pesaran", "Sul"]
