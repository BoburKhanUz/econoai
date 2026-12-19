"""Ordinary least squares (statsmodels)."""

from typing import Literal

import numpy as np
import pandas as pd
import statsmodels.api as sm
from pydantic import BaseModel, Field
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson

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
    res = model.fit(cov_type=p.robust) if p.robust != "none" else model.fit()
    table = coef_table(res.params, res.bse, res.tvalues, res.pvalues, res.conf_int(alpha=0.05))
    notes = []
    if p.robust != "none":
        notes.append(f"Standart xatolar geteroskedastiklikka chidamli ({p.robust}).")
    if len(p.x) > 1:
        Xv = X.to_numpy()
        start = 1 if p.constant else 0
        vifs = {p.x[i - start]: variance_inflation_factor(Xv, i) for i in range(start, Xv.shape[1])}
        high = [f"{k} ({v:.1f})" for k, v in vifs.items() if np.isfinite(v) and v > 10]
        if high:
            notes.append("Multikollinearlik ehtimoli yuqori (VIF > 10): " + ", ".join(high) + ".")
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
            "cov_type": p.robust,
        },
        tables=[table],
        notes=notes,
        n_obs=int(res.nobs),
        dropped_rows=dropped,
    )
