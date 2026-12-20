"""Time series tests (statsmodels): ADF unit root test and Granger causality (P1-2, methods catalog).

Computed, never generated (rule 10): every statistic, p-value and critical value in the tables comes from
statsmodels. Both tests need one value per period in time order; a time column with repeated values (panel
data) is an error rather than a silently wrong series.
"""

import warnings
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from statsmodels.tsa.stattools import adfuller, grangercausalitytests

from app.analysis.frame import numeric_frame, require_columns
from app.analysis.types import AnalysisError, AnalysisResult, Table, clean_float

ALPHA = 0.05
ADF_MIN_OBS = 10
SHORT_SERIES = 30


class UnitRootParams(BaseModel):
    columns: list[str] = Field(min_length=1, max_length=10, description="time series columns to test")
    time: str | None = Field(default=None, description="time column; empty = row order")
    trend: Literal["c", "ct"] = Field(default="c", description="c = constant, ct = constant + linear trend")
    max_lag: int | None = Field(default=None, ge=0, le=12, description="lags; empty = chosen by AIC")
    differences: bool = Field(default=True, description="also test the first difference")


class GrangerParams(BaseModel):
    y: str = Field(description="effect series")
    x: str = Field(description="candidate cause: do past values of x help predict y?")
    time: str | None = Field(default=None, description="time column; empty = row order")
    max_lag: int = Field(default=2, ge=1, le=8)
    differences: bool = Field(default=False, description="test first differences (non-stationary series)")


def _ordered(df: pd.DataFrame, cols: list[str], time: str | None) -> pd.DataFrame:
    data = numeric_frame(df, cols)
    if not time:
        return data.reset_index(drop=True)
    require_columns(df, [time])
    if time in cols:
        raise AnalysisError("Vaqt ustuni tekshiriladigan ustunlar orasida bo‘lmasligi kerak.")
    frame = pd.concat([df[[time]], data], axis=1).dropna(subset=[time])
    if frame[time].duplicated().any():
        raise AnalysisError(
            "Vaqt ustunida takroriy qiymatlar bor (panel ma’lumot?). Bu test uchun har davrda bitta qiymat "
            "bo‘lishi kerak."
        )
    return frame.sort_values(time)[cols].reset_index(drop=True)


