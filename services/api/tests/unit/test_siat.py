"""SIAT connector parsing, search and frame building on recorded (trimmed) real responses (ADR-019).

Fixtures: tests/fixtures/datasources/siat (see the README there). Two small payloads built inside a test are
labelled as synthetic; they only exercise edge cases (conflicting duplicates, non-numeric cells).
"""

import asyncio
import importlib.util
import json
from pathlib import Path

import httpx
import pandas as pd
import pytest

from app.datasources import siat
from app.datasources.siat import SiatClient, SiatError, parse_catalog, parse_indicator, search_catalog
from app.datasources.siat_service import build_frame

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "datasources" / "siat"
ROOT = Path(__file__).resolve().parents[4]


def raw(name: str):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def ind(i: int):
    return parse_indicator(i, raw(f"sdmx_data_{i}_trimmed.json"))


@pytest.fixture(scope="module")
def catalog():
    return parse_catalog(raw("catalog_trimmed.json"))


def test_catalogue_leaves_are_indicators_with_category_and_frequency(catalog):
    assert sorted(e.id for e in catalog) == [245, 246, 582, 660, 1189, 1582, 1900, 2401]
    e = next(e for e in catalog if e.id == 246)
    assert e.name == "Doimiy aholi soni (jami)" and e.code == "2.01.02.0001"
    assert e.name_ru.startswith("Численность постоянного населения") and e.name_en
    assert e.periodicity == "Yillik" and e.frequency == "A"
    assert e.updated_at.startswith("2026-11-12") and len(e.category) >= 2
    freq = {e.id: e.frequency for e in catalog}
    assert freq[1582] == "Q" and freq[2401] == "M"


def test_catalogue_in_unexpected_shape_is_unavailable():
    with pytest.raises(SiatError) as e:
        parse_catalog({"detail": "x"})
    assert e.value.kind == "unavailable"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("246", [246]),
        ("2.01.02", [246, 245]),  # code prefix, catalogue order
        ("doimiy aholi", [246, 245]),  # whole words; the shorter (more general) name first
        ("DOIMIY   aholi soni", [246, 245]),
        ("o'sish sur'ati", [582]),  # ASCII apostrophe finds o‘sish sur’ati
        ("oʻsish surʼati", [582]),
        ("постоянного населения", [246, 245]),
        ("permanent population", [246, 245]),
        ("yo‘q narsa", []),
        ("   ", []),
    ],
)
def test_search(catalog, query, expected):
    total, hits = search_catalog(catalog, query, limit=10)
    assert [e.id for e in hits] == expected and total == len(expected)


def test_search_ranks_whole_words_and_general_names_first_and_limits(catalog):
    total, hits = search_catalog(catalog, "aholi", limit=2)
    assert total == 3 and [e.id for e in hits] == [246, 245]  # before 660 "Aholi jon boshiga ..."
    total, hits = search_catalog(catalog, "holi", limit=5)  # inside a word only: still found, ranked after
    assert total == 3


def test_annual_regional_file():
    d = ind(246)
    assert d.frequency == "A" and d.territorial and d.district_rows == 2
    assert {r.code for r in d.rows} == {"1700", "1735", "1703", "1706"}
    assert len(d.rows) == 4 * 8 and not d.skipped_columns and not d.non_numeric
    r = next(r for r in d.rows if r.code == "1700" and r.period == "2020")
    assert r.value == 34585.0 and r.name == "O‘zbekiston Respublikasi"
    assert d.meta["unit"] == "ming kishi" and d.meta["code"] == "2.01.02.0001"
    assert d.meta["last_modified"] == "2026-11-12" and "qayta hisoblangan" in d.meta["note"]
    assert d.request_url == "https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_246.json"
    assert d.page_url == "https://siat.stat.uz/data/246/"
    assert not {"officer", "phone", "email"} & set(d.meta)


def test_quarterly_monthly_and_stray_columns():
    q = ind(1582)
    assert q.frequency == "Q" and sorted({r.period for r in q.rows})[:2] == ["2023-Q1", "2023-Q2"]
    assert q.meta["name"] == "Yalpi hududiy mahsulot hajmi (joriy narxlarda, choraklik)"  # "Data set name"
    m = ind(2401)
    assert m.frequency == "M" and m.district_rows == 1
    assert sorted({r.period for r in m.rows}) == [f"2024-{i:02d}" for i in range(1, 7)]
    s = ind(1900)
    assert s.skipped_columns == ["Unnamed: 26", "Unnamed: 27", "Unnamed: 28"]
    assert sorted({r.period for r in s.rows}) == ["2001", "2002", "2003"]


