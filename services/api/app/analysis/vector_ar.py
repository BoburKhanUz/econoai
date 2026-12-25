"""Multivariate time series (statsmodels): VAR, orthogonalized impulse responses, forecast error variance
decomposition (FEVD), the Johansen test and the Engle–Granger two-step test.

Computed, never generated (rule 10): coefficients, standard errors, information criteria, roots, impulse
responses with their asymptotic standard errors, variance shares, the Johansen statistics with critical values
and the Engle–Granger statistic with its p-value and critical values all come from statsmodels
(`VAR.select_order`, `VAR.fit`, `VARResults.irf`, `VARResults.fevd`, `coint_johansen`, `coint`,
`adfuller`). The only arithmetic done here is presentation: companion eigenvalues as 1/root, a normal-quantile
band around a statsmodels standard error, and a cointegrating vector divided by its first element.

Choices (documented for the user in docs/user-guide/var-irf-kointegratsiya.md):
- Rows are ordered by the time column and must have one value per period (as for ADF/Granger).
- The VAR always has a constant. The lag order is chosen by AIC (or BIC) over 1…max_lag on a common sample;
  the search is capped by the sample size (`var_max_lag`). The chosen model is then fitted on all rows.
- Non-stationary levels (D4, as for Granger): the tool itself only warns, with an ADF table; the AI planner
  switches a VAR/IRF plan on non-stationary levels to first differences (`assistant.adjust_plan`). A VECM is
  not offered: the Johansen test tells the user whether differencing throws away a long-run relationship.
- Impulse responses are orthogonalized with the Cholesky factor of the residual covariance, so they depend on
  the order of the columns; the band is the asymptotic (delta method) one from statsmodels.
- Johansen: `det_order` −1 (no deterministic terms) or 0 (unrestricted constant: linear trends in the levels,
  none in the cointegrating relation); the VECM uses lags − 1 ≥ 1 lagged differences; the rank is read
  sequentially from r = 0 at 5%. Two statsmodels 0.15 behaviours are avoided on purpose (both found by the
  golden test against the textbook reduced-rank regression, tests/unit/test_analysis_golden.py):
  `coint_johansen(..., k_ar_diff=0)` regresses on x_t instead of x_{t-1}, so at least one lagged difference
  (lags ≥ 2) is used; and `det_order=1` detrends the data instead of restricting the trend to the
  cointegrating relation (statistics ~10% off on the Danish data), so the trend variant is not offered.
- FEVD uses the same Cholesky ordering as the impulse responses (the order of the columns); horizon h is the
  h-step-ahead forecast error (h = 1 is the impact period, step 0 of the IRF).
- Engle–Granger (exactly two series): OLS of y on x (with a constant, or constant and trend), then an ADF test
  without deterministic terms on the residuals (`statsmodels.tsa.stattools.coint`, the same as Stata
  `egranger`). The test depends on which series is the dependent one, so both directions are reported; the
  verdict uses the MacKinnon p-value (the finite-sample critical values are shown next to it).
"""

import warnings
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy.stats import norm
from statsmodels.regression.linear_model import OLS
from statsmodels.tsa.api import VAR
from statsmodels.tsa.stattools import adfuller, coint
from statsmodels.tsa.tsatools import add_trend
from statsmodels.tsa.vector_ar.vecm import coint_johansen

from app.analysis.timeseries import ALPHA, SHORT_SERIES, _adf, _ordered, _trim, aic_max_lag
from app.analysis.types import AnalysisError, AnalysisResult, Series, Table, clean_float

VAR_MIN_DF = 10  # residual degrees of freedom each VAR equation keeps at the largest lag searched
VAR_OBS_PER_PARAM = 3  # observations per coefficient of one equation at the largest lag searched
MAX_LAG = 12
IRF_LEVEL = 0.95
EG_MIN_OBS = 20  # Engle–Granger: two series, a cointegrating regression and an ADF regression on residuals
JOHANSEN_MIN_LAGS = 2  # VAR lags in levels, i.e. at least one lagged difference in the VECM (see above)
DET_ORDER_UZ = {-1: "deterministik qismsiz", 0: "konstanta"}
DET_ORDER_NOTE = {
    -1: "Deterministik qism yo‘q (qatorlar o‘rtachasi nolga yaqin bo‘lgandagina mos).",
    0: "Deterministik qism: cheklanmagan konstanta — darajalarda chiziqli trend bo‘lishi mumkin, "
    "kointegratsiya munosabatida trend yo‘q.",
}


class VarParams(BaseModel):
    columns: list[str] = Field(min_length=2, max_length=6, description="time series modelled jointly")
    time: str | None = Field(default=None, description="time column; empty = row order")
    lags: int | None = Field(default=None, ge=1, le=MAX_LAG, description="lag order; empty = by criterion")
    max_lag: int | None = Field(
        default=None, ge=1, le=MAX_LAG, description="largest lag the criterion tries; empty = by sample size"
    )
    criterion: Literal["aic", "bic"] = Field(default="aic", description="information criterion for the lag")
    differences: bool = Field(default=False, description="model first differences (non-stationary series)")


