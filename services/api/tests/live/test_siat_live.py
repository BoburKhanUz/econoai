"""Real SIAT portal (deselected by default; run with `uv run pytest -q -m live -k siat`).

Portal-side unavailability is skipped with its message; a wrong parse fails. Values are not pinned (the
agency revises data, e.g. after the 2026 census), only their shape and plausibility.
"""

import pytest

from app.datasources.siat import SiatClient, SiatError, search_catalog
from app.datasources.siat_service import build_frame

pytestmark = [pytest.mark.live, pytest.mark.anyio]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client() -> SiatClient:
    return SiatClient(user_agent="EconoAI/0.1 (research prototype)", timeout_seconds=60)


async def test_catalogue_search_aholi():
    try:
        entries = await client().catalog()
    except SiatError as e:
        if e.kind == "unavailable":
            pytest.skip(e.message)
        raise
    print(f"catalogue: {len(entries)} indicators")
    assert len(entries) > 2000
    total, hits = search_catalog(entries, "aholi", limit=10)
    print(f"'aholi': {total} matches; first: {[(e.id, e.name, e.periodicity) for e in hits[:5]]}")
    assert total > 10 and all("aholi" in e.name.casefold() or "aholi" in e.name_uzc for e in hits[:3])
    total, hits = search_catalog(entries, "246")
    assert [e.id for e in hits] == [246] and hits[0].frequency == "A"


async def test_import_population_246_2015_2020():
    try:
        d = await client().indicator(246)
    except SiatError as e:
        if e.kind == "unavailable":
            pytest.skip(e.message)
        raise
    parsed, sel = build_frame([d], None, (2015, 2020))
    f = parsed.frame
    print(f"246: {d.name} [{d.meta.get('unit')}], last modified {d.meta.get('last_modified')}")
    print(f"rows {len(f)}, regions {f['Hudud'].nunique()}, years {sorted(f['Yil'].unique())}")
    print(f.head(3).to_string())
    print("\n".join(parsed.report[:4]))
    assert d.territorial and d.frequency == "A"
    assert sel["level"] == "regions" and len(sel["items"]) == 14
    assert list(f.columns) == ["Hudud", "Yil", "siat_246"] and len(f) == 14 * 6
    assert sorted(f["Yil"].unique()) == list(range(2015, 2021))
    assert f["siat_246"].between(100, 10_000).all()  # thousand persons per region
    republic = [r.value for r in d.rows if r.code == "1700" and r.period in {"2015", "2020"}]
    assert all(25_000 < v < 45_000 for v in republic)
