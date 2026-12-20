"""Univariate forecasting (statsmodels): ARIMA (small AIC grid), ETS, naive baseline, holdout comparison.

Spike 03 finding: a fitted model is not always better than naive, so the naive baseline is always reported.
"""

import itertools
import warnings
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.exponential_smoothing.ets import ETSModel

from app.analysis.diagnostics import diagnostics_table, ljung_box, p_text
from app.analysis.frame import numeric_frame, require_columns
from app.analysis.types import AnalysisError, AnalysisResult, Series, Table, clean_float

MIN_OBS = 8


class ForecastParams(BaseModel):
    value: str
    time: str | None = Field(default=None, description="time column; empty = row order")
    horizon: int = Field(default=5, ge=1, le=36)
    method: Literal["auto", "arima", "ets", "naive"] = "auto"
    confidence: float = Field(default=0.95, ge=0.5, le=0.99)


def _series(df: pd.DataFrame, p: ForecastParams) -> tuple[np.ndarray, list, int]:
    y = numeric_frame(df, [p.value])[p.value]
    if p.time:
        require_columns(df, [p.time])
        frame = pd.DataFrame({"t": df[p.time], "y": y}).dropna(subset=["t"])
        if frame["t"].duplicated().any():
            raise AnalysisError(
                "Vaqt ustunida takroriy qiymatlar bor. Prognoz uchun har davrda bitta qiymat bo‘lishi kerak."
            )
        frame = frame.sort_values("t")
    else:
        frame = pd.DataFrame({"t": range(1, len(y) + 1), "y": y})
    dropped = int(frame["y"].isna().sum())
    # interior gaps would shift periods; only leading/trailing gaps may be dropped
    valid = frame["y"].notna().to_numpy()
    if valid.any():
        first, last = valid.argmax(), len(valid) - valid[::-1].argmax()
        if not valid[first:last].all():
            raise AnalysisError(
                "Qator o‘rtasida bo‘sh qiymatlar bor. Avval ularni to‘ldiring yoki davrni qisqartiring."
            )
        frame = frame.iloc[first:last]
    if len(frame) < MIN_OBS:
        raise AnalysisError(f"Prognoz uchun kamida {MIN_OBS} ta kuzatuv kerak (hozir {len(frame)}).")
    return frame["y"].to_numpy(dtype="float64"), list(frame["t"]), dropped


def future_labels(t: list, h: int) -> list:
    s = pd.Series(t)
    if pd.api.types.is_datetime64_any_dtype(s):
        with pd.option_context("future.infer_freq_returns_offset", True):
            freq = pd.infer_freq(pd.DatetimeIndex(s))
        if freq:
            return [d.date().isoformat() for d in pd.date_range(s.iloc[-1], periods=h + 1, freq=freq)[1:]]
    elif pd.api.types.is_numeric_dtype(s):
        steps = np.diff(s.to_numpy(dtype="float64"))
        if (
            len(steps)
            and np.allclose(steps, steps[0])
            and float(s.iloc[-1]).is_integer()
            and float(steps[0]).is_integer()
        ):
            last, step = int(s.iloc[-1]), int(steps[0])
            return [last + step * (k + 1) for k in range(h)]
    return [f"+{k + 1}" for k in range(h)]


def _labels(t: list) -> list:
    return [
        v.date().isoformat()
        if isinstance(v, pd.Timestamp)
        else (int(v) if isinstance(v, float) and v.is_integer() else v)
        for v in t
    ]


def _fit_arima(y: np.ndarray):
    best = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for p_, d, q in itertools.product(range(3), range(2), range(3)):
            if p_ + q > 3:
                continue
            try:
                res = ARIMA(y, order=(p_, d, q), trend="c" if d == 0 else "t").fit()
            except (ValueError, np.linalg.LinAlgError):
                continue
            if np.isfinite(res.aic) and (best is None or res.aic < best.aic):
                best = res
    if best is None:
        raise AnalysisError("ARIMA modelini baholab bo‘lmadi.")
    return best


def _fit_ets(y: np.ndarray):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for kw in ({"trend": "add", "damped_trend": True}, {"trend": None}):
            try:
                return ETSModel(pd.Series(y), error="add", **kw).fit(disp=False)
            except (ValueError, np.linalg.LinAlgError):
                continue
    raise AnalysisError("ETS modelini baholab bo‘lmadi.")


def naive_sigma(y: np.ndarray) -> float:
    """Residual standard deviation of the naive method, residuals e_t = y_t − y_{t−1}.

    sqrt(Σe²/(T−1)) — not demeaned (Hyndman & Athanasopoulos, FPP3 §5.5); equals the ML σ of a random walk
    (ARIMA(0,1,0) without drift). `np.std(np.diff(y))` removed the mean step, so a trending series got a band
    that was too narrow.
    """
    d = np.diff(y)
    return float(np.sqrt(np.mean(d**2))) if len(d) else 0.0


