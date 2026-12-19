"""Real World Bank API (deselected by default; run with `uv run pytest -q -m live`).

Service-side unavailability (both v2 and Data360 down) is skipped with its message; wrong parsing fails.
"""

import pytest

from app.datasources.worldbank import WorldBankClient, WorldBankError

pytestmark = [pytest.mark.live, pytest.mark.anyio]


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_uzbekistan_inflation_real_values():
    client = WorldBankClient(user_agent="EconoAI/0.1 (research prototype)", timeout_seconds=30)
    try:
        d = await client.fetch("FP.CPI.TOTL.ZG", ["UZB", "KAZ"], 2015, 2020)
    except WorldBankError as e:
        if e.kind == "unavailable":
            pytest.skip(e.message)
        raise
    assert d.endpoint in {"v2", "data360"}
    assert {o.iso3 for o in d.observations} == {"UZB", "KAZ"}
    years = {o.year for o in d.observations if o.iso3 == "UZB" and o.value is not None}
    assert years >= {2016, 2017, 2018, 2019}
    assert all(-50 < o.value < 1000 for o in d.observations if o.value is not None)
    assert d.request_urls and all("worldbank.org" in u for u in d.request_urls)
