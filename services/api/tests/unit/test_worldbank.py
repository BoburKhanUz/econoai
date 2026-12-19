"""World Bank client: v2 → Data360 fallback, errors, frame building (httpx MockTransport, no network)."""

import json
from pathlib import Path

import httpx
import pytest

from app.datasources.service import build_frame
from app.datasources.worldbank import IndicatorData, Observation, WorldBankClient, WorldBankError

FIX = Path(__file__).parent.parent / "fixtures" / "datasources"
DATA360 = json.loads((FIX / "wb_data360_cpi_uzb_kaz.json").read_text())
DATA360_EMPTY = json.loads((FIX / "wb_data360_empty.json").read_text())
V2_INDICATOR = json.loads((FIX / "wb_v2_indicator_cpi.json").read_text())


@pytest.fixture
def anyio_backend():
    return "asyncio"


def v2_row(iso3, country, year, value):
    # Written from the documented v2 schema (no successful v2 data response could be recorded; see README).
    return {
        "indicator": {"id": "FP.CPI.TOTL.ZG", "value": "Inflation, consumer prices (annual %)"},
        "country": {"id": iso3[:2], "value": country},
        "countryiso3code": iso3,
        "date": str(year),
        "value": value,
    }


def client(handler, calls):
    def wrapped(request: httpx.Request):
        calls.append(str(request.url))
        return handler(request)

    return WorldBankClient(
        user_agent="EconoAI/0.1 (test)", retries=1, backoff_seconds=0, transport=httpx.MockTransport(wrapped)
    )


def is_v2_data(r):
    return r.url.host == "api.worldbank.org" and "/country/" in r.url.path


def is_v2_indicator(r):
    return r.url.host == "api.worldbank.org" and r.url.path.startswith("/v2/indicator/")


@pytest.mark.anyio
async def test_v2_paginated_success_with_indicator_name():
    pages = {
        "1": [
            {"page": 1, "pages": 2, "per_page": 1000, "total": 3},
            [v2_row("UZB", "Uzbekistan", 2020, 12.9)],
        ],
        "2": [
            {"page": 2, "pages": 2, "per_page": 1000, "total": 3},
            [v2_row("UZB", "Uzbekistan", 2019, 14.5), v2_row("KAZ", "Kazakhstan", 2019, None)],
        ],
    }

    def handler(r):
        if is_v2_data(r):
            return httpx.Response(200, json=pages[r.url.params["page"]])
        if is_v2_indicator(r):
            return httpx.Response(200, json=V2_INDICATOR)
        return httpx.Response(404)

    calls = []
    d = await client(handler, calls).fetch("FP.CPI.TOTL.ZG", ["UZB", "KAZ"], 2019, 2020)
    assert d.endpoint == "v2" and d.name == "Inflation, consumer prices (annual %)"
    assert [(o.iso3, o.year, o.value) for o in d.observations] == [
        ("UZB", 2020, 12.9),
        ("UZB", 2019, 14.5),
        ("KAZ", 2019, None),
    ]
    assert d.country_names == {"UZB": "Uzbekistan", "KAZ": "Kazakhstan"}
    assert len(d.request_urls) == 2 and "UZB;KAZ" in d.request_urls[0]
    assert not any("data360" in c for c in calls)


@pytest.mark.anyio
async def test_v2_502_falls_back_to_data360_recorded_response():
    def handler(r):
        if is_v2_data(r):
            return httpx.Response(502, text="<html>bad gateway</html>")
        if is_v2_indicator(r):
            return httpx.Response(200, json=V2_INDICATOR)
        if r.url.host == "data360api.worldbank.org":
            assert r.url.params["INDICATOR"] == "WB_WDI_FP_CPI_TOTL_ZG"
            assert r.url.params["REF_AREA"] == "UZB,KAZ"
            return httpx.Response(200, json=DATA360)
        return httpx.Response(404)

    calls = []
    d = await client(handler, calls).fetch("FP.CPI.TOTL.ZG", ["UZB", "KAZ"], 2015, 2020)
    assert d.endpoint == "data360"
    assert len(d.observations) == DATA360["count"] == 12
    assert {o.iso3 for o in d.observations} == {"UZB", "KAZ"}
    uzb2016 = next(o for o in d.observations if o.iso3 == "UZB" and o.year == 2016)
    assert uzb2016.value == pytest.approx(8.130887)
    assert sum(is_v2 for is_v2 in ("/country/" in c for c in calls)) == 2  # 1 try + 1 retry