class IrfParams(VarParams):
    horizon: int = Field(default=10, ge=1, le=40, description="periods after the shock")
    impulse: str | None = Field(default=None, description="shocked series; empty = every series")
    response: str | None = Field(default=None, description="responding series; empty = every series")


class FevdParams(VarParams):
    horizon: int = Field(default=10, ge=1, le=40, description="forecast horizons 1…horizon")


class CointegrationParams(BaseModel):
    columns: list[str] = Field(min_length=2, max_length=6, description="level series (usually I(1))")
    time: str | None = Field(default=None, description="time column; empty = row order")
    det_order: Literal[-1, 0] = Field(default=0, description="-1 no deterministic terms, 0 constant")
    lags: int | None = Field(
        default=None,
        ge=JOHANSEN_MIN_LAGS,
        le=MAX_LAG,
        description="VAR lag order in levels (VECM: lags-1); empty = AIC",
    )


class EngleGrangerParams(BaseModel):
    y: str = Field(description="dependent series of the cointegrating regression (level, usually I(1))")
    x: str = Field(description="second series (level, usually I(1))")
    time: str | None = Field(default=None, description="time column; empty = row order")
    trend: Literal["c", "ct"] = Field(
        default="c", description="c = constant, ct = constant + linear trend in the cointegrating regression"
    )
    lags: int | None = Field(
        default=None, ge=0, le=MAX_LAG, description="lagged differences in the residual ADF test; empty = AIC"
    )


def var_max_lag(n: int, k: int) -> int:
    """Largest lag the criterion may try for k series of n observations: the ADF bound (Schwert's
    12·(n/100)^¼, at most (n−1)/4), at most 12, and on the common sample every equation keeps VAR_MIN_DF
    residual degrees of freedom, (n − p) − (k·p + 1) ≥ VAR_MIN_DF, and at least VAR_OBS_PER_PARAM
    observations per coefficient, (n − p) ≥ VAR_OBS_PER_PARAM·(k·p + 1). Without the last bound AIC picked
    8 lags of 4 series on 55 quarters (Danish money demand data) and the Johansen rank became meaningless."""
    return max(
        0,
        min(
            MAX_LAG,
            aic_max_lag(n),
            (n - 1 - VAR_MIN_DF) // (k + 1),
            (n - VAR_OBS_PER_PARAM) // (VAR_OBS_PER_PARAM * k + 1),
        ),
    )


def var_min_obs(k: int) -> int:
    n = 1
    while var_max_lag(n, k) < 1:
        n += 1
    return n


def _series(df: pd.DataFrame, cols: list[str], time: str | None, differences: bool):
    cols = list(dict.fromkeys(cols))
    if len(cols) < 2:
        raise AnalysisError("Kamida 2 ta turli qator kerak.")
    data, dropped = _trim(_ordered(df, cols, time))
    if differences:
        data = data.diff().dropna().reset_index(drop=True)
    for c in cols:
        if np.ptp(data[c].to_numpy()) == 0:
            raise AnalysisError(f"«{c}» o‘zgarmas qator — model tuzib bo‘lmaydi.")
    return cols, data, dropped


def _lag_cap(n: int, k: int, max_lag: int | None, what: str) -> int:
    cap = var_max_lag(n, k)
    if cap < 1:
        raise AnalysisError(
            f"{what} uchun qator juda qisqa: {k} ta qator bilan kamida {var_min_obs(k)} kuzatuv kerak "
            f"(hozir {n})."
        )
    return min(cap, max_lag) if max_lag else cap


def _stationarity_rows(data: pd.DataFrame, cols: list[str], form: str) -> tuple[list[list], list[str]]:
    rows, flagged = [], []
    for c in cols:
        try:
            r = _adf(data[c].to_numpy(dtype="float64"), "c", None, c)
        except AnalysisError:
            rows.append([c, form, None, "aniqlanmadi"])
            continue
        verdict = "statsionar" if r.pvalue < ALPHA else "birlik ildiz rad etilmadi"
        rows.append([c, form, clean_float(r.pvalue), verdict])
        if r.pvalue >= ALPHA:
            flagged.append(f"«{c}» (ADF p = {r.pvalue:.3f})")
    return rows, flagged


def level_unit_roots(
    df: pd.DataFrame, cols: list[str], time: str | None, lags: int | None
) -> dict[str, float]:
    """ADF p-values (levels) of the series that look non-stationary, for the AI plan check (D4 for VAR/IRF).

    Empty when all look stationary, when the data cannot be tested, or when first differences would be too
    short for a VAR (with the planned fixed lag, if any) — then the plan is left as it is.
    """
    try:
        cols = list(dict.fromkeys(cols))
        data, _ = _trim(_ordered(df, cols, time))
        cap = var_max_lag(len(data) - 1, len(cols))
        if cap < max(1, lags or 1):
            return {}
        pvalues = {c: float(_adf(data[c].to_numpy(dtype="float64"), "c", None, c).pvalue) for c in cols}
    except (AnalysisError, KeyError):
        return {}
    return {c: pv for c, pv in pvalues.items() if pv >= ALPHA}


