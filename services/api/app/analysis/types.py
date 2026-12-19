"""Result containers shared by all analysis tools. Every number shown to a user comes from here."""

import math
from typing import Any

from pydantic import BaseModel, Field


class AnalysisError(Exception):
    """User-facing problem with the data or parameters (Uzbek message)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class Table(BaseModel):
    name: str
    columns: list[str]
    rows: list[list[Any]]


class Series(BaseModel):
    """Data for charts: x labels and named y lines (optionally a lower/upper band)."""

    name: str
    x: list[Any]
    y: list[float | None]
    lower: list[float | None] | None = None
    upper: list[float | None] | None = None


class AnalysisResult(BaseModel):
    tool: str
    summary: dict[str, Any] = Field(default_factory=dict, description="key statistics (flat)")
    tables: list[Table] = Field(default_factory=list)
    series: list[Series] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list, description="Uzbek warnings and interpretation hints")
    n_obs: int | None = None
    dropped_rows: int = 0


def clean_float(v: Any) -> float | None:
    """JSON-safe float: NaN/inf become None."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def result_numbers(r: AnalysisResult) -> list[float]:
    """Every finite number in a result (used to verify numbers quoted by the LLM)."""
    out: list[float] = []

    def add(v: Any) -> None:
        if isinstance(v, bool):
            return
        if isinstance(v, int | float):
            f = clean_float(v)
            if f is not None:
                out.append(f)

    for v in r.summary.values():
        add(v)
    for t in r.tables:
        for row in t.rows:
            for v in row:
                add(v)
    for s in r.series:
        for seq in (s.y, s.lower or [], s.upper or []):
            for v in seq:
                add(v)
    if r.n_obs is not None:
        add(r.n_obs)
    return out
