"""Topic assistant helpers: OpenAlex filter text, trend parsing and growth (deterministic, rule 10)."""

from datetime import UTC, datetime

from app.connectors.types import Provenance, Work
from app.research.topics import Trend, filter_text, growth, merge_works, parse_trend

PROV = Provenance(source="openalex", retrieved_at=datetime(2026, 12, 19, tzinfo=UTC))


def test_filter_text_strips_openalex_filter_syntax():
    assert (
        filter_text("remittances, households|poverty: !Uzbekistan")
        == "remittances households poverty Uzbekistan"
    )
    assert filter_text('"(a)" b') == "a b"


def test_parse_trend_fills_missing_years_and_marks_current_year_partial():
    body = {
        "group_by": [
            {"key": "2020", "count": 10},
            {"key": "2022", "count": 15},
            {"key": "2023", "count": 20},
            {"key": "2019", "count": 99},  # outside the requested span
            {"key": "bad", "count": 1},
        ]
    }
    t = parse_trend(body, 2020, 2023, PROV)
    assert t.years == [
        {"year": 2020, "count": 10, "partial": False},
        {"year": 2021, "count": 0, "partial": False},
        {"year": 2022, "count": 15, "partial": False},
        {"year": 2023, "count": 20, "partial": True},
    ]
    assert t.total == 45
    # growth ignores the partial current year
    assert t.growth == {
        "from_year": 2020,
        "to_year": 2022,
        "from_count": 10,
        "to_count": 15,
        "change_pct": 50.0,
    }


def test_growth_uses_last_complete_year_and_five_year_window():
    years = [
        {"year": y, "count": c, "partial": False}
        for y, c in zip(range(2014, 2025), range(10, 21), strict=True)
    ]
    years.append({"year": 2025, "count": 3, "partial": True})
    g = growth(years)
    assert (g["from_year"], g["to_year"], g["from_count"], g["to_count"]) == (2019, 2024, 15, 20)
    assert g["change_pct"] == 33.3


def test_growth_skips_zero_years_at_the_start_of_the_window():
    years = [
        {"year": y, "count": c, "partial": False} for y, c in [(2019, 0), (2020, 0), (2021, 4), (2024, 6)]
    ]
    assert growth(years)["from_year"] == 2021


def test_growth_is_none_without_a_usable_base():
    assert growth([{"year": 2025, "count": 4, "partial": True}]) is None
    assert (
        growth([{"year": 2023, "count": 0, "partial": False}, {"year": 2024, "count": 5, "partial": False}])
        is None
    )


def test_trend_prompt_and_numbers_carry_only_computed_values():
    t = parse_trend(
        {"group_by": [{"key": "2024", "count": 8}, {"key": "2025", "count": 12}]}, 2024, 2026, PROV
    )
    assert isinstance(t, Trend)
    line = t.prompt_lines()
    assert "2026: 0 (yil tugamagan)" in line and "+50.0%" in line and "Jami: 20" in line
    assert {"20", "2024", "8", "12", "50.0"} <= set(t.numbers())


def test_merge_works_dedupes_by_doi_then_id():
    a = Work(source_id="W1", title="A", doi="10.1/x", provenance=PROV)
    b = Work(source_id="W2", title="A again", doi="10.1/x", provenance=PROV)
    c = Work(source_id="W3", title="C", provenance=PROV)
    assert [w.source_id for w in merge_works([a, c], [b, c])] == ["W1", "W3"]