def _select_order(data: pd.DataFrame, cap: int):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return VAR(data).select_order(maxlags=cap, trend="c")


def _lag_table(sel, cap: int) -> Table:
    chosen = {name: int(sel.selected_orders[name]) for name in ("aic", "bic", "hqic")}
    rows = []
    for lag in range(cap + 1):
        marks = [name.upper() for name, p in chosen.items() if p == lag]
        rows.append(
            [
                lag,
                clean_float(sel.ics["aic"][lag]),
                clean_float(sel.ics["bic"][lag]),
                clean_float(sel.ics["hqic"][lag]),
                ", ".join(marks),
            ]
        )
    return Table(name="lag_selection", columns=["lag", "aic", "bic", "hqic", "chosen_by"], rows=rows)


def _choose_lag(sel, criterion: str, what: str) -> tuple[int, list[str]]:
    p = int(sel.selected_orders[criterion])
    if p >= 1:
        return p, []
    return 1, [
        f"{criterion.upper()} 0 lagni tanladi (qatorlarning o‘tgan qiymatlari bashoratni yaxshilamaydi); "
        f"{what} uchun kamida 1 lag olindi."
    ]


@dataclass
class _Fitted:
    cols: list[str]
    data: pd.DataFrame
    res: object
    lags: int
    cap: int
    form: str
    dropped: int
    lag_table: Table
    stationarity: Table
    eig: np.ndarray  # companion matrix eigenvalues, largest modulus first
    stable: bool
    notes: list[str] = field(default_factory=list)


