"""Time unit of the analysed data (yil, chorak, oy), read from the dataset's time column.

The interpretation of a VAR, IRF, forecast or time-series test speaks of periods (lags, IRF steps, forecast
horizon). On annual IMF data the real model called the IRF steps «oy» and «chorak» (2026-12-24 probe), so the
unit is detected here, passed to the interpretation prompt and checked in the text (`claims.check_claims`).

Deterministic and conservative: the unit is reported only when the time column clearly is annual (integer
years with integer steps), quarterly or monthly (dates with that frequency, or «2020Q1» / «2020-01» labels);
otherwise None and nothing is checked.
"""

import re
from dataclasses import dataclass
from typing import Any

import pandas as pd

from app.analysis.structure import YEAR_MAX, YEAR_MIN

ADJECTIVE = {"yil": "yillik", "chorak": "choraklik", "oy": "oylik"}
_QUARTER_LABEL = re.compile(r"^\s*\d{4}\s*[-/ ]?\s*[Qq][1-4]\s*$|^\s*[Qq][1-4]\s*[-/ ]?\s*\d{4}\s*$")
_MONTH_LABEL = re.compile(r"^\s*\d{4}\s*[-/.]\s*(?:0?[1-9]|1[0-2])\s*$")
MIN_PERIODS = 3


@dataclass(frozen=True)
class Period:
    unit: str  # "yil" | "chorak" | "oy"
    column: str
    first: str
    last: str

    def describe(self) -> str:
        return f"ma’lumot {ADJECTIVE[self.unit]} (vaqt ustuni «{self.column}»: {self.first}–{self.last})"


def _from_dates(s: pd.Series) -> str | None:
    idx = pd.DatetimeIndex(sorted(s.unique()))
    try:
        with pd.option_context("future.infer_freq_returns_offset", True):
            offset = pd.infer_freq(idx)
    except (TypeError, ValueError):
        offset = None
    freq = getattr(offset, "freqstr", offset)
    if freq:
        head = freq.lstrip("B").upper()
        if head.startswith(("A", "Y")):
            return "yil"
        if head.startswith("Q"):
            return "chorak"
        if head.startswith("M"):
            return "oy"
        return None
    days = float(pd.Series(idx).diff().dt.days.dropna().median())  # gaps: the usual step decides
    for unit, low, high in (("yil", 360, 370), ("chorak", 88, 93), ("oy", 28, 31)):
        if low <= days <= high:
            return unit
    return None


def _label(v: Any, unit: str) -> str:
    if isinstance(v, pd.Timestamp):
        if unit == "yil":
            return str(v.year)
        if unit == "chorak":
            return f"{v.year}Q{v.quarter}"
        return f"{v.year}-{v.month:02d}"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def detect_period(frame: pd.DataFrame, time: str | None, columns: list[str] | None = None) -> Period | None:
    """Unit of `time` over the rows where every analysed column has a value (all rows when none is given)."""
    if not time or time not in frame.columns:
        return None
    used = [c for c in (columns or []) if c in frame.columns and c != time]
    rows = frame.dropna(subset=used) if used else frame
    s = rows[time].dropna()
    if s.nunique() < MIN_PERIODS:
        return None
    s = s.sort_values()
    unit: str | None = None
    if pd.api.types.is_datetime64_any_dtype(s):
        unit = _from_dates(s)
    elif pd.api.types.is_numeric_dtype(s):
        values = s.to_numpy(dtype="float64")
        steps = pd.Series(values).diff().dropna()
        if (
            all(float(v).is_integer() for v in values)
            and YEAR_MIN <= values.min()
            and values.max() <= YEAR_MAX
            and (steps > 0).all()
            and all(float(d).is_integer() for d in steps)
            and steps.min() == 1
        ):
            unit = "yil"
    else:
        labels = s.astype(str)
        if labels.map(lambda x: bool(_QUARTER_LABEL.match(x))).all():
            unit = "chorak"
        elif labels.map(lambda x: bool(_MONTH_LABEL.match(x))).all():
            unit = "oy"
    if unit is None:
        return None
    return Period(unit=unit, column=time, first=_label(s.iloc[0], unit), last=_label(s.iloc[-1], unit))


def analysed_columns(params: dict[str, Any]) -> list[str]:
    cols: list[Any] = [params.get("value"), params.get("y")]
    for key in ("x", "columns"):
        v = params.get(key)
        cols += v if isinstance(v, list) else [v]
    return [c for c in cols if isinstance(c, str)]
