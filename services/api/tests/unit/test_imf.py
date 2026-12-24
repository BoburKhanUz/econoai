"""IMF WEO connector parsing, search and frame building on recorded real responses (ADR-021).

Fixtures: tests/fixtures/datasources/imf (see the README there). The two codelists are trimmed to a few codes;
the data files are served XML as recorded. Payloads built inside a test are labelled as synthetic; they only
exercise edge cases (non-numeric values, a DOCTYPE, a missing last-actual year).
"""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.datasources import imf
from app.datasources.imf import (
    ImfClient,
    ImfError,
    parse_availability,
    parse_countries,
    parse_data,
    parse_indicators,
    search_catalog,
)
from app.datasources.imf_service import build_frame

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "datasources" / "imf"
NAMES = {"UZB": "Uzbekistan, Republic of", "KAZ": "Kazakhstan, Republic of"}


def raw(name: str):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def xml(name: str) -> bytes:
    return (FIX / name).read_bytes()


def gdp():
    return parse_data("NGDP_RPCH", xml("weo_NGDP_RPCH_KAZ-UZB.xml"))


def cpi():
    return parse_data("PCPIPCH", xml("weo_PCPIPCH_KAZ-UZB.xml"))


@pytest.fixture(scope="module")
def indicators():
    return parse_indicators(raw("cl_weo_indicator_trimmed.json"))


def test_codelists_and_availability():
    entries = parse_indicators(raw("cl_weo_indicator_trimmed.json"))
    assert sorted(e.code for e in entries) == sorted(
        ["NGDP_RPCH", "NGDPD", "NGDPDPC", "PCPIPCH", "LUR", "LP", "GGXWDG_NGDP", "BCA_NGDPD", "POILBRE"]
    )
    e = next(e for e in entries if e.code == "NGDP_RPCH")
    assert e.name == "Gross domestic product (GDP), Constant prices, Percent change" and e.description
    countries = parse_countries(raw("cl_weo_country_trimmed.json"))
    # G001 (world) is a country group, not a country: left out
    assert [c.code for c in countries] == ["KAZ", "KGZ", "TJK", "TKM", "UZB"]
    assert next(c for c in countries if c.code == "UZB").name == "Uzbekistan, Republic of"
    available = parse_availability(raw("availability_uzb.json"))
    assert len(available) == 38 and {"NGDP_RPCH", "PCPIPCH", "LUR", "NGDPD"} <= available
    assert "POILBRE" not in available  # a commodity price: no Uzbekistan series


def test_search_ranks_exact_code_and_available_first(indicators):
    available = parse_availability(raw("availability_uzb.json"))
    total, hits = search_catalog(indicators, "ngdp_rpch", available)
    assert hits[0].code == "NGDP_RPCH"
    total, hits = search_catalog(indicators, "price", available)
    assert total >= 1 and hits[-1].code == "POILBRE"  # matches but has no Uzbekistan data: ranked last
    total, hits = search_catalog(indicators, "unemployment rate")
    assert [h.code for h in hits] == ["LUR"]
    # plural "s" is ignored and names where the words come first rank higher
    assert [h.code for h in search_catalog(indicators, "consumer prices")[1]] == ["PCPIPCH"]
    assert search_catalog(indicators, "gdp", available)[1][0].code == "NGDPD"
    assert search_catalog(indicators, "  ") == (0, [])


def test_parse_data_keeps_country_groups_and_dataset_metadata():
    d = gdp()
    assert d.name == "Gross domestic product (GDP), Constant prices, Percent change"
    assert d.meta["unit_code"] == "PT" and d.non_numeric == 0 and d.skipped == 0
    assert set(d.countries) == {"UZB", "KAZ"}
    # per-country last actual year comes from the matching <Group COUNTRY=.. INDICATOR=..> element
    assert d.latest_actual("UZB") == 2025 and d.latest_actual("KAZ") == 2024
    assert d.countries["UZB"]["currency"] == "Uzbek som" and d.countries["UZB"]["scale"] == "0"
    assert d.dataset["update_date"] == "2026-10-13T02:00:00Z"
    assert "data.imf.org/en/datasets/IMF.RES:WEO" in d.dataset["suggested_citation"]
    uzb = {o.year: o.value for o in d.observations if o.iso3 == "UZB"}
    assert uzb[2024] == pytest.approx(6.676188) and uzb[2020] == pytest.approx(1.621623)
    assert min(uzb) == 1992 and max(uzb) == 2031