def test_non_territorial_classifier():
    d = ind(1189)
    assert not d.territorial and d.district_rows == 0
    assert [c for c in dict.fromkeys(r.code for r in d.rows)] == ["100.0", "110", "120.0", "210"]


def test_number_cells():
    assert siat._number(12) == (12.0, None)
    assert siat._number("1 234,5") == (1234.5, None)
    assert siat._number("-") == (None, "-")
    assert siat._number(float("nan")) == (None, None)
    assert siat._number("") == (None, None)


def test_file_without_period_columns_is_not_found():
    payload = [
        {"metadata": [], "data": [{"Code": "1700", "Klassifikator": "X", "Unnamed: 1": 1}]}
    ]  # synthetic
    with pytest.raises(SiatError) as e:
        parse_indicator(1, payload)
    assert e.value.kind == "not_found"


def test_regional_frame_default_is_the_regions_without_the_republic():
    parsed, sel = build_frame([ind(246)], None, (2016, 2019))
    f = parsed.frame
    assert list(f.columns) == ["Hudud", "Yil", "siat_246"]
    assert sel == {"level": "regions", "items": ["1703", "1706", "1735"]}
    assert set(f["Hudud"]) == {"Andijon viloyati", "Buxoro viloyati", "Qoraqalpog‘iston Respublikasi"}
    assert f["Yil"].tolist()[:4] == [2016, 2017, 2018, 2019] and len(f) == 12
    raw_246 = {(r.code, r.period): r.value for r in ind(246).rows}
    assert (
        f.loc[(f["Hudud"] == "Andijon viloyati") & (f["Yil"] == 2018), "siat_246"].item()
        == raw_246[("1703", "2018")]
    )
    col = next(c for c in parsed.columns if c.name == "siat_246")
    assert col.original == "Doimiy aholi soni (jami)" and col.note.endswith("[ming kishi]")
    assert parsed.report[0] == "12 ta qator, 3 ta ustun olindi."
    assert any("tuman/shahar darajasidagi 2 ta qator olinmadi" in x for x in parsed.report)
    assert any(x.startswith("SIAT 246 izohi (agentlik):") for x in parsed.report)


def test_requested_years_outside_data_are_reported_not_filled():
    parsed, _ = build_frame([ind(246)], ["1703"], (2014, 2016))
    assert parsed.frame["Yil"].tolist() == [2015, 2016]
    assert any("qiymati yo‘q yillar (to‘ldirilmadi) — Andijon viloyati: 2014" in x for x in parsed.report)


def test_regional_and_national_indicators_merge_on_the_republic():
    parsed, sel = build_frame([ind(246), ind(582)], None, (None, None))
    f = parsed.frame
    assert list(f.columns) == ["Yil", "siat_246", "siat_582"] and sel["level"] == "republic"
    assert len(f) == 8 and f["siat_582"].notna().all()
    assert any("faqat respublika darajasida" in x for x in parsed.report)


def test_republic_with_regions_is_flagged():
    parsed, sel = build_frame([ind(1582)], ["1700", "1703"], (2024, None))
    f = parsed.frame
    assert list(f.columns) == ["Hudud", "Davr", "siat_1582"] and sel["items"] == ["1700", "1703"]
    assert f["Davr"].tolist()[:4] == ["2024-Q1", "2024-Q2", "2024-Q3", "2024-Q4"]
    assert next(c for c in parsed.columns if c.name == "Davr").type == "text"
    assert any("hududlar yig‘indisi" in x for x in parsed.report)


def test_monthly_national_frame():
    parsed, sel = build_frame([ind(2401)], ["1700"], (None, None))
    assert list(parsed.frame.columns) == ["Davr", "siat_2401"] and sel["level"] == "republic"
    assert parsed.frame["Davr"].iloc[0] == "2024-01"


def test_classifier_frame_keeps_codes_and_file_order():
    parsed, sel = build_frame([ind(1189)], None, (2021, 2022))
    f = parsed.frame
    assert list(f.columns) == ["Kod", "Toifa", "Yil", "siat_1189"] and sel["level"] == "classifier"
    assert list(dict.fromkeys(f["Kod"])) == ["100.0", "110", "120.0", "210"]
    assert f["Toifa"].tolist().count("Homashyo") == 4  # two different items share a name; codes differ


def test_stray_columns_are_reported():
    parsed, _ = build_frame([ind(1900)], None, (None, None))
    assert any("davr bo‘lmagan 3 ta ustun bor (Unnamed: 26" in x for x in parsed.report)
    assert list(parsed.frame["Yil"].unique()) == [2001, 2002, 2003]


