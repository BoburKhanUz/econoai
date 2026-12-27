"""Curated table of app/datasources/auto_match.py against the real World Bank and SIAT (`-m live`)."""

import asyncio

import pytest

from app.datasources.auto_match import CONCEPTS, THRESHOLD, score_catalog
from app.datasources.siat import REPUBLIC, SiatClient, SiatError
from app.datasources.worldbank import WorldBankClient, WorldBankError

pytestmark = [pytest.mark.live, pytest.mark.anyio]
AGENT = "EconoAI/0.1 (research prototype)"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_every_curated_world_bank_code_has_annual_values_for_uzbekistan():
    client = WorldBankClient(user_agent=AGENT, timeout_seconds=30)
    limit = asyncio.Semaphore(4)

    async def count(code: str) -> int:
        async with limit:
            d = await client.fetch(code, ["UZB"], 2000, 2025)
        return sum(o.value is not None for o in d.observations)

    codes = [c.wb for c in CONCEPTS if c.wb]
    try:
        counts = dict(zip(codes, await asyncio.gather(*map(count, codes)), strict=True))
    except WorldBankError as e:
        if e.kind == "unavailable":
            pytest.skip(e.message)
        raise
    assert {c: n for c, n in counts.items() if n < 5} == {}


async def test_every_curated_siat_indicator_has_a_national_annual_series():
    client = SiatClient(user_agent=AGENT, timeout_seconds=40)
    try:
        entries = await client.catalog()
        for i in [c.siat for c in CONCEPTS if c.siat]:
            d = await client.indicator(i)
            national = [r for r in d.rows if r.code == REPUBLIC and r.value is not None]
            assert d.frequency == "A" and len(national) >= 5, i
    except SiatError as e:
        if e.kind == "unavailable":
            pytest.skip(e.message)
        raise
    # the full catalogue, not the trimmed test copy
    best = {
        t: score_catalog(entries, t)[0] for t in ("qurilish ishlari hajmi", "talabalar soni", "tug‘ilish")
    }
    assert all(s.score >= THRESHOLD for s in best.values()), best
    assert all(s.score < THRESHOLD for s in score_catalog(entries, "paxta eksporti"))