def test_indicator_without_unit_attribute():
    d = parse_data("LUR", xml("weo_LUR_UZB.xml"))
    assert d.name == "Unemployment rate" and "unit_code" not in d.meta
    assert d.latest_actual("UZB") == 2025


def test_unknown_code_is_not_found():
    with pytest.raises(ImfError) as e:
        parse_data("NOTACODE", xml("weo_NOTACODE_UZB.xml"))
    assert e.value.kind == "not_found" and "NOTACODE" in e.value.message


def test_synthetic_edge_cases():
    """Synthetic XML (not an IMF response): a NaN value, a non-annual period, and a DOCTYPE."""
    body = (
        '<?xml version="1.0"?><m:StructureSpecificData xmlns:m="urn:x"><m:DataSet>'
        '<Series COUNTRY="UZB" INDICATOR="X1" FREQUENCY="A"><Obs TIME_PERIOD="2020" OBS_VALUE="NaN"/>'
        '<Obs TIME_PERIOD="2021-Q1" OBS_VALUE="1"/><Obs TIME_PERIOD="2021" OBS_VALUE="2.5"/></Series>'
        "</m:DataSet></m:StructureSpecificData>"
    )
    d = parse_data("X1", body)
    assert [(o.year, o.value) for o in d.observations] == [(2020, None), (2021, 2.5)]
    assert d.non_numeric == 1 and d.skipped == 1 and d.latest_actual("UZB") is None
    with pytest.raises(ImfError, match="DOCTYPE"):
        parse_data("X1", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x/>')
    with pytest.raises(ImfError) as e:
        parse_data("X1", "<html>maintenance</html>")
    assert e.value.kind == "unavailable"


def test_build_frame_drops_projections_by_default():
    parsed, sel = build_frame([gdp(), cpi()], NAMES, (2015, 2030))
    f = parsed.frame
    assert list(f.columns) == ["iso3", "country", "year", "imf_NGDP_RPCH", "imf_PCPIPCH"]
    # only actual data: KAZ up to 2024, UZB up to 2025
    assert f[f.iso3 == "KAZ"]["year"].max() == 2024 and f[f.iso3 == "UZB"]["year"].max() == 2025
    assert f[f.iso3 == "UZB"]["year"].min() == 2015 and len(f) == 10 + 11
    row = f[(f.iso3 == "UZB") & (f.year == 2024)].iloc[0]
    assert row["imf_NGDP_RPCH"] == pytest.approx(6.676188) and row["country"] == "Uzbekistan, Republic of"
    assert sel["NGDP_RPCH"]["latest_actual"] == {"UZB": 2025, "KAZ": 2024}
    assert sel["NGDP_RPCH"]["projection_years_dropped"] == {"KAZ": "2025–2030", "UZB": "2026–2030"}
    assert sel["NGDP_RPCH"]["projection_years_included"] == {}
    assert any("IMF prognozi yillari olinmadi" in line for line in parsed.report)
    col = next(c for c in parsed.columns if c.name == "imf_NGDP_RPCH")
    assert col.original == "Gross domestic product (GDP), Constant prices, Percent change"


def test_build_frame_with_projections_flags_them():
    parsed, sel = build_frame([gdp()], {"UZB": NAMES["UZB"]}, (2024, 2030), include_projections=True)
    assert parsed.frame["year"].tolist() == list(range(2024, 2031))
    assert sel["NGDP_RPCH"]["projection_years_included"] == {"UZB": "2026–2030"}
    assert any("prognozi (haqiqiy ma’lumot emas) kiritildi — UZB: 2026–2030" in x for x in parsed.report)


def test_build_frame_reports_gaps_and_unknown_cut():
    synthetic = parse_data(  # synthetic: no LATEST_ACTUAL_ANNUAL_DATA group, one year missing
        "X1",
        '<?xml version="1.0"?><m:StructureSpecificData xmlns:m="urn:x"><m:DataSet>'
        '<Series COUNTRY="UZB" INDICATOR="X1" FREQUENCY="A"><Obs TIME_PERIOD="2020" OBS_VALUE="1"/>'
        '<Obs TIME_PERIOD="2022" OBS_VALUE="3"/></Series></m:DataSet></m:StructureSpecificData>',
    )
    parsed, sel = build_frame([synthetic], {"UZB": "Uzbekistan"}, (2020, 2022))
    assert parsed.frame["year"].tolist() == [2020, 2022]
    assert sel["X1"]["no_actual_marker"] == ["UZB"]
    assert any("2021" in line and "qiymati yo‘q yillar" in line for line in parsed.report)
    assert any("oxirgi haqiqiy yilni e’lon qilmagan" in line for line in parsed.report)
    with pytest.raises(ImfError) as e:
        build_frame([synthetic], {"UZB": "Uzbekistan"}, (1990, 1995))
    assert e.value.kind == "not_found"


def test_scale_note_for_full_unit_values():
    """NGDPD-like series: SCALE=9 is a display multiplier only (synthetic payload with that attribute)."""
    d = parse_data(
        "NGDPD",
        '<?xml version="1.0"?><m:StructureSpecificData xmlns:m="urn:x"><m:DataSet>'
        '<Series COUNTRY="UZB" INDICATOR="NGDPD" FREQUENCY="A" SCALE="9">'
        '<Obs TIME_PERIOD="2024" OBS_VALUE="121352102000"/></Series></m:DataSet></m:StructureSpecificData>',
    )
    parsed, _ = build_frame([d], {"UZB": "Uzbekistan"})
    assert parsed.frame["imf_NGDPD"].iloc[0] == 121352102000.0  # never rescaled
    assert any("to‘liq birlikda" in line and "milliard" in line for line in parsed.report)


def client(handler, retries=0) -> ImfClient:
    return ImfClient(
        user_agent="EconoAI/0.1 (test)",
        retries=retries,
        backoff_seconds=0,
        transport=httpx.MockTransport(handler),
    )


def test_client_sends_user_agent_accept_and_sorted_countries():
    seen = []

    def handler(r: httpx.Request):
        seen.append((str(r.url), r.headers["user-agent"], r.headers["accept"]))
        return httpx.Response(200, content=xml("weo_NGDP_RPCH_KAZ-UZB.xml"))

    d = asyncio.run(client(handler).indicator("NGDP_RPCH", ["UZB", "KAZ"]))
    url = "https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/KAZ+UZB.NGDP_RPCH.A"
    assert seen == [(url, "EconoAI/0.1 (test)", imf.XML_ACCEPT)]
    assert d.request_url == url and len(d.observations) == 79


def test_client_codelists_and_availability_urls():
    seen = []

    def handler(r: httpx.Request):
        seen.append(str(r.url))
        if "CL_WEO_INDICATOR" in r.url.path:
            return httpx.Response(200, json=raw("cl_weo_indicator_trimmed.json"))
        if "CL_WEO_COUNTRY" in r.url.path:
            return httpx.Response(200, json=raw("cl_weo_country_trimmed.json"))
        return httpx.Response(200, json=raw("availability_uzb.json"))

    c = client(handler)
    assert len(asyncio.run(c.indicators())) == 9
    assert len(asyncio.run(c.countries())) == 5
    assert len(asyncio.run(c.availability("UZB"))) == 38
    assert seen == [
        imf.INDICATORS_URL,
        imf.COUNTRIES_URL,
        "https://api.imf.org/external/sdmx/2.1/availableconstraint/IMF.RES,WEO/UZB..A/all/INDICATOR"
        "?mode=available",
    ]


@pytest.mark.parametrize(
    ("response", "kind"),
    [
        (httpx.Response(404), "not_found"),
        (httpx.Response(503), "unavailable"),
        (httpx.Response(429, headers={"Retry-After": "0"}), "unavailable"),
        (httpx.Response(403), "bad_request"),
    ],
)
def test_client_errors(response, kind):
    calls = []

    def handler(r):
        calls.append(r)
        return response

    with pytest.raises(ImfError) as e:
        asyncio.run(client(handler, retries=1).indicator("NGDP_RPCH", ["UZB"]))
    assert e.value.kind == kind
    assert len(calls) == (2 if kind == "unavailable" else 1)  # only transient errors are retried


def test_validation_before_any_request():
    def handler(r):
        raise AssertionError("no request expected")

    for code, countries in [("ngdp rpch", ["UZB"]), ("NGDP_RPCH", ["Uzbekistan"]), ("NGDP_RPCH", [])]:
        with pytest.raises(ImfError) as e:
            asyncio.run(client(handler).indicator(code, countries))
        assert e.value.kind == "bad_request"


def test_retry_after_is_honoured_within_a_cap():
    c = client(lambda r: httpx.Response(200))
    assert c._wait(0, httpx.Response(429, headers={"Retry-After": "3"})) == 3.0
    assert c._wait(0, httpx.Response(429, headers={"Retry-After": "3600"})) == imf.MAX_RETRY_AFTER
    assert c._wait(0, None) == 0
