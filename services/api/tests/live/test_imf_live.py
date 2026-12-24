"""Real IMF SDMX API, WEO (deselected by default; run with `uv run pytest -q -m live -k imf`).

API-side unavailability is skipped with its message; a wrong parse fails. Values are not pinned (the IMF
revises WEO data twice a year), only their shape and plausibility.
"""

import pytest

from app.datasources.imf import ImfClient, ImfError, search_catalog
from app.datasources.imf_service import build_frame

pytestmark = [pytest.mark.live, pytest.mark.anyio]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client() -> ImfClient:
    return ImfClient(user_agent="EconoAI/0.1 (research prototype)", timeout_seconds=60)


async def _or_skip(coro):
    try:
        return await coro
    except ImfError as e:
        if e.kind == "unavailable":
            pytest.skip(e.message)
        raise


async def test_catalogue_and_uzbekistan_availability():
    entries = await _or_skip(client().indicators())
    countries = await _or_skip(client().countries())
    available = await _or_skip(client().availability("UZB"))
    print(f"WEO indicators: {len(entries)}; countries: {len(countries)}; with UZB data: {len(available)}")
    assert len(entries) > 100 and any(c.code == "UZB" for c in countries)
    assert {"NGDP_RPCH", "PCPIPCH", "NGDPD", "LUR", "GGXWDG_NGDP"} <= available
    total, hits = search_catalog(entries, "unemployment rate", available)
    print(f"'unemployment rate': {total}; first: {[(h.code, h.name) for h in hits[:3]]}")
    assert hits[0].code == "LUR"


async def test_import_gdp_growth_and_inflation_uzb_kaz():
    c = client()
    gdp = await _or_skip(c.indicator("NGDP_RPCH", ["UZB", "KAZ"]))
    cpi = await _or_skip(c.indicator("PCPIPCH", ["UZB", "KAZ"]))
    names = {"UZB": "Uzbekistan", "KAZ": "Kazakhstan"}
    parsed, sel = build_frame([gdp, cpi], names, (2015, 2030))
    f = parsed.frame
    print(f"{gdp.code}: {gdp.name}; WEO update {gdp.dataset.get('update_date')}; {gdp.request_url}")
    s = sel["NGDP_RPCH"]
    print(f"latest actual: {s['latest_actual']}; dropped: {s['projection_years_dropped']}")
    print(f"rows {len(f)}; years UZB {f[f.iso3 == 'UZB']['year'].min()}–{f[f.iso3 == 'UZB']['year'].max()}")
    print(f[f.iso3 == "UZB"].tail(3).to_string())
    assert list(f.columns) == ["iso3", "country", "year", "imf_NGDP_RPCH", "imf_PCPIPCH"]
    latest = gdp.latest_actual("UZB")
    assert latest is not None and 2023 <= latest <= 2030
    assert f[f.iso3 == "UZB"]["year"].max() == latest  # projections left out by default
    uzb = f[f.iso3 == "UZB"].set_index("year")
    assert uzb.loc[2015:2024, "imf_NGDP_RPCH"].between(-10, 15).all()  # real GDP growth, percent
    assert uzb.loc[2015:2024, "imf_PCPIPCH"].between(0, 40).all()  # CPI inflation, percent


async def test_ngdpd_is_in_full_units():
    d = await _or_skip(client().indicator("NGDPD", ["UZB"]))
    v = {o.year: o.value for o in d.observations}[2024]
    print(f"NGDPD UZB 2024 = {v} (SCALE {d.countries['UZB'].get('scale')})")
    assert 5e10 < v < 5e11  # tens of billions of US dollars, not "121.35"
