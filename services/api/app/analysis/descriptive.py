"""Descriptive statistics and correlation (pandas / scipy)."""

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy import stats

from app.analysis.frame import complete_rows, numeric_frame, require_columns
from app.analysis.types import AnalysisError, AnalysisResult, Table, clean_float


class DescribeParams(BaseModel):
    columns: list[str] = Field(default_factory=list, max_length=50, description="empty = all columns")


def describe(df: pd.DataFrame, p: DescribeParams) -> AnalysisResult:
    cols = p.columns or list(df.columns)
    require_columns(df, cols)
    num_rows, cat_rows = [], []
    for c in cols:
        s = df[c]
        missing = int(s.isna().sum())
        if pd.api.types.is_numeric_dtype(s):
            v = s.dropna().astype("float64")
            q = v.quantile([0.25, 0.5, 0.75]) if len(v) else pd.Series([np.nan] * 3, index=[0.25, 0.5, 0.75])
            num_rows.append(
                [
                    c,
                    int(v.count()),
                    missing,
                    clean_float(v.mean()),
                    clean_float(v.std(ddof=1)) if len(v) > 1 else None,
                    clean_float(v.min()),
                    clean_float(q[0.25]),
                    clean_float(q[0.5]),
                    clean_float(q[0.75]),
                    clean_float(v.max()),
                ]
            )
        else:
            v = s.dropna().astype(str)
            top = v.value_counts().head(1)
            cat_rows.append(
                [
                    c,
                    int(v.count()),
                    missing,
                    int(v.nunique()),
                    str(top.index[0]) if len(top) else None,
                    int(top.iloc[0]) if len(top) else None,
                ]
            )
    tables = []
    if num_rows:
        tables.append(
            Table(
                name="numeric",
                columns=["column", "count", "missing", "mean", "std", "min", "p25", "median", "p75", "max"],
                rows=num_rows,
            )
        )
    if cat_rows:
        tables.append(
            Table(
                name="categorical",
                columns=["column", "count", "missing", "unique", "top", "top_count"],
                rows=cat_rows,
            )
        )
    notes = []
    for r in num_rows:
        if r[2]:
            notes.append(f"«{r[0]}» ustunida {r[2]} ta bo‘sh qiymat bor.")
    return AnalysisResult(
        tool="describe", tables=tables, notes=notes, n_obs=len(df), summary={"rows": len(df)}
    )


class CorrelationParams(BaseModel):
    columns: list[str] = Field(min_length=2, max_length=20)
    method: Literal["pearson", "spearman"] = "pearson"


def correlation(df: pd.DataFrame, p: CorrelationParams) -> AnalysisResult:
    data, dropped = complete_rows(numeric_frame(df, p.columns))
    k = len(p.columns)
    r = np.eye(k)
    pv = np.zeros((k, k))
    for i in range(k):
        for j in range(i + 1, k):
            a, b = data.iloc[:, i].to_numpy(), data.iloc[:, j].to_numpy()
            if np.std(a) == 0 or np.std(b) == 0:
                raise AnalysisError("O‘zgarmas (bir xil qiymatli) ustun bilan korrelyatsiya hisoblanmaydi.")
            res = stats.pearsonr(a, b) if p.method == "pearson" else stats.spearmanr(a, b)
            r[i, j] = r[j, i] = float(res.statistic)
            pv[i, j] = pv[j, i] = float(res.pvalue)
    matrix = Table(
        name="correlation",
        columns=["column", *p.columns],
        rows=[[p.columns[i], *[clean_float(r[i, j]) for j in range(k)]] for i in range(k)],
    )
    pvalues = Table(
        name="p_values",
        columns=["column", *p.columns],
        rows=[
            [p.columns[i], *[None if i == j else clean_float(pv[i, j]) for j in range(k)]] for i in range(k)
        ],
    )
    pairs = sorted(
        ((p.columns[i], p.columns[j], r[i, j], pv[i, j]) for i in range(k) for j in range(i + 1, k)),
        key=lambda t: -abs(t[2]),
    )
    notes = ["Korrelyatsiya sabab-oqibat bog‘liqligini isbotlamaydi."]
    if len(data) < 30:
        notes.append(f"Kuzatuvlar soni kam ({len(data)}); p-qiymatlarga ehtiyotkorlik bilan qarang.")
    return AnalysisResult(
        tool="correlation",
        summary={
            "method": p.method,
            "strongest_pair": f"{pairs[0][0]} – {pairs[0][1]}",
            "strongest_r": clean_float(pairs[0][2]),
            "strongest_p": clean_float(pairs[0][3]),
        },
        tables=[matrix, pvalues],
        notes=notes,
        n_obs=len(data),
        dropped_rows=dropped,
    )
