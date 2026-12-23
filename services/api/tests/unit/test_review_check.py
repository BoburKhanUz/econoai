"""Literature-review checks (citation markers, uncited paragraphs, numbers) and citation conversion."""

from app.references.model import Name, Reference
from app.references.review import (
    PreparedReview,
    Source,
    author_year_citations,
    check_review,
    citation_only_lines,
    citation_units,
    context_texts,
    expand_marker,
    is_citation_only,
)
from app.references.styles import apa_in_text
from app.reports.service import _ref_key, convert_markers

A = Reference(
    type="article",
    title="Remittances and consumption",
    year=2011,
    authors=[Name(family="Combes", given="J."), Name(family="Ebeke", given="C.")],
    doi="10.1/a",
)
B = Reference(
    type="book", title="Panel Data Econometrics", year=2019, authors=[Name(family="Sul", given="D.")]
)
C = Reference(
    type="chapter",
    title="Spatial panels",
    year=2015,
    authors=[Name(family="Pesaran", given="M."), Name(family="X", given="Y"), Name(family="Z", given="W")],
)


def sources():
    return [
        Source(1, "a", A, "Remittances reduce consumption instability by 25 percent in 60 countries."),
        Source(2, "b", B, "A textbook on common factor models."),
        Source(3, "c", C, None),
    ]


def test_expand_marker():
    assert expand_marker("1") == [1]
    assert expand_marker("1, 3") == [1, 3]
    assert expand_marker("2–4") == [2, 3, 4]
    assert expand_marker("1; 5-6") == [1, 5, 6]


def test_apa_in_text():
    assert [apa_in_text(r) for r in (A, B, C)] == [
        "Combes & Ebeke, 2011",
        "Sul, 2019",
        "Pesaran et al., 2015",
    ]


def test_check_review_flags_invalid_uncited_and_numbers():
    p = PreparedReview(topic="pul o‘tkazmalari", sources=sources(), sensitive=False)
    long_uncited = "Bu xatboshida manba yo‘q, lekin juda uzun da’vo bor: " + "iqtisodiy o‘sish barqaror. " * 5
    text = (
        "Pul o‘tkazmalari iste’mol beqarorligini 25 foizga kamaytiradi [1]. "
        "60 mamlakat o‘rganilgan [1, 2].\n\n"
        f"{long_uncited}\n\n"
        "Panel modellari keng qo‘llaniladi [2–3]. Yana bir manba [7]. Ta’sir 42 foiz [2]."
    )
    c = check_review(text, 3, context_texts(p))
    assert c["cited"] == [1, 2, 3]
    assert c["uncited_sources"] == []
    assert c["invalid_markers"] == ["[7]"]
    assert len(c["paragraphs_without_citation"]) == 1
    assert c["numbers"]["unverified"] == ["42"]
    assert "25" in c["numbers"]["verified"] and "60" in c["numbers"]["verified"]
    assert c["ok"] is False


def test_clean_review_passes():
    p = PreparedReview(topic="", sources=sources()[:2], sensitive=False)
    c = check_review("Beqarorlik 25 foizga kamayadi [1]. Omil modellari [2].", 2, context_texts(p))
    assert c["ok"] is True and c["uncited_sources"] == []
    assert c["no_citations"] is False


def test_review_without_any_citation_is_not_ok():
    p = PreparedReview(topic="", sources=sources()[:2], sensitive=False)
    c = check_review("1. Qisqa matn.\n\n2. Manba ko‘rsatilmagan.", 2, context_texts(p))
    assert c["paragraphs_without_citation"] == []  # short paragraphs alone would pass
    assert c["no_citations"] is True
    assert c["ok"] is False


def test_convert_markers_apa_and_gost():
    local = {1: A, 2: B, 3: C}
    ordered = sorted(
        [A, B, C, Reference(type="dataset", title="WDI", organization="World Bank", year=2026)],
        key=lambda r: r.authors[0].family if r.authors else r.organization,
    )
    number_of = {_ref_key(r): i for i, r in enumerate(ordered, start=1)}  # Combes 1, Pesaran 2, Sul 3, WB 4
    text = "Da’vo [1]. Ikki manba [3, 2]. Oraliq [1–3]. Noto‘g‘ri [9]."
    assert (
        convert_markers(text, local, number_of, "gost")
        == "Da’vo [1]. Ikki manba [2, 3]. Oraliq [1, 2, 3]. Noto‘g‘ri [9]."
    )
    assert convert_markers(text, local, number_of, "apa") == (
        "Da’vo (Combes & Ebeke, 2011). Ikki manba (Pesaran et al., 2015; Sul, 2019). "
        "Oraliq (Combes & Ebeke, 2011; Sul, 2019; Pesaran et al., 2015). Noto‘g‘ri [9]."
    )