@pytest.mark.parametrize(
    ("items", "regions", "kind", "text"),
    [
        ([246, 1582], None, "bad_request", "Turli davriylikdagi"),
        ([1189, 582], None, "bad_request", "bittadan import"),
        ([1189], ["1703"], "bad_request", "hudud tanlab bo‘lmaydi"),
        ([246], ["17"], "bad_request", "Hudud kodi noto‘g‘ri"),
        ([246], ["1799"], "not_found", "qiymatlar yo‘q"),
    ],
)
def test_frame_errors(items, regions, kind, text):
    with pytest.raises(SiatError) as e:
        build_frame([ind(i) for i in items], regions, (None, None))
    assert e.value.kind == kind and text in e.value.message


def test_conflicting_duplicates_are_left_empty_and_non_numeric_cells_reported():
    payload = [  # synthetic: the same region twice with different values, and a "-" marker
        {
            "metadata": [{"name_en": "Indicator name", "value_uz": "Sinov"}],
            "data": [
                {"Code": "1703", "Klassifikator": "A", "2020": 1.0, "2021": "-"},
                {"Code": "1703", "Klassifikator": "A", "2020": 2.0, "2021": 5},
                {"Code": "1706", "Klassifikator": "B", "2020": 3.0, "2021": 4},
            ],
        }
    ]
    parsed, _ = build_frame([parse_indicator(9, payload)], None, (None, None))
    f = parsed.frame.set_index(["Hudud", "Yil"])["siat_9"]
    assert ("A", 2020) not in f.index and f[("B", 2020)] == 3.0  # the conflicting cell is not guessed
    assert any("bir-biriga zid qiymatlar" in x for x in parsed.report)
    assert any("son bo‘lmagan kataklar bo‘sh qoldirildi (-)" in x for x in parsed.report)


def test_connector_reads_the_same_values_as_the_demo_file():
    """The demo panel (scripts/make_demo_data.py, 2026-12-19) and the recorded 246 file agree."""
    demo = pd.read_excel(ROOT / "demo" / "data" / "hududlar_panel_2010_2025.xlsx", sheet_name="Hududlar")
    parsed, _ = build_frame([ind(246)], None, (2015, 2022))
    merged = parsed.frame.merge(demo[["Hudud", "Yil", "Aholi"]], on=["Hudud", "Yil"], how="left")
    assert len(merged) == 3 * 8 and (merged["siat_246"] == merged["Aholi"]).all()


def test_demo_script_uses_the_connector_parser():
    spec = importlib.util.spec_from_file_location("make_demo_data", ROOT / "scripts" / "make_demo_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.meta is siat.metadata and module.by_region is siat.by_region
    assert module.URL == siat.DATA_URL and module.PAGE == siat.PAGE_URL
    block = raw("sdmx_data_246_trimmed.json")[0]
    assert sorted(module.by_region(block)) == ["1700", "1703", "1706", "1735"]
    assert module.meta(block)["Unit of measurement"] == "ming kishi"


def client(handler, retries=0) -> SiatClient:
    return SiatClient(
        user_agent="EconoAI/0.1 (test)",
        retries=retries,
        backoff_seconds=0,
        transport=httpx.MockTransport(handler),
    )


def test_client_sends_user_agent_and_parses():
    seen = []

    def handler(r: httpx.Request):
        seen.append((str(r.url), r.headers["user-agent"]))
        return httpx.Response(200, json=raw("sdmx_data_582_trimmed.json"))

    d = asyncio.run(client(handler).indicator(582))
    assert seen == [(siat.DATA_URL.format(id=582), "EconoAI/0.1 (test)")]
    assert d.frequency == "A" and len(d.rows) == 8


@pytest.mark.parametrize(
    ("response", "kind"),
    [
        (httpx.Response(404, text="<html>Not Found</html>"), "not_found"),
        (httpx.Response(503), "unavailable"),
        (httpx.Response(200, text="<html>maintenance</html>"), "unavailable"),
        (httpx.Response(403), "bad_request"),
    ],
)
def test_client_errors(response, kind):
    calls = []

    def handler(r):
        calls.append(r)
        return response

    with pytest.raises(SiatError) as e:
        asyncio.run(client(handler, retries=1).indicator(246))
    assert e.value.kind == kind
    assert len(calls) == (2 if kind == "unavailable" else 1)  # only transient failures are retried


def test_bad_id_is_refused_before_any_request():
    with pytest.raises(SiatError) as e:
        asyncio.run(client(lambda r: httpx.Response(500)).indicator(0))
    assert e.value.kind == "bad_request"
