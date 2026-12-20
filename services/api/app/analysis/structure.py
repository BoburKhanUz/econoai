"""Dataset structure for the AI planner: time column and, for panel data, the entity column.

Deterministic and conservative: a column is reported only when it is the single unambiguous candidate,
otherwise the structure is left empty and the planner gets no hint.
See P0-2 in docs/audit/2026-12-20-p0-ai-planning-real.md.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import pandas as pd

YEAR_MIN, YEAR_MAX = 1800, 2200
# integer columns count as time only with a time-like name (a count of 1900 people is not a year)
_TIME_NAME = re.compile(r"(yil|year|sana|date|davr|period)", re.IGNORECASE)
_LOG_NAME = re.compile(r"^(ln|log)(_|\s|\b)", re.IGNORECASE)


@dataclass(frozen=True)
class Structure:
    time: str | None = None
    entity: str | None = None
    n_entities: int = 0
    n_periods: int = 0

    @property
    def panel(self) -> bool:
        return self.time is not None and self.entity is not None

    @property
    def series(self) -> bool:
        """One value per period: the time column is unique."""
        return self.time is not None and self.entity is None


def is_log_column(name: str) -> bool:
    """`ln_YHM`, `log_gdp`, `ln YHM` — already logarithms."""
    return bool(_LOG_NAME.match(name.strip()))


def _time_candidates(df: pd.DataFrame, columns: Iterable[dict[str, Any]]) -> list[str]:
    out = []
    for c in columns:
        name, typ = c["name"], c.get("type")
        if name not in df.columns:
            continue
        s = df[name].dropna()
        if s.nunique() < 2:
            continue
        if typ == "datetime" or (
            typ == "integer" and _TIME_NAME.search(name) and bool(s.between(YEAR_MIN, YEAR_MAX).all())
        ):
            out.append(name)
    return out


def detect_structure(df: pd.DataFrame, columns: Iterable[dict[str, Any]]) -> Structure:
    columns = list(columns)
    times = _time_candidates(df, columns)
    if len(times) != 1:
        return Structure()
    t = times[0]
    tv = df[t].dropna()
    n_periods = int(tv.nunique())
    if not tv.duplicated().any():
        return Structure(time=t, n_periods=n_periods)
    entities = []
    for c in columns:
        e = c["name"]
        if c.get("type") != "text" or e not in df.columns or e == t:
            continue
        pair = df[[e, t]].dropna()
        if df[e].nunique() >= 2 and not pair.duplicated().any():
            entities.append(e)
    if len(entities) != 1:
        return Structure()
    e = entities[0]
    return Structure(time=t, entity=e, n_entities=int(df[e].nunique()), n_periods=n_periods)


def describe_uz(s: Structure) -> str:
    """Planner hint (no data values, only column names and counts)."""
    if s.panel:
        return (
            f"Ma’lumot tuzilmasi: panel — obyekt ustuni «{s.entity}» ({s.n_entities} ta), "
            f"vaqt ustuni «{s.time}» ({s.n_periods} davr). Obyektlar bo‘yicha ta’sir yoki bog‘liqlik "
            f"savollarida panel vositasini entity=«{s.entity}», time=«{s.time}» bilan tanlang."
        )
    if s.series:
        return (
            f"Ma’lumot tuzilmasi: vaqt qatori, vaqt ustuni «{s.time}» ({s.n_periods} davr). "
            f"Prognozda time=«{s.time}» deb yozing."
        )
    return ""