def _fit(df: pd.DataFrame, p: VarParams) -> _Fitted:
    cols, data, dropped = _series(df, p.columns, p.time, p.differences)
    n, k = len(data), len(cols)
    cap = _lag_cap(n, k, p.max_lag, "VAR modeli")
    if p.lags is not None and p.lags > var_max_lag(n, k):
        raise AnalysisError(
            f"{p.lags} lag bilan VAR uchun qator qisqa: {n} kuzatuv va {k} ta qatorda eng ko‘pi "
            f"{var_max_lag(n, k)} lag mumkin."
        )
    sel = _select_order(data, cap)
    notes: list[str] = []
    if p.lags is None:
        lags, extra = _choose_lag(sel, p.criterion, "VAR")
        notes.append(
            f"Lag soni {p.criterion.upper()} bo‘yicha tanlandi (1…{cap} oralig‘ida, umumiy tanlanmada); "
            "jadvalda AIC, BIC va HQIC qiymatlari."
        )
        notes += extra
    else:
        lags = p.lags
        notes.append(f"Lag soni qo‘lda berildi: {lags}. Jadvaldagi mezonlar solishtirish uchun.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = VAR(data).fit(lags, trend="c")
    eig = 1.0 / np.asarray(res.roots, dtype=complex)
    eig = eig[np.argsort(-np.abs(eig), kind="stable")]
    stable = bool(res.is_stable())
    form = "1-farq" if p.differences else "daraja"
    rows, flagged = _stationarity_rows(data, cols, form)
    if flagged:
        hint = "" if p.differences else " Birinchi farqlar bilan qayta hisoblang (differences)."
        notes.append(
            "VAR statsionar qatorlarni talab qiladi; statsionar bo‘lmasligi mumkin: "
            f"{', '.join(flagged)}.{hint}"
        )
    if p.differences:
        notes.append(
            "Qatorlar 1-farqlarda modellashtirildi. Agar ular kointegratsiyalangan bo‘lsa, farqlardagi VAR "
            "uzoq muddatli bog‘liqlikni hisobga olmaydi — Johansen testini (kointegratsiya) ko‘ring; VECM "
            "bu versiyada yo‘q."
        )
    if n < SHORT_SERIES:
        notes.append(f"Qator qisqa ({n} kuzatuv): VAR baholari va testlar ishonchliligi past.")
    return _Fitted(
        cols=cols,
        data=data,
        res=res,
        lags=lags,
        cap=cap,
        form=form,
        dropped=dropped,
        lag_table=_lag_table(sel, cap),
        stationarity=Table(
            name="stationarity", columns=["column", "series", "adf_p_value", "conclusion"], rows=rows
        ),
        eig=eig,
        stable=stable,
        notes=notes,
    )


def _stability_note(f: _Fitted) -> str:
    m = float(np.abs(f.eig[0]))
    if f.stable:
        return (
            f"Barqarorlik: xarakteristik ildizlarning barchasi modul bo‘yicha 1 dan kichik (eng kattasi "
            f"{m:.4f}) — VAR barqaror."
        )
    return (
        f"VAR barqaror emas: modul bo‘yicha eng katta ildiz {m:.4f} (1 dan kichik bo‘lishi kerak). Impuls "
        "javoblari va prognozlar ishonchsiz; birinchi farqlar bilan hisoblang yoki kointegratsiyani "
        "tekshiring."
    )


def _summary(f: _Fitted, p: VarParams) -> dict:
    return {
        "lags": f.lags,
        "lag_selection": p.criterion.upper() if p.lags is None else f"qo‘lda ({p.lags})",
        "max_lag_tested": f.cap,
        "series": f.form,
        "equations": len(f.cols),
        "n_obs": int(f.res.nobs),
        "stability": "barqaror" if f.stable else "barqaror emas",
        "max_modulus": clean_float(np.abs(f.eig[0])),
    }


def _term(name: str, cols: list[str], lags: int) -> str:
    """statsmodels names lagged regressors «L1.x»; shown as «x(t-1)» (the order is const, then lag by lag)."""
    if name == "const":
        return "const"
    for i in range(1, lags + 1):
        for c in cols:
            if name == f"L{i}.{c}":
                return f"{c}(t-{i})"
    return name


def var(df: pd.DataFrame, p: VarParams) -> AnalysisResult:
    f = _fit(df, p)
    res = f.res
    coef_rows = []
    for eq in f.cols:
        for name in res.params.index:
            coef_rows.append(
                [
                    eq,
                    _term(str(name), f.cols, f.lags),
                    clean_float(res.params.loc[name, eq]),
                    clean_float(res.stderr.loc[name, eq]),
                    clean_float(res.tvalues.loc[name, eq]),
                    clean_float(res.pvalues.loc[name, eq]),
                ]
            )
    root_rows = [
        [i + 1, clean_float(z.real), clean_float(z.imag), clean_float(abs(z))] for i, z in enumerate(f.eig)
    ]
    notes = [
        f"VAR({f.lags}): har bir tenglamada qator o‘zining va boshqa qatorlarning {f.lags} ta o‘tgan "
        "qiymatiga konstanta bilan regressiya qilinadi (OLS, statsmodels).",
        "Koeffitsientlar t-test bilan baholangan: p < 0.05 bo‘lsa 5% darajada ahamiyatli. Alohida "
        "koeffitsientni talqin qilish qiyin — dinamik ta’sirni impuls javoblari (irf) bilan ko‘ring.",
        _stability_note(f),
        *f.notes,
    ]
    summary = _summary(f, p)
    summary.update(aic=clean_float(res.aic), bic=clean_float(res.bic), alpha=ALPHA)
    return AnalysisResult(
        tool="var",
        summary=summary,
        tables=[
            f.lag_table,
            Table(
                name="var_coefficients",
                columns=["equation", "term", "coef", "std_err", "t", "p_value"],
                rows=coef_rows,
            ),
            Table(name="var_stability", columns=["root", "real", "imag", "modulus"], rows=root_rows),
            f.stationarity,
        ],
        notes=notes,
        n_obs=int(res.nobs),
        dropped_rows=f.dropped,
    )


def _significant_steps(lower: np.ndarray, upper: np.ndarray, se: np.ndarray) -> str:
    """Steps whose band excludes zero (a response fixed at 0 by the Cholesky order has se = 0: never)."""
    steps = [str(h) for h in range(len(lower)) if se[h] > 0 and (lower[h] > 0 or upper[h] < 0)]
    return ", ".join(steps) if steps else "yo‘q"


def irf(df: pd.DataFrame, p: IrfParams) -> AnalysisResult:
    for name in (p.impulse, p.response):
        if name is not None and name not in p.columns:
            raise AnalysisError(f"«{name}» tanlangan qatorlar orasida yo‘q: {', '.join(p.columns)}.")
    f = _fit(df, p)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ir = f.res.irf(p.horizon)
        values = np.asarray(ir.orth_irfs)  # [step, response, impulse]
        se = np.asarray(ir.stderr(orth=True))
    z = float(norm.ppf(0.5 + IRF_LEVEL / 2))
    impulses = [p.impulse] if p.impulse else f.cols
    responses = [p.response] if p.response else f.cols
    rows, summary_rows, series = [], [], []
    for imp in impulses:
        j = f.cols.index(imp)
        for resp in responses:
            i = f.cols.index(resp)
            v, s = values[:, i, j], se[:, i, j]
            lo, hi = v - z * s, v + z * s
            for h in range(p.horizon + 1):
                rows.append(
                    [
                        imp,
                        resp,
                        h,
                        clean_float(v[h]),
                        clean_float(s[h]),
                        clean_float(lo[h]),
                        clean_float(hi[h]),
                    ]
                )
            peak = int(np.argmax(np.abs(v)))
            summary_rows.append(
                [imp, resp, clean_float(v[0]), clean_float(v[peak]), peak, _significant_steps(lo, hi, s)]
            )
            series.append(
                Series(
                    name=f"{imp} → {resp}",
                    x=list(range(p.horizon + 1)),
                    y=[clean_float(x) for x in v],
                    lower=[clean_float(x) for x in lo],
                    upper=[clean_float(x) for x in hi],
                )
            )
    ordering = " → ".join(f.cols)
    notes = [
        f"Ortogonallashtirilgan impuls javoblari VAR({f.lags}) asosida: zarba — qator qoldig‘ining bitta "
        "standart og‘ishi; javob shu qator birligida.",
        f"Cholesky tartibi: {ordering}. Natija ustunlar tartibiga bog‘liq: birinchi qator zarbasi "
        "boshqalarga o‘sha davrning o‘zida ta’sir qila oladi, oxirgisiniki esa faqat keyingi davrlardan.",
        f"Ishonch oralig‘i {round(IRF_LEVEL * 100)}% asimptotik (statsmodels, delta usuli). Oraliq 0 ni o‘z "
        "ichiga olmagan qadamlar «ahamiyatli qadamlar» ustunida.",
        _stability_note(f),
        *f.notes,
    ]
    if f.form == "1-farq":
        notes.append("Javoblar 1-farqlar uchun: daraja bo‘yicha jamlangan ta’sir emas.")
    summary = _summary(f, p)
    summary.update(horizon=p.horizon, ordering=ordering, confidence=IRF_LEVEL)
    return AnalysisResult(
        tool="irf",
        summary=summary,
        tables=[
            Table(
                name="irf_summary",
                columns=["impulse", "response", "impact", "peak", "peak_step", "significant_steps"],
                rows=summary_rows,
            ),
            Table(
                name="irf",
                columns=["impulse", "response", "step", "value", "std_err", "lower", "upper"],
                rows=rows,
            ),
            f.lag_table,
            f.stationarity,
        ],
        series=series,
        notes=notes,
        n_obs=int(f.res.nobs),
        dropped_rows=f.dropped,
    )


def fevd(df: pd.DataFrame, p: FevdParams) -> AnalysisResult:
    """Share of the h-step forecast error variance of each series due to each orthogonalized shock."""
    f = _fit(df, p)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        decomp = np.asarray(f.res.fevd(p.horizon).decomp)  # [response, horizon - 1, shock]
    horizons = list(range(1, p.horizon + 1))
    rows, summary_rows, series = [], [], []
    for i, resp in enumerate(f.cols):
        for h in horizons:
            for j, imp in enumerate(f.cols):
                rows.append([resp, h, imp, clean_float(decomp[i, h - 1, j])])
        for j, imp in enumerate(f.cols):
            share = decomp[i, :, j]
            summary_rows.append([resp, imp, clean_float(share[0]), clean_float(share[-1])])
            series.append(Series(name=f"{imp} → {resp}", x=horizons, y=[clean_float(v) for v in share]))
    ordering = " → ".join(f.cols)
    notes = [
        f"Prognoz xatosi dispersiyasining dekompozitsiyasi (FEVD) VAR({f.lags}) asosida: har bir "
        "qatorning h davr oldingi prognoz xatosi dispersiyasining qancha ulushi har bir qatorning "
        "ortogonallashtirilgan zarbasiga to‘g‘ri kelishi. Har bir javob qatori va davr uchun ulushlar "
        "yig‘indisi 1 ga teng.",
        f"Cholesky tartibi: {ordering}. Natija ustunlar tartibiga bog‘liq: birinchi qatorning 1-davrdagi "
        "prognoz xatosi to‘liq o‘z zarbasiga to‘g‘ri keladi; tartibni o‘zgartirsangiz ulushlar o‘zgaradi.",
        f"1-davr — zarba davri (IRF ning 0-qadami); oxirgi davr {p.horizon}. Ulushlar uchun ishonch oralig‘i "
        "hisoblanmaydi.",
        _stability_note(f),
        *f.notes,
    ]
    if f.form == "1-farq":
        notes.append("Dekompozitsiya 1-farqlar prognoz xatosi uchun, darajalar uchun emas.")
    summary = _summary(f, p)
    summary.update(horizon=p.horizon, ordering=ordering)
    return AnalysisResult(
        tool="fevd",
        summary=summary,
        tables=[
            Table(
                name="fevd_summary",
                columns=["response", "impulse", "share_first", "share_last"],
                rows=summary_rows,
            ),
            Table(name="fevd", columns=["response", "horizon", "impulse", "share"], rows=rows),
            f.lag_table,
            f.stationarity,
        ],
        series=series,
        notes=notes,
        n_obs=int(f.res.nobs),
        dropped_rows=f.dropped,
    )


def _rank(stats: np.ndarray, crit5: np.ndarray) -> int:
    """First r whose H0 is not rejected at 5% (sequential testing from r = 0)."""
    for r, (s, c) in enumerate(zip(stats, crit5, strict=True)):
        if s <= c:
            return r
    return len(stats)


def _johansen_rows(stats, crit, eig, h0: str) -> list[list]:
    rows = []
    for r in range(len(stats)):
        rejected = stats[r] > crit[r, 1]
        rows.append(
            [
                h0.format(r=r),
                clean_float(eig[r]),
                clean_float(stats[r]),
                clean_float(crit[r, 0]),
                clean_float(crit[r, 1]),
                clean_float(crit[r, 2]),
                "H0 rad etildi" if rejected else "H0 rad etilmadi",
            ]
        )
    return rows


def _integration_rows(data: pd.DataFrame, cols: list[str]) -> tuple[list[list], list[str], list[str]]:
    """ADF (constant, AIC lag) of levels and first differences: table rows, series that look stationary in
    levels, and series that still look non-stationary after differencing (I(2)?). Cointegration tests
    (Johansen, Engle–Granger) assume I(1) series."""
    rows, stationary_levels, i2 = [], [], []
    diff_data = data.diff().dropna().reset_index(drop=True)
    for c in cols:
        for form, frame in (("daraja", data), ("1-farq", diff_data)):
            try:
                r = _adf(frame[c].to_numpy(dtype="float64"), "c", None, c)
            except AnalysisError:
                rows.append([c, form, None, "aniqlanmadi"])
                continue
            stationary = r.pvalue < ALPHA
            rows.append(
                [c, form, clean_float(r.pvalue), "statsionar" if stationary else "birlik ildiz rad etilmadi"]
            )
            if form == "daraja" and stationary:
                stationary_levels.append(f"«{c}» (ADF p = {r.pvalue:.3f})")
            if form == "1-farq" and not stationary:
                i2.append(f"«{c}» (ADF p = {r.pvalue:.3f})")
    return rows, stationary_levels, i2


def _i2_note(i2: list[str], test: str) -> str:
    return (
        "1-farqda ham statsionar bo‘lmasligi mumkin (I(2)?): "
        + ", ".join(i2)
        + f". {test} testi I(1) qatorlarni nazarda tutadi."
    )


def cointegration(df: pd.DataFrame, p: CointegrationParams) -> AnalysisResult:
    cols, data, dropped = _series(df, p.columns, p.time, differences=False)
    n, k = len(data), len(cols)
    limit = var_max_lag(n, k)
    if limit < JOHANSEN_MIN_LAGS:
        need = next(m for m in range(n, 10 * n + 100) if var_max_lag(m, k) >= JOHANSEN_MIN_LAGS)
        raise AnalysisError(
            f"Johansen testi uchun qator juda qisqa: {k} ta qator bilan kamida {need} kuzatuv kerak "
            f"(hozir {n}; test kamida {JOHANSEN_MIN_LAGS} lagli VAR bilan hisoblanadi)."
        )
    notes: list[str] = []
    if p.lags is None:
        aic = int(_select_order(data, limit).selected_orders["aic"])
        lags = max(aic, JOHANSEN_MIN_LAGS)
        notes.append(
            f"Darajadagi VAR lag soni AIC bo‘yicha {aic} (0…{limit} oralig‘ida)"
            + (
                f"; test kamida 1 ta farq lagi bilan hisoblanadi, shuning uchun {lags} lag olindi"
                if lags != aic
                else ""
            )
            + f". VECM da {lags - 1} ta farq lagi."
        )
    else:
        if p.lags > limit:
            raise AnalysisError(
                f"{p.lags} lag bilan Johansen testi uchun qator qisqa: {n} kuzatuv va {k} ta qatorda eng "
                f"ko‘pi {limit} lag mumkin."
            )
        lags = p.lags
        notes.append(f"Darajadagi VAR lag soni qo‘lda berildi: {lags}; VECM da {lags - 1} ta farq lagi.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        jo = coint_johansen(data.to_numpy(dtype="float64"), p.det_order, lags - 1)
    trace, maxeig, eig = np.asarray(jo.lr1), np.asarray(jo.lr2), np.asarray(jo.eig)
    cvt, cvm = np.asarray(jo.cvt), np.asarray(jo.cvm)
    rank_trace, rank_maxeig = _rank(trace, cvt[:, 1]), _rank(maxeig, cvm[:, 1])
    nobs = n - lags

    level_rows, stationary_levels, i2 = _integration_rows(data, cols)

    head = [
        "Trace testi: H0 — kointegratsiya rangi r dan oshmaydi (r ≤ i). Max-eigenvalue testi: H0 — rang "
        "r = i (muqobil: r = i + 1). Statistika 5% kritik qiymatdan katta bo‘lsa H0 rad etiladi; testlar "
        "r = 0 dan boshlab ketma-ket o‘qiladi.",
    ]
    if rank_trace == 0:
        head.append("Trace testi bo‘yicha kointegratsiya aniqlanmadi (rang 0).")
    elif rank_trace < k:
        head.append(
            f"Trace testi bo‘yicha kointegratsiya rangi {rank_trace}: qatorlar orasida {rank_trace} ta uzoq "
            "muddatli (kointegratsion) munosabat bor."
        )
    else:
        head.append(
            f"Rang qatorlar soniga teng ({k}): bu kointegratsiyani emas, qatorlar darajada statsionar "
            "ekanini ko‘rsatadi — ADF natijasini tekshiring."
        )
    if rank_maxeig != rank_trace:
        head.append(
            f"Max-eigenvalue testi boshqa rang beradi ({rank_maxeig}); testlar zid bo‘lsa trace testi "
            "odatda asosiy hisoblanadi, natijani ehtiyotkorlik bilan talqin qiling."
        )
    notes = [
        *head,
        DET_ORDER_NOTE[p.det_order],
        *notes,
        "Kritik qiymatlar — MacKinnon, Haug va Michelis (1999) jadvalidan (statsmodels).",
    ]
    if stationary_levels:
        notes.append(
            "Johansen testi I(1) qatorlar uchun; darajada statsionar ko‘rinadi: "
            + ", ".join(stationary_levels)
            + ". Statsionar qator rangni sun’iy oshiradi."
        )
    if i2:
        notes.append(_i2_note(i2, "Johansen"))
    if nobs < 50:
        notes.append(
            f"Tanlanma kichik ({nobs} kuzatuv): asimptotik kritik qiymatlar bilan test H0 ni ortiqcha rad "
            "etishga moyil — natijani ehtiyotkorlik bilan talqin qiling."
        )

    tables = [
        Table(
            name="johansen_trace",
            columns=["h0", "eigenvalue", "statistic", "crit_10", "crit_5", "crit_1", "conclusion"],
            rows=_johansen_rows(trace, cvt, eig, "r ≤ {r}"),
        ),
        Table(
            name="johansen_maxeig",
            columns=["h0", "eigenvalue", "statistic", "crit_10", "crit_5", "crit_1", "conclusion"],
            rows=_johansen_rows(maxeig, cvm, eig, "r = {r}"),
        ),
    ]
    if 0 < rank_trace < k:
        evec = np.asarray(jo.evec)
        vec_rows = []
        for v in range(rank_trace):
            beta = evec[:, v]
            scale = beta[0] if abs(beta[0]) > 1e-12 else 1.0
            vec_rows += [[f"β{v + 1}", c, clean_float(beta[i] / scale)] for i, c in enumerate(cols)]
        tables.append(
            Table(name="cointegrating_vectors", columns=["vector", "column", "coefficient"], rows=vec_rows)
        )
        notes.append(
            "Kointegratsiya vektori birinchi ustun koeffitsienti 1 ga teng qilib normallashtirilgan; u uzoq "
            "muddatli munosabat shaklini ko‘rsatadi (koeffitsientlar uchun standart xato hisoblanmaydi)."
        )
    tables.append(
        Table(name="stationarity", columns=["column", "series", "adf_p_value", "conclusion"], rows=level_rows)
    )
    return AnalysisResult(
        tool="cointegration",
        summary={
            "rank_trace": rank_trace,
            "rank_maxeig": rank_maxeig,
            "deterministic": DET_ORDER_UZ[p.det_order],
            "lags": lags,
            "lag_diff": lags - 1,
            "lag_selection": "AIC" if p.lags is None else f"qo‘lda ({p.lags})",
            "n_obs": nobs,
            "alpha": ALPHA,
        },
        tables=tables,
        notes=notes,
        n_obs=nobs,
        dropped_rows=dropped,
    )


def _engle_granger_row(
    dep: np.ndarray, indep: np.ndarray, trend: str, lags: int | None, cap: int, label: str
):
    """One direction: (table row, statsmodels coint result, lags used, ADF observations)."""
    maxlag, autolag = (cap, "aic") if lags is None else (lags, None)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = coint(dep, indep, trend=trend, maxlag=maxlag, autolag=autolag)
        stat = float(res.coint_t)
        if not np.isfinite(stat):
            raise AnalysisError(
                "Qatorlar deyarli to‘liq kollinear (biri ikkinchisining chiziqli funksiyasi): Engle–Granger "
                "testi ishonchsiz, hisoblanmadi."
            )
        resid = OLS(dep, add_trend(indep.reshape(-1, 1), trend=trend, prepend=False)).fit().resid
        adf = adfuller(resid, maxlag=maxlag, autolag="AIC" if autolag else None, regression="n")
    used, nobs = int(adf[2]), int(adf[3])
    crit = [float(c) for c in res.critical_values]  # 1%, 5%, 10%
    pvalue = float(res.pvalue)
    row = [
        label,
        clean_float(stat),
        clean_float(pvalue),
        used,
        clean_float(crit[0]),
        clean_float(crit[1]),
        clean_float(crit[2]),
        "H0 rad etildi" if pvalue < ALPHA else "H0 rad etilmadi",
    ]
    return row, stat, pvalue, crit, used, nobs


EG_TREND_UZ = {"c": "konstanta", "ct": "konstanta va chiziqli trend"}


def engle_granger(df: pd.DataFrame, p: EngleGrangerParams) -> AnalysisResult:
    if p.x == p.y:
        raise AnalysisError("x va y turli ustunlar bo‘lishi kerak.")
    cols, data, dropped = _series(df, [p.y, p.x], p.time, differences=False)
    n = len(data)
    if n < EG_MIN_OBS:
        raise AnalysisError(f"Engle–Granger testi uchun kamida {EG_MIN_OBS} kuzatuv kerak (hozir {n}).")
    cap = aic_max_lag(n)
    if p.lags is not None and p.lags > cap:
        raise AnalysisError(
            f"{p.lags} lag bilan Engle–Granger testi uchun qator qisqa: {n} kuzatuvda eng ko‘pi {cap} lag "
            "mumkin."
        )
    y, x = data[p.y].to_numpy(dtype="float64"), data[p.x].to_numpy(dtype="float64")
    main = _engle_granger_row(y, x, p.trend, p.lags, cap, f"{p.y} ~ {p.x}")
    reverse = _engle_granger_row(x, y, p.trend, p.lags, cap, f"{p.x} ~ {p.y}")
    row, stat, pvalue, crit, used, nobs = main
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        step1 = OLS(y, add_trend(x.reshape(-1, 1), trend=p.trend, prepend=False)).fit()
    terms = [p.x, "const"] + (["trend"] if p.trend == "ct" else [])
    reg_rows = [[t, clean_float(v)] for t, v in zip(terms, step1.params, strict=True)]
    level_rows, stationary_levels, i2 = _integration_rows(data, cols)

    cointegrated = pvalue < ALPHA
    notes = [
        "Engle–Granger ikki bosqichli testi: 1) kointegratsiya regressiyasi "
        f"{p.y} = α + β·{p.x}" + (" + γ·trend" if p.trend == "ct" else "") + " (OLS); 2) uning qoldiqlariga "
        "deterministik qismsiz ADF testi. H0: kointegratsiya yo‘q (qoldiqlarda birlik ildiz bor). p < 0.05 "
        "bo‘lsa H0 rad etiladi.",
        (
            f"{p.y} ~ {p.x} yo‘nalishida H0 rad etildi (p = {pvalue:.4g}): qatorlar orasida uzoq muddatli "
            "(kointegratsion) munosabat bor."
            if cointegrated
            else f"{p.y} ~ {p.x} yo‘nalishida H0 rad etilmadi (p = {pvalue:.4g}): kointegratsiya aniqlanmadi."
        ),
        "p-qiymat — MacKinnon (1994) asimptotik taqsimotidan, kritik qiymatlar — MacKinnon (2010) chekli "
        "tanlanma jadvalidan (statsmodels, Stata egranger bilan bir xil). Oddiy ADF kritik qiymatlari bu "
        "yerda yaramaydi: qoldiqlar baholangan regressiyadan olingan.",
        (
            f"Qoldiqlar ADF testidagi farq laglari AIC bo‘yicha: {used} (0…{cap} oralig‘ida)."
            if p.lags is None
            else f"Qoldiqlar ADF testidagi farq laglari qo‘lda berildi: {used}."
        ),
        "Kointegratsiya regressiyasi koeffitsientlari uzoq muddatli munosabat shaklini ko‘rsatadi; ularning "
        "standart xatolari va t-testlari bu regressiyada noto‘g‘ri, shuning uchun ko‘rsatilmaydi. Xatoni "
        "tuzatish modeli (ECM) bu vositada baholanmaydi.",
    ]
    rev_p = reverse[2]
    if (rev_p < ALPHA) != cointegrated:
        notes.append(
            f"Teskari yo‘nalishda ({p.x} ~ {p.y}) xulosa boshqacha (p = {rev_p:.4g}): Engle–Granger testi "
            "qaysi qator bog‘liq o‘zgaruvchi qilib olinishiga sezgir — natijani ehtiyotkorlik bilan talqin "
            "qiling yoki Johansen testini (kointegratsiya) ham ko‘ring."
        )
    if (stat < crit[1]) != cointegrated:
        notes.append(
            "Statistika 5% chekli tanlanma kritik qiymati bilan solishtirilganda boshqa xulosa chiqadi: "
            "natija chegaraviy, ehtiyotkorlik bilan talqin qiling."
        )
    if stationary_levels:
        notes.append(
            "Engle–Granger testi I(1) qatorlar uchun; darajada statsionar ko‘rinadi: "
            + ", ".join(stationary_levels)
            + ". Statsionar qator bilan «kointegratsiya» xulosasi ma’nosiz bo‘lishi mumkin."
        )
    if i2:
        notes.append(_i2_note(i2, "Engle–Granger"))
    if n < SHORT_SERIES:
        notes.append(
            f"Qator qisqa ({n} kuzatuv): testning kuchi past, natijani ehtiyotkorlik bilan talqin qiling."
        )
    return AnalysisResult(
        tool="engle_granger",
        summary={
            "statistic": clean_float(stat),
            "p_value": clean_float(pvalue),
            "crit_5": clean_float(crit[1]),
            "cointegration": "aniqlandi" if cointegrated else "aniqlanmadi",
            "deterministic": EG_TREND_UZ[p.trend],
            "lags": used,
            "lag_selection": "AIC" if p.lags is None else f"qo‘lda ({p.lags})",
            "n_obs": n,
            "alpha": ALPHA,
        },
        tables=[
            Table(
                name="engle_granger",
                columns=[
                    "direction",
                    "statistic",
                    "p_value",
                    "lags",
                    "crit_1",
                    "crit_5",
                    "crit_10",
                    "conclusion",
                ],
                rows=[row, reverse[0]],
            ),
            Table(name="cointegrating_regression", columns=["term", "coef"], rows=reg_rows),
            Table(
                name="stationarity",
                columns=["column", "series", "adf_p_value", "conclusion"],
                rows=level_rows,
            ),
        ],
        notes=notes,
        n_obs=n,
        dropped_rows=dropped,
    )