LONG = "pul o‘tkazmalari uy xo‘jaliklarining iste’mol tuzilmasini uzoq muddatda sezilarli o‘zgartiradi va "


def test_paragraph_right_under_a_heading_is_still_checked():
    """The topic prompt asks for «## 1. Mavzu» followed by its paragraph without a blank line; such a
    paragraph used to be skipped together with the heading, so an uncited topic passed the check."""
    p = PreparedReview(topic="", sources=sources()[:2], sensitive=False)
    text = f"## 1. Pul o‘tkazmalari va iste’mol\n{LONG * 2}\n\nDolzarb muammo [1]."
    c = check_review(text, 2, context_texts(p))
    assert len(c["paragraphs_without_citation"]) == 1
    assert c["ok"] is False
    cited = f"## 1. Pul o‘tkazmalari va iste’mol\n{LONG * 2} [1]\n\nDolzarb muammo [2]."
    assert check_review(cited, 2, context_texts(p))["ok"] is True


def test_long_uncited_list_item_is_not_hidden_by_a_cited_neighbour():
    p = PreparedReview(topic="", sources=sources()[:2], sensitive=False)
    text = f"Asosiy yo‘nalishlar [1]:\n- {LONG * 2}\n- Ikkinchi yo‘nalish [2]."
    c = check_review(text, 2, context_texts(p))
    assert len(c["paragraphs_without_citation"]) == 1
    assert c["ok"] is False


def test_citation_units():
    text = "## Sarlavha\nMatn [1].\nDavomi.\n\n- band [1]\n- band 2\n\n### Faqat sarlavha"
    assert citation_units(text) == ["Matn [1]. Davomi.", "- band [1]", "- band 2"]


def test_author_year_citations_outside_the_sources_are_flagged():
    src = sources()
    assert author_year_citations("Combes va Ebeke (2011) ko‘rsatadi [1]. Sul (2019) [2].", src) == []
    assert author_year_citations("(Combes & Ebeke, 2011; Pesaran et al., 2015)", src) == []
    found = author_year_citations(
        "Smith (2018) ta’kidlaydi [1]. Boshqa tadqiqot (Acemoglu et al., 2001). Sul (2005) ham [2].", src
    )
    assert found == ["(Acemoglu et al., 2001)", "Smith (2018)", "Sul (2005)"]
    # Not citations: years alone, ranges, lowercase words, numbers with digits in the name.
    plain = "O‘zbekistonda (2017–2022) [1], masalan (2019), (1-jadval, 2020), Covid-19 (2020), (p < 0,05)."
    assert author_year_citations(plain, src) == []


def test_check_review_reports_invented_author_year_citation_as_invalid():
    p = PreparedReview(topic="", sources=sources()[:2], sensitive=False)
    text = "Beqarorlik kamayadi [1] (Smith, 2011). Omil modellari [2]."
    c = check_review(text, 2, context_texts(p), p.sources)
    assert c["invalid_markers"] == ["(Smith, 2011)"]
    assert c["ok"] is False
    # Without the sources (old callers) the author-year check is skipped.
    assert check_review(text, 2, context_texts(p))["invalid_markers"] == []


LONG = "Pul o‘tkazmalari iste’mol barqarorligini oshiradi va bu ta’sir ko‘plab mamlakatlarda kuzatilgan"


def test_citation_only_lines_cite_nothing():
    # Real-model output (deep research, 2026-12-22): a part ended with "[1]\n[2]\n…" as a makeshift reference
    # list, which made a source the prose never used look cited.
    text = f"{LONG} [1].\n\n[1]\n[2]\n[3]"
    c = check_review(text, 3, [LONG])
    assert c["cited"] == [1]
    assert c["uncited_sources"] == [2, 3]
    assert c["citation_only_lines"] == ["[1]", "[2]", "[3]"]
    assert c["ok"]  # the prose itself is cited; the bare lines are reported, not a failure


def test_markers_on_bare_lines_still_must_be_valid():
    c = check_review(f"{LONG} [1].\n[7]", 3, [LONG])
    assert c["invalid_markers"] == ["[7]"]
    assert not c["ok"]


def test_only_bare_marker_lines_is_no_citation():
    c = check_review("[1]\n[2, 3].", 3, [])
    assert c["cited"] == [] and c["no_citations"] and not c["ok"]


def test_is_citation_only():
    for line in ["[1]", "  [2, 3].", "- [4]", "1. [5]", "[1][2]", "[3–5];"]:
        assert is_citation_only(line), line
    for line in ["", "2019", "Matn [1].", "[1] Smith", "Manbalar:", "---"]:
        assert not is_citation_only(line), line
    assert citation_only_lines("Matn [1].\n[2]") == ["[2]"]
