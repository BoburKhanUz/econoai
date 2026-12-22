"""N-4: HTML entities/markup in scholarly metadata and broken author initials in formatted references.

Inputs are shaped like real API answers: Crossref and OpenAlex titles carry `<i>`, `<sub>`, `<scp>`,
JATS/MathML tags and (double-)escaped entities; the author name 'S. (Shoh-Jakhon) Khamdamov' is copied from
a real OpenAlex result (docs/audit/logs/2026-12-20-stage6-deep-rep3-0a9deec.json) that was formatted as
«Khamdamov, S. (.-J.» before the fix.
"""

from datetime import UTC, datetime

import pytest

from app.connectors.crossref import CrossrefConnector
from app.connectors.openalex import OpenAlexConnector
from app.connectors.semantic_scholar import SemanticScholarConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, Work
from app.references.model import Name, Reference, reference_from_crossref, reference_from_work, split_name
from app.references.styles import apa_in_text, format_apa, format_gost

UA = "EconoAI-test"


def prov(source="openalex") -> Provenance:
    return Provenance(source=source, retrieved_at=datetime(2026, 12, 21, tzinfo=UTC))


# ---------------------------------------------------------------- clean_text


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("Trade &amp; Development", "Trade & Development"),
        ("Trade &amp;amp; Development", "Trade & Development"),  # double-escaped (seen in OpenAlex)
        ("Growth &#x2013; evidence &#8212; Uzbekistan", "Growth – evidence — Uzbekistan"),
        ("<i>Homo economicus</i> revisited", "Homo economicus revisited"),
        ("&lt;i&gt;Homo economicus&lt;/i&gt; revisited", "Homo economicus revisited"),
        ("CO<sub>2</sub> emissions and GDP", "CO2 emissions and GDP"),
        ("The <scp>OECD</scp> Outlook", "The OECD Outlook"),
        ("<mml:math><mml:mi>β</mml:mi></mml:math>-convergence", "β-convergence"),
        ("<jats:title>Abstract</jats:title><jats:p>Remittances.</jats:p>", "Abstract Remittances."),
        ("Line<br/>break", "Line break"),
        ("  Spaced\u00a0\n out\u200b  ", "Spaced out"),
        ("Effect at p < 0.05 and x<1", "Effect at p < 0.05 and x<1"),  # not tags
        ("R&D and M&A: AT&T", "R&D and M&A: AT&T"),  # bare '&' kept
        ("R&D &notation &para", "R&D &notation &para"),  # legacy entities without ';' are not decoded
        ("G‘allaorol va Oʻzbekiston", "G‘allaorol va Oʻzbekiston"),
        ("<i></i>", None),
        ("", None),
    ],
)
def test_clean_text(raw, want):
    assert clean_text(raw) == want


@pytest.mark.parametrize(
    "raw",
    [
        "Trade &amp;amp; <i>Development</i>",
        "&lt;b&gt;Bold&lt;/b&gt; &amp;lt;tag&amp;gt;",
        "CO<sub>2</sub> &#x2013; GDP",
        "p < 0.05 &amp; x<1",
    ],
)
def test_clean_text_is_idempotent(raw):
    once = clean_text(raw)
    assert clean_text(once) == once


# ---------------------------------------------------------------- connectors


def test_openalex_cleans_title_venue_and_authors():
    body = {
        "meta": {"count": 1},
        "results": [
            {
                "id": "https://openalex.org/W1",
                "display_name": "Energy &amp;amp; growth in <i>Uzbekistan</i>",
                "publication_year": 2024,
                "authorships": [
                    {"author": {"display_name": "S. (Shoh-Jakhon) Khamdamov"}},
                    {"author": {"display_name": "Fran&ccedil;ois Bourguignon"}},
                    {"author": {"display_name": "<i></i>"}},
                ],
                "primary_location": {"source": {"display_name": "Journal of Trade &amp; Development"}},
            },
            {"id": "https://openalex.org/W2", "display_name": "<i> </i>"},  # nothing left -> skipped
        ],
    }
    _, works = OpenAlexConnector(user_agent=UA).parse(body, prov())
    assert len(works) == 1
    w = works[0]
    assert w.title == "Energy & growth in Uzbekistan"
    assert w.venue == "Journal of Trade & Development"
    assert [a.name for a in w.authors] == ["S. (Shoh-Jakhon) Khamdamov", "François Bourguignon"]


