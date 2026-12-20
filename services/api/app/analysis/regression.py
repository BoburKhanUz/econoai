"""Ordinary least squares (statsmodels)."""

from typing import Literal

import numpy as np
import pandas as pd
import statsmodels.api as sm
from pydantic import BaseModel, Field
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson

from app.analysis.diagnostics import (
    CONDITION_THRESHOLD,
    breusch_pagan,
    condition_number,
    diagnostics_table,
    jarque_bera_row,
    p_text,
)
from app.analysis.frame import complete_rows, numeric_frame
from app.analysis.types import AnalysisError, AnalysisResult, Table, clean_float


class OLSParams(BaseModel):
    y: str
    x: list[str] = Field(min_length=1, max_length=20)
    robust: Literal["none", "HC1", "HC3"] = "HC1"
    constant: bool = True
    log_y: bool = False


def coef_table(params, bse, tvalues, pvalues, ci, name="coefficients", stat="t") -> Table:
    rows = []
    for k in params.index:
        rows.append(
            [
                str(k),
                clean_float(params[k]),
                clean_float(bse[k]),
                clean_float(tvalues[k]),
                clean_float(pvalues[k]),
                clean_float(ci.loc[k].iloc[0]),
                clean_float(ci.loc[k].iloc[1]),
            ]
        )
    return Table(
        name=name, columns=["term", "coef", "std_err", stat, "p_value", "ci_low", "ci_high"], rows=rows
    )


def ols(df: pd.DataFrame, p: OLSParams) -> AnalysisResult:
    if p.y in p.x:
        raise AnalysisError("Bog‘liq o‘zgaruvchi (y) mustaqil o‘zgaruvchilar ro‘yxatida bo‘lmasligi kerak.")
    data, dropped = complete_rows(numeric_frame(df, [p.y, *p.x]), min_obs=len(p.x) + 3)
    y = data[p.y]
    if np.ptp(y.to_numpy()) == 0:
        raise AnalysisError(f"«{p.y}» o‘zgarmas (barcha qiymatlari bir xil) — regressiya qilib bo‘lmaydi.")
    constant_x = [c for c in p.x if np.ptp(data[c].to_numpy()) == 0]
    if constant_x and p.constant:
        raise AnalysisError(
            f"O‘zgarmas (bir xil qiymatli) ustun: {', '.join(constant_x)}. "
            "U konstanta bilan to‘liq kollinear — uni olib tashlang."
        )
    if p.log_y:
        if (y <= 0).any():
            raise AnalysisError("log(y) uchun y ning barcha qiymatlari musbat bo‘lishi kerak.")
        y = np.log(y)
    X = data[p.x]
    if p.constant:
        X = sm.add_constant(X, has_constant="add")
    if np.linalg.matrix_rank(X.to_numpy()) < X.shape[1]:
        raise AnalysisError(
            "O‘zgaruvchilar to‘liq kollinear (biri boshqalaridan aniq hosil bo‘ladi). "
            "Ulardan birini olib tashlang."
        )
    model = sm.OLS(y, X)
    # use_t: robust p-values and intervals from t(n − k), as Stata `regress, vce(robust)` and R `coeftest`;
    # statsmodels would otherwise use the normal distribution (too small p-values in short samples).
    res = model.fit(cov_type=p.robust, use_t=True) if p.robust != "none" else model.fit()
    table = coef_table(res.params, res.bse, res.tvalues, res.pvalues, res.conf_int(alpha=0.05))
    notes = []
    if p.robust != "none":
        notes.append(f"Standart xatolar geteroskedastiklikka chidamli ({p.robust}).")
    tables = [table]
    resid = np.asarray(res.resid, dtype="float64")
    bp = breusch_pagan(resid, sm.add_constant(data[p.x], has_constant="add").to_numpy())
    jb = jarque_bera_row(resid)
    diag = diagnostics_table([bp, jb])
    if diag is not None:
        tables.append(diag)
    if bp is not None and bp[3] < 0.05:
        notes.append(
            f"Breusch–Pagan testi geteroskedastiklikni ko‘rsatdi (p = {p_text(bp[3])}). "
            + (
                f"Standart xatolar robust ({p.robust}), shuning uchun p-qiymatlar bunga chidamli."
                if p.robust != "none"
                else "Oddiy standart xatolar va p-qiymatlar ishonchsiz: "
                "robust (HC1 yoki HC3) variantni tanlang."
            )
        )
    if jb is not None and jb[3] < 0.05:
        notes.append(
            f"Qoldiqlar normal taqsimlanmagan (Jarque–Bera p = {p_text(jb[3])}). "
            "Katta tanlamada bu jiddiy emas; kichik tanlamada t va F testlarining p-qiymatlari taxminiy."
        )
    cond = None
    if len(p.x) > 1:
        Xv = X.to_numpy()
        start = 1 if p.constant else 0
        vifs = {p.x[i - start]: variance_inflation_factor(Xv, i) for i in range(start, Xv.shape[1])}
        tables.append(
            Table(name="vif", columns=["term", "vif"], rows=[[k, clean_float(v)] for k, v in vifs.items()])
        )
        high = [f"{k} ({v:.1f})" for k, v in vifs.items() if np.isfinite(v) and v > 10]
        if high:
            notes.append("Multikollinearlik ehtimoli yuqori (VIF > 10): " + ", ".join(high) + ".")
        cond = condition_number(data[p.x].to_numpy(dtype="float64"))
        if cond is not None and cond > CONDITION_THRESHOLD:
            notes.append(
                f"Shart soni (condition number, standartlashtirilgan regressorlar) = {cond:.1f} > 30: "
                "regressorlar orasida kuchli chiziqli bog‘liqlik bor."
            )
    dw = float(durbin_watson(res.resid))
    if dw < 1.5 or dw > 2.5:
        notes.append(
            f"Durbin–Watson = {dw:.2f}: qoldiqlarda avtokorrelyatsiya bo‘lishi mumkin "
            "(vaqt qatorlarida muhim)."
        )
    if len(data) < 30:
        notes.append(f"Kuzatuvlar soni kam ({len(data)}); natijalar ishonchliligi cheklangan.")
    return AnalysisResult(
        tool="ols",
        summary={
            "dependent": f"log({p.y})" if p.log_y else p.y,
            "n_obs": int(res.nobs),
            "r_squared": clean_float(res.rsquared),
            "adj_r_squared": clean_float(res.rsquared_adj),
            "f_statistic": clean_float(res.fvalue),
            "f_p_value": clean_float(res.f_pvalue),
            "aic": clean_float(res.aic),
            "bic": clean_float(res.bic),
            "durbin_watson": clean_float(dw),
            **({"condition_number": cond} if cond is not None else {}),
            "cov_type": p.robust,
        },
        tables=tables,
        notes=notes,
        n_obs=int(res.nobs),
        dropped_rows=dropped,
    )