@pytest.mark.anyio
async def test_both_endpoints_down_is_unavailable():
    calls = []
    with pytest.raises(WorldBankError) as e:
        await client(lambda r: httpx.Response(503), calls).fetch("FP.CPI.TOTL.ZG", ["UZB"], 2015, 2020)
    assert e.value.kind == "unavailable" and "Data360" in e.value.message


@pytest.mark.anyio
async def test_network_error_is_unavailable():
    def handler(r):
        raise httpx.ConnectError("boom")

    with pytest.raises(WorldBankError) as e:
        await client(handler, []).fetch("FP.CPI.TOTL.ZG", ["UZB"], 2015, 2020)
    assert e.value.kind == "unavailable"


@pytest.mark.anyio
@pytest.mark.parametrize(("code", "countries"), [("fp cpi", ["UZB"]), ("FP.CPI.TOTL.ZG", ["UZ"])])
async def test_invalid_input_rejected_without_request(code, countries):
    calls = []
    with pytest.raises(WorldBankError) as e:
        await client(lambda r: httpx.Response(200), calls).fetch(code, countries, 2015, 2020)
    assert e.value.kind == "bad_request" and calls == []


@pytest.mark.anyio
async def test_v2_message_then_data360_empty_is_not_found():
    v2_msg = [
        {
            "message": [
                {"id": "120", "key": "Invalid value", "value": "The provided parameter value is not valid"}
            ]
        }
    ]

    def handler(r):
        if is_v2_data(r):
            return httpx.Response(200, json=v2_msg)
        if r.url.host == "data360api.worldbank.org":
            return httpx.Response(200, json=DATA360_EMPTY)
        return httpx.Response(404)

    with pytest.raises(WorldBankError) as e:
        await client(handler, []).fetch("NOT.A.CODE", ["UZB"], 2015, 2020)
    assert e.value.kind == "not_found"


def test_build_frame_wide_merge_with_missing_report():
    a = IndicatorData(
        "FP.CPI.TOTL.ZG",
        "Inflation",
        "v2",
        [Observation("UZB", 2019, 14.5), Observation("UZB", 2020, 12.9), Observation("KAZ", 2020, 6.8)],
        ["u1"],
        None,
        {"UZB": "Uzbekistan", "KAZ": "Kazakhstan"},
    )
    b = IndicatorData(
        "NY.GDP.MKTP.KD.ZG",
        "GDP growth",
        "data360",
        [Observation("UZB", 2020, 2.0), Observation("UZB", 2018, None)],
        ["u2"],
        None,
    )
    p = build_frame([a, b])
    f = p.frame
    assert list(f.columns) == ["iso3", "country", "year", "FP.CPI.TOTL.ZG", "NY.GDP.MKTP.KD.ZG"]
    # (UZB, 2018) has no value for any indicator → dropped
    assert f[["iso3", "year"]].values.tolist() == [["KAZ", 2020], ["UZB", 2019], ["UZB", 2020]]
    assert f["country"].tolist() == ["Kazakhstan", "Uzbekistan", "Uzbekistan"]
    assert str(f["year"].dtype) == "int64"
    types = {c.name: c.type for c in p.columns}
    assert types["year"] == "integer" and types["NY.GDP.MKTP.KD.ZG"] == "numeric"
    assert any("NY.GDP.MKTP.KD.ZG" in line and "2 ta" in line for line in p.report)


def test_build_frame_all_empty_is_not_found():
    a = IndicatorData("FP.CPI.TOTL.ZG", "Inflation", "v2", [Observation("UZB", 2019, None)], ["u"], None)
    with pytest.raises(WorldBankError) as e:
        build_frame([a])
    assert e.value.kind == "not_found"