def test_crossref_search_cleans_entities_in_title_and_authors():
    body = {
        "message": {
            "total-results": 1,
            "items": [
                {
                    "DOI": "10.1/abc",
                    "title": ["Remittances &amp; <i>household</i> consumption"],
                    "author": [{"given": "Shoh-Jakhon", "family": "Khamdamov &amp; "}],
                    "container-title": ["Finance &amp;amp; Trade"],
                    "abstract": "<jats:p>Text &lt;5%.</jats:p>",
                }
            ],
        }
    }
    _, works = CrossrefConnector(user_agent=UA).parse(body, prov("crossref"))
    w = works[0]
    assert w.title == "Remittances & household consumption"
    assert (w.venue, w.abstract) == ("Finance & Trade", "Text <5%.")
    assert w.authors[0].name == "Shoh-Jakhon Khamdamov &"


def test_semantic_scholar_cleans_title_and_abstract():
    body = {
        "data": [
            {
                "paperId": "p1",
                "title": "FDI &amp; growth",
                "abstract": "First&#160;sentence.\n\nSecond.",
                "venue": "World Dev &amp; Policy",
                "authors": [{"name": "Oʻktam Ali&shy;yev"}],
            }
        ]
    }
    _, works = SemanticScholarConnector(user_agent=UA).parse(body, prov("semantic_scholar"))
    w = works[0]
    assert (w.title, w.venue, w.abstract) == ("FDI & growth", "World Dev & Policy", "First sentence. Second.")
    assert w.authors[0].name == "Oʻktam Aliyev"


def test_work_model_cleans_client_supplied_and_stored_works():
    """POST /api/library and cached search pages are re-validated into Work: they are cleaned too."""
    w = Work.model_validate(
        {
            "source_id": "x",
            "title": "Trade &amp; <i>Growth</i>",
            "venue": "J. &amp; K.",
            "abstract": "<p>One</p><p>Two</p>",
            "authors": [{"name": "Ann &amp; Lee"}],
            "provenance": prov().model_dump(),
        }
    )
    assert (w.title, w.venue, w.abstract) == ("Trade & Growth", "J. & K.", "One Two")
    assert w.authors[0].name == "Ann & Lee"


# ---------------------------------------------------------------- names and initials


@pytest.mark.parametrize(
    ("given", "initials"),
    [
        ("Shoh-Jakhon", "S.-J."),
        ("S.-J.", "S.-J."),
        ("S. -J.", "S.-J."),
        ("Jean–Louis", "J.-L."),  # en dash from PDF metadata
        ("SHOH-JAKHON", "S.-J."),
        ("S. (Shoh-Jakhon)", "S."),
        ("(Sherzod)", "S."),
        ("Sherzod [Sh.]", "S."),
        ("John Jr.", "J."),
        ("Martin Luther III", "M. L."),
        ("IV", "I."),
        ("J.L.", "J. L."),
        ("M.Hashem", "M. H."),
        ("A. 3rd", "A."),
        ("Mary-", "M."),
        ("-Anne", "A."),
        ("Oʻktam", "Oʻ."),
        ("O‘tkir", "O‘."),
        ("G‘ayrat", "G‘."),
        ("Шох-Жахон", "Ш.-Ж."),
        ("Ўктам", "Ў."),
        ("( )", ""),
        ("—", ""),
        (".-", ""),
        ("", ""),
    ],
)
def test_initials_never_emit_punctuation_or_empty_parts(given, initials):
    out = Name(family="X", given=given).initials()
    assert out == initials
    assert "(" not in out and ")" not in out and ".." not in out and not out.startswith((".", "-"))