def _predict(kind: str, y: np.ndarray, h: int, alpha: float):
    """(mean, lower, upper, description, aic, residuals, ARMA parameter count) for h steps after y."""
    if kind == "naive":
        sigma = naive_sigma(y)
        from scipy import stats

        z = float(stats.norm.ppf(1 - alpha / 2))
        steps = np.arange(1, h + 1)
        mean = np.full(h, y[-1])
        return (
            mean,
            mean - z * sigma * np.sqrt(steps),
            mean + z * sigma * np.sqrt(steps),
            "Naive (oxirgi qiymat)",
            None,
            np.diff(y),
            0,
        )
    if kind == "arima":
        res = _fit_arima(y)
        fc = res.get_forecast(h)
        ci = fc.conf_int(alpha=alpha)
        p_, _, q = res.model.order
        resid = np.asarray(res.resid)[res.loglikelihood_burn :]  # diffuse start of an integrated model
        return (
            fc.predicted_mean,
            ci[:, 0],
            ci[:, 1],
            f"ARIMA{res.model.order}",
            float(res.aic),
            resid,
            p_ + q,
        )
    res = _fit_ets(y)
    n = len(y)
    frame = res.get_prediction(start=n, end=n + h - 1).summary_frame(alpha=alpha)
    trend = "damped trend" if res.model.damped_trend else ("trend" if res.model.trend else "trendsiz")
    return (
        frame["mean"].to_numpy(),
        frame["pi_lower"].to_numpy(),
        frame["pi_upper"].to_numpy(),
        f"ETS ({trend})",
        float(res.aic),
        np.asarray(res.resid),
        0,
    )


def accuracy(pred: np.ndarray, actual: np.ndarray) -> tuple[float, float, float | None]:
    """Hold-out MAE, RMSE and MAPE (%); MAPE is undefined (None) when an actual value is 0."""
    e = np.asarray(pred, dtype="float64") - actual
    mae = float(np.mean(np.abs(e)))
    rmse = float(np.sqrt(np.mean(e**2)))
    mape = float(np.mean(np.abs(e / actual)) * 100) if np.all(actual != 0) else None
    return mae, rmse, mape


def forecast(df: pd.DataFrame, p: ForecastParams) -> AnalysisResult:
    y, t, dropped = _series(df, p)
    alpha = 1 - p.confidence
    n = len(y)
    test_n = max(1, min(p.horizon, n // 5))
    train, test = y[:-test_n], y[-test_n:]
    candidates = ["arima", "ets"] if p.method == "auto" else ([p.method] if p.method != "naive" else [])
    mae: dict[str, float] = {}
    scores = {"naive": accuracy(np.full(test_n, train[-1]), test)}
    naive_mae = scores["naive"][0]
    for k in candidates:
        try:
            m, *_ = _predict(k, train, test_n, alpha)
            scores[k] = accuracy(np.asarray(m), test)
            mae[k] = scores[k][0]
        except AnalysisError:
            if p.method != "auto":
                raise
    if p.method == "naive":
        chosen = "naive"
    elif p.method == "auto":
        if not mae:
            raise AnalysisError("Hech bir modelni baholab bo‘lmadi.")
        chosen = min(mae, key=mae.get)
    else:
        chosen = p.method
    mean, lower, upper, desc, aic, resid, arma_df = _predict(chosen, y, p.horizon, alpha)
    labels = future_labels(t, p.horizon)
    rows = [
        [lab, clean_float(m), clean_float(lo), clean_float(hi)]
        for lab, m, lo, hi in zip(labels, mean, lower, upper, strict=True)
    ]
    comparison = Table(
        name="holdout",
        columns=["model", "mae", "rmse", "mape_pct"],
        rows=[[k, *[clean_float(v) for v in sc]] for k, sc in scores.items()],
    )
    lb = ljung_box(resid, arma_df)
    diag = diagnostics_table([lb])
    notes = [
        f"Modellar oxirgi {test_n} ta kuzatuvda (holdout) solishtirildi; "
        "yakuniy model butun qatorda qayta baholandi.",
        f"Ishonch oralig‘i: {round(p.confidence * 100)}%.",
    ]
    chosen_mae = mae.get(chosen, naive_mae)
    better = chosen != "naive" and chosen_mae < naive_mae
    if chosen != "naive" and not better:
        notes.append("Diqqat: tanlangan model holdoutda naive prognozdan yaxshi emas.")
    if scores["naive"][2] is None:
        notes.append("Holdoutda nol qiymat bor: MAPE aniqlanmagan.")
    if lb is not None:
        notes.append(
            f"Yakuniy model qoldiqlari Ljung–Box testi bilan tekshirildi (lag {lb[2] + arma_df})."
            + (
                f" p = {p_text(lb[3])} < 0.05: qoldiqlarda avtokorrelyatsiya qolgan — model qatordagi "
                "dinamikani to‘liq qamramagan, ishonch oralig‘i ishonchsiz bo‘lishi mumkin."
                if lb[3] < 0.05
                else ""
            )
        )
    if n < 20:
        notes.append(f"Qator qisqa ({n} kuzatuv); prognoz noaniqligi yuqori.")
    return AnalysisResult(
        tool="forecast",
        summary={
            "model": desc,
            "horizon": p.horizon,
            "n_obs": n,
            "holdout": test_n,
            "mae_model": clean_float(chosen_mae),
            "mae_naive": clean_float(naive_mae),
            "better_than_naive": better,
            "aic": clean_float(aic),
            "confidence": p.confidence,
        },
        tables=[
            Table(name="forecast", columns=["period", "forecast", "lower", "upper"], rows=rows),
            comparison,
            *([diag] if diag is not None else []),
        ],
        series=[
            Series(name="history", x=_labels(t), y=[clean_float(v) for v in y]),
            Series(
                name="forecast",
                x=labels,
                y=[clean_float(v) for v in mean],
                lower=[clean_float(v) for v in lower],
                upper=[clean_float(v) for v in upper],
            ),
        ],
        notes=notes,
        n_obs=n,
        dropped_rows=dropped,
    )
