"""Model diagnostics shared by the tools (statsmodels / numpy). Computed, never generated (rule 10).

Every test returns a row of the `diagnostics` table: [test, statistic, df, p_value, conclusion]. The test name
carries its H0 so that the interpretation can state the conclusion through H0 (INTERPRET_PROMPT rule 9).
References for the methods are in docs/methodology/diagnostics.md.
"""

import warnings

import numpy as np
from statsmodels.stats.diagnostic import acorr_ljungbox, het_breuschpagan
from statsmodels.stats.stattools import jarque_bera

from app.analysis.types import Table, clean_float

ALPHA = 0.05
DIAG_COLUMNS = ["test", "statistic", "df", "p_value", "conclusion"]
CONDITION_THRESHOLD = 30.0

BP_NAME = "Breusch–Pagan (H0: qoldiqlar dispersiyasi o‘zgarmas — gomoskedastiklik)"
JB_NAME = "Jarque–Bera (H0: qoldiqlar normal taqsimlangan)"
LB_NAME = "Ljung–Box (H0: qoldiqlarda avtokorrelyatsiya yo‘q)"
# Wording of each alternative hypothesis (H1), apostrophes normalised to "'", lower case: `claims.py` flags a
# sentence that presents it as H0 (N-2: «gomoskedastik emasligi haqidagi H0» for Breusch–Pagan).
H1_WORDING = {
    BP_NAME: r"gomoskedastik\w*\s+emas|geteroskedastik\w*\s+(?:bor|mavjud)|dispersiya\w*\s+o'zgaruvchan",
    JB_NAME: r"normal\s+taqsimlanma|normal\s+emas",
    LB_NAME: r"avtokorrelyatsiya\w*\s+(?:bor|mavjud)",
}
_NOT_FOUND = r"(?:aniqlanmadi|kuzatilmadi|aniqlamaydi|yo'q)"
_FOUND = r"(?:bor|mavjud|aniqlandi|kuzatildi)(?!\w)"
# What a sentence concludes from each test, as (H1 holds / H0 property absent, H0 holds / H1 absent).
# The first contradicts a test whose H0 was kept, the second one whose H0 was rejected (`claims.py`).
# Real model, BP and JB with H0 kept: «H0 rad etilmadi, ya’ni gomoskedastiklik va normallik aniqlanmadi».
TEST_FINDINGS = {
    BP_NAME: (
        rf"geteroskedastik\w*\s+{_FOUND}|gomoskedastik\w*\s+(?:va\s+\w+\s+)?(?:{_NOT_FOUND}|emas)",
        rf"geteroskedastik\w*\s+(?:va\s+\w+\s+)?{_NOT_FOUND}",
    ),
    JB_NAME: (
        rf"normal\s+taqsimlanmagan|normallik(?!dan)\w*\s+(?:va\s+\w+\s+)?{_NOT_FOUND}"
        rf"|normallikdan\s+chetlanish\s+{_FOUND}",
        rf"normallikdan\s+chetlanish\s+{_NOT_FOUND}",
    ),
    LB_NAME: (rf"avtokorrelyatsiya\w*\s+{_FOUND}", rf"avtokorrelyatsiya\w*\s+{_NOT_FOUND}"),
}


def p_text(p: float) -> str:
    """p-value as written in notes (same rule as the panel note): 3 significant digits in e-notation."""
    return f"{p:.3e}" if p != 0 and abs(p) < 1e-3 else f"{p:.4g}"


def _row(name: str, stat: float, df: int, p: float, rejected: str, kept: str) -> list:
    conclusion = f"H0 rad etildi: {rejected}" if p < ALPHA else f"H0 rad etilmadi: {kept}"
    return [name, clean_float(stat), int(df), clean_float(p), conclusion]


def breusch_pagan(resid: np.ndarray, exog_with_const: np.ndarray) -> list | None:
    """Koenker's studentized Breusch–Pagan LM test (n·R² of e² on the regressors), df = regressors."""
    k = exog_with_const.shape[1] - 1
    if k < 1 or not np.isfinite(resid).all() or np.ptp(resid**2) == 0:
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        lm, lm_p, _, _ = het_breuschpagan(resid, exog_with_const, robust=True)
    if not (np.isfinite(lm) and np.isfinite(lm_p)):
        return None
    return _row(BP_NAME, lm, k, lm_p, "geteroskedastiklik bor", "geteroskedastiklik aniqlanmadi")


def jarque_bera_row(resid: np.ndarray) -> list | None:
    """Jarque–Bera normality test of residuals: n/6·(S² + (K−3)²/4), χ²(2)."""
    if len(resid) < 3 or np.ptp(resid) == 0:
        return None
    jb, p, _, _ = jarque_bera(resid)
    if not (np.isfinite(jb) and np.isfinite(p)):
        return None
    return _row(JB_NAME, jb, 2, p, "qoldiqlar normal taqsimlanmagan", "normallikdan chetlanish aniqlanmadi")


def ljung_box_lags(n_resid: int, model_df: int) -> int | None:
    """min(10, n/5) lags (Hyndman & Athanasopoulos, non-seasonal), at least model_df + 1.

    None when the residual series is too short.
    """
    lags = max(1, min(10, n_resid // 5), model_df + 1)
    return lags if lags < n_resid - 1 else None


def ljung_box(resid: np.ndarray, model_df: int = 0) -> list | None:
    """Ljung–Box Q on model residuals; df = lags − estimated ARMA parameters."""
    resid = np.asarray(resid, dtype="float64")
    lags = ljung_box_lags(len(resid), model_df)
    if lags is None or np.ptp(resid) == 0 or not np.isfinite(resid).all():
        return None
    res = acorr_ljungbox(resid, lags=[lags], model_df=model_df)
    q, p = float(res["lb_stat"].iloc[0]), float(res["lb_pvalue"].iloc[0])
    if not (np.isfinite(q) and np.isfinite(p)):
        return None
    return _row(
        f"{LB_NAME}, lag {lags}",
        q,
        lags - model_df,
        p,
        "qoldiqlarda avtokorrelyatsiya qolgan",
        "qoldiqlarda avtokorrelyatsiya aniqlanmadi",
    )


def condition_number(regressors: np.ndarray) -> float | None:
    """Condition number of the standardized regressors (each column centred and scaled; no intercept).

    sqrt(λmax/λmin) of their correlation matrix — the same scale-free view of collinearity as the VIFs.
    (Belsley's unscaled-but-uncentred variant also counts collinearity with the intercept, which flags
    any variable with a large mean, e.g. logarithms, and contradicts the VIFs.) Needs ≥ 2 regressors.
    """
    if regressors.shape[1] < 2:
        return None
    sd = regressors.std(axis=0)
    if (sd == 0).any():
        return None
    z = (regressors - regressors.mean(axis=0)) / sd
    return clean_float(np.linalg.cond(z))


def diagnostics_table(rows: list[list | None]) -> Table | None:
    kept = [r for r in rows if r is not None]
    return Table(name="diagnostics", columns=DIAG_COLUMNS, rows=kept) if kept else None