@pytest.mark.parametrize(
    ("raw", "family", "given", "initials"),
    [
        ("S. (Shoh-Jakhon) Khamdamov", "Khamdamov", "S.", "S."),
        ("Khamdamov, S. (Shoh-Jakhon)", "Khamdamov", "S.", "S."),
        ("Shoh-Jakhon Khamdamov", "Khamdamov", "Shoh-Jakhon", "S.-J."),
        ("Fran&ccedil;ois <b>Bourguignon</b>", "Bourguignon", "François", "F."),
        ("John Smith Jr.", "Smith", "John", "J."),
        ("Smith, John, Jr.", "Smith", "John, Jr.", "J."),
        ("Gʻayrat Oʻralov", "Oʻralov", "Gʻayrat", "Gʻ."),
        ("Khamdamov", "Khamdamov", "", ""),
        ("(Sherzod)", "Sherzod", "", ""),
    ],
)
def test_split_name_handles_brackets_entities_and_suffixes(raw, family, given, initials):
    n = split_name(raw)
    assert (n.family, n.given, n.initials()) == (family, given, initials)


def test_real_openalex_author_formats_cleanly_in_apa_and_gost():
    """The exact path that produced «Khamdamov, S. (.-J.»: OpenAlex display_name -> Work -> Reference."""
    w = Work(
        source_id="https://openalex.org/W7161671779",
        title="Energy Sector Development AND Its Contribution to Uzbekistan&amp;#39;s Economic Expansion",
        authors=[Author(name="S. (Shoh-Jakhon) Khamdamov")],
        year=2024,
        venue="American Journal of Corporate Management",
        type="article",
        url="https://semantjournals.org/index.php/AJCM/article/view/141",
        provenance=prov(),
    )
    ref = reference_from_work(w)
    apa = format_apa(ref).text
    gost = format_gost(ref).text
    assert apa.startswith(
        "Khamdamov, S. (2024). Energy Sector Development AND Its Contribution to Uzbekistan's E"
    )
    assert gost.startswith("Khamdamov, S. Energy Sector")
    assert "/ S. Khamdamov" in gost
    for text in (apa, gost):
        assert "(." not in text and "&" not in text
    assert apa_in_text(ref) == "Khamdamov, 2024"


def test_saved_reference_with_dirty_metadata_renders_clean():
    """Library rows stored before N-4 (raw JSON in saved_works.reference) are cleaned when loaded."""
    stored = {
        "type": "article",
        "title": "Trade &amp;amp; <i>growth</i>",
        "authors": [
            {"family": "Khamdamov", "given": "S. (Shoh-Jakhon)"},
            {"family": "Lee &amp; Co", "given": ""},
        ],
        "container": "Finance &amp; Development",
        "publisher": "Wiley &amp; Sons",
        "year": 2020,
    }
    ref = Reference.model_validate(stored)
    assert ref.title == "Trade & growth"
    assert ref.container == "Finance & Development" and ref.publisher == "Wiley & Sons"
    assert format_apa(ref).text.startswith("Khamdamov, S., & Lee & Co. (2020). Trade & growth.")
    assert Reference.model_validate(ref.model_dump()) == ref  # idempotent on re-save


def test_crossref_lookup_record_is_unescaped():
    """`/works/{doi}` messages previously had tags stripped but entities kept ('&amp;' in the report)."""
    msg = {
        "DOI": "10.1/XYZ",
        "type": "journal-article",
        "title": ["Institutions &amp; growth: CO<sub>2</sub> and <i>beyond</i>"],
        "subtitle": ["A &#x201C;new&#x201D; view"],
        "author": [{"given": "S.-J.", "family": "Khamdamov"}, {"given": "(Sherzod)", "family": "Ali&shy;ev"}],
        "container-title": ["Trade &amp; Development"],
        "publisher": "Taylor &amp;amp; Francis",
        "issued": {"date-parts": [[2021]]},
    }
    ref = reference_from_crossref(msg)
    assert ref.title == "Institutions & growth: CO2 and beyond"
    assert ref.subtitle == "A “new” view"
    assert ref.container == "Trade & Development" and ref.publisher == "Taylor & Francis"
    assert [(a.family, a.initials()) for a in ref.authors] == [("Khamdamov", "S.-J."), ("Aliev", "S.")]
    assert format_apa(ref).text.startswith("Khamdamov, S.-J., & Aliev, S. (2021). Institutions & growth")