def _trim(data: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Drop leading/trailing rows with gaps; a gap inside the series would shift the lags."""
    valid = data.notna().all(axis=1).to_numpy()
    if not valid.any():
        raise AnalysisError("Qatorda qiymat yo‘q.")
    first, last = valid.argmax(), len(valid) - valid[::-1].argmax()
    if not valid[first:last].all():
        raise AnalysisError(
            "Qator o‘rtasida bo‘sh qiymatlar bor. Avval ularni to‘ldiring yoki davrni qisqartiring."
        )
    return data.iloc[first:last].reset_index(drop=True), int(len(valid) - (last - first))


def aic_max_lag(n: int) -> int:
    """Upper bound of the AIC lag search: Schwert's 12·(n/100)^¼, but at most (n-1)/4 so that a short
    annual series keeps enough observations (with n = 16 the Schwert bound alone allows 7 lags)."""
    return max(0, min(int(12 * (n / 100) ** 0.25), (n - 1) // 4))


def _adf(v: np.ndarray, trend: str, max_lag: int | None, name: str):
    if len(v) < ADF_MIN_OBS:
        raise AnalysisError(f"«{name}»: ADF testi uchun kamida {ADF_MIN_OBS} kuzatuv kerak (hozir {len(v)}).")
    if np.ptp(v) == 0:
        raise AnalysisError(f"«{name}» o‘zgarmas qator — test qilib bo‘lmaydi.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if max_lag is None:
                return adfuller(
                    v, maxlag=aic_max_lag(len(v)), regression=trend, autolag="AIC", result_object=True
                )
            return adfuller(v, maxlag=max_lag, regression=trend, autolag=None, result_object=True)
    except ValueError as e:
        raise AnalysisError(
            f"«{name}»: qator bu lag soni uchun juda qisqa ({len(v)} kuzatuv). Lagni kamaytiring."
        ) from e


def _adf_row(name: str, form: str, r) -> list:
    cv = r.critical_values
    verdict = "statsionar" if r.pvalue < ALPHA else "birlik ildiz rad etilmadi"
    return [
        name,
        form,
        clean_float(r.statistic),
        clean_float(r.pvalue),
        int(r.lags),
        int(r.nobs),
        clean_float(cv["1%"]),
        clean_float(cv["5%"]),
        clean_float(cv["10%"]),
        verdict,
    ]


def unit_root(df: pd.DataFrame, p: UnitRootParams) -> AnalysisResult:
    cols = list(dict.fromkeys(p.columns))
    data = _ordered(df, cols, p.time)
    rows, orders, dropped_total, n_max = [], [], 0, 0
    for c in cols:
        series, dropped = _trim(data[[c]])
        dropped_total += dropped
        v = series[c].to_numpy(dtype="float64")
        n_max = max(n_max, len(v))
        level = _adf(v, p.trend, p.max_lag, c)
        rows.append(_adf_row(c, "daraja", level))
        order = "I(0)" if level.pvalue < ALPHA else None
        if p.differences:
            diff = _adf(np.diff(v), p.trend, p.max_lag, f"{c} (1-farq)")
            rows.append(_adf_row(c, "1-farq", diff))
            if order is None:
                order = "I(1)" if diff.pvalue < ALPHA else "aniqlanmadi"
        orders.append([c, order or "aniqlanmadi"])
    notes = [
        "H0: qatorda birlik ildiz bor (nostatsionar). p < 0.05 bo‘lsa H0 rad etiladi — qator statsionar.",
        "Lag soni AIC bo‘yicha tanlandi (eng ko‘pi min(12·(n/100)^¼, (n−1)/4))."
        if p.max_lag is None
        else f"Lag soni qo‘lda berildi: {p.max_lag}.",
        "Model: konstanta." if p.trend == "c" else "Model: konstanta va chiziqli trend.",
    ]
    if n_max < SHORT_SERIES:
        notes.append(
            f"Qator qisqa ({n_max} kuzatuv): ADF testining kuchi past, H0 ni rad etmaslik qator nostatsionar "
            "ekanini isbotlamaydi."
        )
    return AnalysisResult(
        tool="unit_root",
        summary={
            "tests": len(rows),
            "trend": "konstanta" if p.trend == "c" else "konstanta va trend",
            "lag_selection": "AIC" if p.max_lag is None else f"qo‘lda ({p.max_lag})",
            "alpha": ALPHA,
        },
        tables=[
            Table(
                name="adf",
                columns=[
                    "column",
                    "series",
                    "statistic",
                    "p_value",
                    "lags",
                    "n_obs",
                    "crit_1",
                    "crit_5",
                    "crit_10",
                    "conclusion",
                ],
                rows=rows,
            ),
            Table(name="integration_order", columns=["column", "order"], rows=orders),
        ],
        notes=notes,
        n_obs=n_max,
        dropped_rows=dropped_total,
    )


def _granger_rows(arr: np.ndarray, max_lag: int) -> tuple[list[list], bool]:
    """Second column -> first column, F test on the residual sums of squares for each lag 1..max_lag."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = grangercausalitytests(arr, max_lag)
    rank_issue = any("rank" in str(w.message).lower() for w in caught)
    rows = []
    for lag in range(1, max_lag + 1):
        f, pv, df_denom, df_num = res[lag][0]["ssr_ftest"]
        rows.append([lag, clean_float(f), clean_float(pv), int(df_num), int(df_denom)])
    return rows, rank_issue


def _significant(rows: list[list]) -> str:
    lags = [str(r[0]) for r in rows if r[2] is not None and r[2] < ALPHA]
    return ", ".join(lags) if lags else "yo‘q"


def granger_level_unit_roots(
    df: pd.DataFrame, y: str, x: str, time: str | None, max_lag: int
) -> dict[str, float]:
    """ADF p-values (levels) of the series that look non-stationary, for the AI plan check (D4).

    Empty when both look stationary, when the data cannot be tested, or when first differences would be too
    short for the Granger test with `max_lag` — then the plan is left as it is.
    """
    try:
        data, _ = _trim(_ordered(df, [y, x], time))
        if len(data) - 1 < 3 * max_lag + 6:
            return {}
        pvalues = {c: float(_adf(data[c].to_numpy(dtype="float64"), "c", None, c).pvalue) for c in (y, x)}
    except (AnalysisError, KeyError):
        return {}
    return {c: pv for c, pv in pvalues.items() if pv >= ALPHA}


def granger(df: pd.DataFrame, p: GrangerParams) -> AnalysisResult:
    if p.x == p.y:
        raise AnalysisError("x va y turli ustunlar bo‘lishi kerak.")
    data, dropped = _trim(_ordered(df, [p.y, p.x], p.time))
    if p.differences:
        data = data.diff().dropna().reset_index(drop=True)
    n = len(data)
    need = 3 * p.max_lag + 6
    if n < need:
        raise AnalysisError(
            f"{p.max_lag} lag bilan Granger testi uchun kamida {need} kuzatuv kerak (hozir {n})."
        )
    for c in (p.y, p.x):
        if np.ptp(data[c].to_numpy()) == 0:
            raise AnalysisError(f"«{c}» o‘zgarmas qator — test qilib bo‘lmaydi.")
    forward, rank1 = _granger_rows(data[[p.y, p.x]].to_numpy(dtype="float64"), p.max_lag)
    reverse, rank2 = _granger_rows(data[[p.x, p.y]].to_numpy(dtype="float64"), p.max_lag)

    form = "1-farq" if p.differences else "daraja"
    stationarity, nonstationary = [], []
    for c in (p.y, p.x):
        try:
            r = _adf(data[c].to_numpy(dtype="float64"), "c", None, c)
        except AnalysisError:
            stationarity.append([c, form, None, "aniqlanmadi"])
            continue
        verdict = "statsionar" if r.pvalue < ALPHA else "birlik ildiz rad etilmadi"
        stationarity.append([c, form, clean_float(r.pvalue), verdict])
        if r.pvalue >= ALPHA:
            nonstationary.append(f"«{c}» (ADF p = {r.pvalue:.3f})")

    notes = [
        f"H0: «{p.x}» «{p.y}» ning Granger sababi emas (o‘tgan qiymatlari bashoratga yordam bermaydi). "
        "p < 0.05 bo‘lsa H0 rad etiladi.",
        "Granger sababiyat bashorat ma’nosida: bu haqiqiy sabab-oqibatni isbotlamaydi.",
    ]
    if p.max_lag > 1:
        notes.append(
            "Bir nechta lag sinalgan: natijani bitta lag bo‘yicha emas, umumiy manzara bo‘yicha "
            "talqin qiling."
        )
    if nonstationary:
        hint = "" if p.differences else " Birinchi farqlar bilan qayta hisoblang (differences)."
        notes.append(
            f"Test statsionar qatorlarni talab qiladi; statsionar bo‘lmasligi mumkin: "
            f"{', '.join(nonstationary)}.{hint}"
        )
    if n < SHORT_SERIES:
        notes.append(f"Qator qisqa ({n} kuzatuv): natija ishonchliligi past.")
    if rank1 or rank2:
        notes.append("Ogohlantirish: regressiya matritsasi to‘liq rangli emas (qatorlar juda o‘xshash).")
    return AnalysisResult(
        tool="granger",
        summary={
            "cause": p.x,
            "effect": p.y,
            "max_lag": p.max_lag,
            "series": form,
            "n_obs": n,
            "significant_lags": _significant(forward),
            "significant_lags_reverse": _significant(reverse),
            "alpha": ALPHA,
        },
        tables=[
            Table(
                name="granger", columns=["lag", "f_statistic", "p_value", "df_num", "df_denom"], rows=forward
            ),
            Table(
                name="granger_reverse",
                columns=["lag", "f_statistic", "p_value", "df_num", "df_denom"],
                rows=reverse,
            ),
            Table(
                name="stationarity",
                columns=["column", "series", "adf_p_value", "conclusion"],
                rows=stationarity,
            ),
        ],
        notes=notes,
        n_obs=n,
        dropped_rows=dropped,
    )
