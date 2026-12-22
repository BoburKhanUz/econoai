"""Univariate forecasting (statsmodels): ARIMA, ETS, naive baseline, holdout comparison.

ARIMA (B-04): the differencing order d (0 or 1) is chosen by unit root tests — ADF (H0: unit root) and KPSS
(H0: stationary) — and AIC then compares only (p, q) candidates with that d. AIC values of models with
different d are not comparable (the likelihood is of a different series), so the old joint grid over d was
methodologically weak.

Spike 03 finding: a fitted model is not always better than naive, so the naive baseline is always reported.
"""

import itertools
import warnings
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.exponential_smoothing.ets import ETSModel
from statsmodels.tsa.stattools import adfuller, kpss

from app.analysis.diagnostics import diagnostics_table, ljung_box, p_text
from app.analysis.frame import numeric_frame, require_columns
from app.analysis.timeseries import ADF_MIN_OBS, ALPHA, aic_max_lag
from app.analysis.types import AnalysisError, AnalysisResult, Series, Table, clean_float

MIN_OBS = 8
D_TEST_MIN_OBS = ADF_MIN_OBS  # below this the unit root tests are not run and d = 1 (conservative)
D_COLUMNS = ["test", "statistic", "p_value", "lags", "crit_5", "conclusion"]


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


@dataclass(frozen=True)
class DChoice:
    """Differencing order of ARIMA and why it was chosen (shown to the user)."""

    d: int
    rule: str
    rows: list[list] = field(default_factory=list)  # "d_selection" table; empty when the tests were not run
    kpss_p: float | None = None


def d_rule(adf_p: float, kpss_p: float, alpha: float = ALPHA) -> tuple[int, str]:
    """d from the ADF and KPSS p-values (both with a constant, like the d = 0 model).

    d = 0 only when both tests point to stationarity (ADF rejects a unit root and KPSS does not reject
    stationarity). Otherwise d = 1, also when the tests disagree: not differencing a unit-root series gives a
    forecast that reverts to the mean with a falsely narrow interval, while differencing a stationary series
    costs only some efficiency (an MA term can absorb it), so the conservative choice is d = 1.
    """
    adf_stationary, kpss_stationary = adf_p < alpha, kpss_p >= alpha
    if adf_stationary and kpss_stationary:
        return 0, "ADF va KPSS: qator statsionar → d = 0"
    if not adf_stationary and not kpss_stationary:
        return 1, "ADF va KPSS: qator nostatsionar (birlik ildiz) → d = 1"
    if adf_stationary:
        return 1, "testlar zid (ADF: statsionar, KPSS: nostatsionar) → ehtiyotkor tanlov d = 1"
    return 1, "testlar aniq xulosa bermadi (ikkalasi ham H0 ni rad etmadi) → ehtiyotkor tanlov d = 1"


def choose_d(y: np.ndarray) -> DChoice:
    """ADF (H0: unit root) and KPSS (H0: stationary) on the levels, then `d_rule`. Computed by statsmodels."""
    n = len(y)
    if n < D_TEST_MIN_OBS:
        return DChoice(1, f"qator birlik ildiz testlari uchun qisqa ({n} < {D_TEST_MIN_OBS}) → d = 1")
    if np.ptp(y) == 0:
        return DChoice(1, "o‘zgarmas qator — birlik ildiz testlarini hisoblab bo‘lmadi → d = 1")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # KPSS InterpolationWarning: p is bounded to [0.01, 0.1]
            adf = adfuller(y, maxlag=aic_max_lag(n), regression="c", autolag="AIC", result_object=True)
            k_stat, k_p, k_lags, k_crit = kpss(y, regression="c", nlags="auto")
    except (ValueError, np.linalg.LinAlgError):
        return DChoice(1, "birlik ildiz testlarini hisoblab bo‘lmadi → d = 1")
    d, rule = d_rule(float(adf.pvalue), float(k_p))
    rows = [
        [
            "ADF (H0: birlik ildiz)",
            clean_float(adf.statistic),
            clean_float(adf.pvalue),
            int(adf.lags),
            clean_float(adf.critical_values["5%"]),
            "statsionar" if adf.pvalue < ALPHA else "birlik ildiz rad etilmadi",
        ],
        [
            "KPSS (H0: statsionar)",
            clean_float(k_stat),
            clean_float(k_p),
            int(k_lags),
            clean_float(k_crit["5%"]),
            "nostatsionar" if k_p < ALPHA else "statsionarlik rad etilmadi",
        ],
    ]
    return DChoice(d, rule, rows, float(k_p))


def _fit_arima(y: np.ndarray):
    """(result, DChoice): d from the unit root tests, then the lowest AIC among (p, q) with that d."""
    choice = choose_d(y)
    d = choice.d
    best = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for p_, q in itertools.product(range(3), range(3)):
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
    return best, choice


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
    """(mean, lower, upper, description, aic, residuals, ARMA parameter count, DChoice or None) for h steps
    after y; the DChoice is only for ARIMA."""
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
            None,
        )
    if kind == "arima":
        res, choice = _fit_arima(y)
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
            choice,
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
        None,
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
    mean, lower, upper, desc, aic, resid, arma_df, d_choice = _predict(chosen, y, p.horizon, alpha)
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
    summary_d: dict = {}
    d_tables: list[Table] = []
    if d_choice is not None:
        summary_d = {"arima_d": d_choice.d, "d_rule": d_choice.rule}
        notes.append(
            "ARIMA farqlash tartibi d birlik ildiz testlari bilan tanlandi: ADF (H0: birlik ildiz) va KPSS "
            f"(H0: statsionar), ikkalasi ham konstanta bilan, α = {ALPHA}. d = 0 faqat ikkala test ham "
            "statsionarlikni ko‘rsatsa tanlanadi; testlar zid bo‘lsa ham d = 1 (birlik ildizli qatorni "
            "farqlamaslik prognozni o‘rtachaga qaytaradi va ishonch oralig‘ini noto‘g‘ri toraytiradi). "
            "AIC faqat shu d dagi (p, q) modellar orasida solishtirildi."
        )
        if d_choice.rows:
            d_tables = [Table(name="d_selection", columns=D_COLUMNS, rows=d_choice.rows)]
        if d_choice.kpss_p is not None and not 0.01 < d_choice.kpss_p < 0.1:
            notes.append(
                "KPSS p-qiymati statsmodels jadvalidan olinadi va 0.01–0.1 oralig‘i bilan chegaralangan: "
                "0.01 «0.01 yoki undan kichik», 0.1 «0.1 yoki undan katta» degani."
            )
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
            **summary_d,
        },
        tables=[
            Table(name="forecast", columns=["period", "forecast", "lower", "upper"], rows=rows),
            comparison,
            *d_tables,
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
