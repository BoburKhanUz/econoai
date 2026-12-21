"""Panel regressions (linearmodels): pooled OLS, fixed effects, random effects, Hausman test."""

from typing import Literal

import numpy as np
import pandas as pd
from linearmodels.panel import PanelOLS, PooledOLS, RandomEffects
from linearmodels.panel.utility import AbsorbingEffectError
from pydantic import BaseModel, Field
from scipy import stats

from app.analysis.frame import complete_rows, numeric_frame, require_columns
from app.analysis.regression import coef_table
from app.analysis.types import AnalysisError, AnalysisResult, Table, clean_float


class PanelParams(BaseModel):
    y: str
    x: list[str] = Field(min_length=1, max_length=20)
    entity: str = Field(description="entity column (region, firm, country)")
    time: str = Field(description="time column (year, quarter)")
    model: Literal["fe", "re", "pooled", "compare"] = "compare"
    time_effects: bool = False
    cov: Literal["unadjusted", "clustered"] = "clustered"


def _panel_data(df: pd.DataFrame, p: PanelParams) -> tuple[pd.DataFrame, int]:
    require_columns(df, [p.entity, p.time])
    if p.y in p.x or p.entity in [p.y, *p.x] or p.time in [p.y, *p.x]:
        raise AnalysisError("y, x, obyekt (entity) va vaqt ustunlari bir-biridan farq qilishi kerak.")
    nums = numeric_frame(df, [p.y, *p.x])
    data = pd.concat([df[[p.entity, p.time]], nums], axis=1)
    data, dropped = complete_rows(data, min_obs=len(p.x) + 5)
    if data.duplicated([p.entity, p.time]).any():
        raise AnalysisError(
            "Bir obyekt va bir davr uchun bir nechta qator bor. "
            "Panel ma’lumotda (obyekt, vaqt) juftligi yagona bo‘lishi kerak."
        )
    if data[p.entity].nunique() < 2:
        raise AnalysisError("Panel tahlil uchun kamida 2 ta obyekt kerak.")
    t = data[p.time]
    if not pd.api.types.is_numeric_dtype(t) and not pd.api.types.is_datetime64_any_dtype(t):
        try:
            data[p.time] = pd.to_numeric(t)
        except (TypeError, ValueError) as e:
            raise AnalysisError("Vaqt ustuni raqam (yil) yoki sana bo‘lishi kerak.") from e
    data[p.entity] = data[p.entity].astype(str)
    data = data.set_index([p.entity, p.time]).sort_index()
    data["const"] = 1.0
    return data, dropped


TIME_PREFIX = "_vaqt_"
HAUSMAN_ALPHA = 0.05  # FE vs RE decision (also used by the hypothesis verdict)
FEW_CLUSTERS = 20  # Cameron & Miller (2015): cluster-robust inference is unreliable with few clusters


def _exog(data: pd.DataFrame, p: PanelParams) -> pd.DataFrame:
    """const + x, plus period dummies (first period dropped) when time effects are requested.

    PanelOLS absorbs time effects itself; pooled and random effects get the same period dummies so that all
    models — and the Hausman comparison — share one specification.
    """
    exog = data[["const", *p.x]]
    if not p.time_effects:
        return exog
    periods = pd.Series(data.index.get_level_values(1), index=data.index)
    dummies = pd.get_dummies(periods, prefix=TIME_PREFIX, prefix_sep="", drop_first=True, dtype=float)
    return pd.concat([exog, dummies], axis=1)


def _fit(kind: str, data: pd.DataFrame, p: PanelParams, cov: str):
    y = data[p.y]
    kw = (
        {"cov_type": "clustered", "cluster_entity": True}
        if cov == "clustered"
        else {"cov_type": "unadjusted"}
    )
    if kind == "fe":
        return PanelOLS(y, data[p.x], entity_effects=True, time_effects=p.time_effects).fit(**kw)
    if kind == "re":
        return RandomEffects(y, _exog(data, p)).fit(**kw)
    return PooledOLS(y, _exog(data, p)).fit(**kw)


def hausman(fe, re, x: list[str]) -> tuple[float, int, float] | None:
    """Classic Hausman statistic on the common slope coefficients (unadjusted covariances)."""
    b = fe.params[x] - re.params[x]
    v = fe.cov.loc[x, x] - re.cov.loc[x, x]
    try:
        stat = float(b.T @ np.linalg.pinv(v.to_numpy()) @ b)
    except np.linalg.LinAlgError:
        return None
    if not np.isfinite(stat) or stat < 0:
        return None
    df = len(x)
    return stat, df, float(stats.chi2.sf(stat, df))


LABELS = {"fe": "Fixed effects", "re": "Random effects", "pooled": "Pooled OLS"}


def panel(df: pd.DataFrame, p: PanelParams) -> AnalysisResult:
    data, dropped = _panel_data(df, p)
    kinds = ["pooled", "fe", "re"] if p.model == "compare" else [p.model]
    n_entities = int(data.index.get_level_values(0).nunique())
    re_note = None
    if "re" in kinds and n_entities <= len(p.x) + 1:
        msg = (
            f"Random effects uchun obyektlar soni ({n_entities}) regressorlar sonidan kamida 2 taga "
            f"ko‘p bo‘lishi kerak (≥ {len(p.x) + 2})."
        )
        if p.model == "re":
            raise AnalysisError(msg)
        kinds.remove("re")
        re_note = msg + " Random effects va Hausman testi hisoblanmadi."
    fits = {}
    try:
        for k in kinds:
            fits[k] = _fit(k, data, p, p.cov)
    except AbsorbingEffectError as e:
        raise AnalysisError(
            "Fixed effects modelida regressor obyekt effektlariga to‘liq singib ketdi: "
            "u har bir obyekt ichida vaqt bo‘yicha o‘zgarmaydi (masalan, hudud maydoni). "
            "Bunday o‘zgaruvchini olib tashlang yoki faqat pooled / random effects modelini tanlang."
        ) from e
    except (ValueError, np.linalg.LinAlgError) as e:
        raise AnalysisError(f"Panel modelni baholab bo‘lmadi: {e}") from e
    tables = []
    for k, r in fits.items():
        keep = [t for t in r.params.index if not str(t).startswith(TIME_PREFIX)]
        tables.append(
            coef_table(
                r.params[keep],
                r.std_errors[keep],
                r.tstats[keep],
                r.pvalues[keep],
                r.conf_int().loc[keep],
                name=f"coefficients_{k}",
            )
        )
    summary: dict = {
        "entities": int(data.index.get_level_values(0).nunique()),
        "periods": int(data.index.get_level_values(1).nunique()),
        "n_obs": int(len(data)),
        "cov_type": p.cov,
    }
    for k, r in fits.items():
        summary[f"r2_{k}"] = clean_float(r.rsquared)
        if k == "fe":
            summary["r2_within_fe"] = clean_float(r.rsquared_within)
            f_pool = getattr(r, "f_pooled", None)
            if f_pool is not None:
                summary["f_pooled_stat"] = clean_float(f_pool.stat)
                summary["f_pooled_p"] = clean_float(f_pool.pval)
    notes = [re_note] if re_note else []
    if p.time_effects:
        notes.append(
            "Vaqt effektlari barcha modellarga kiritildi (pooled va random effects da davr dummy "
            "o‘zgaruvchilari sifatida); ularning koeffitsiyentlari jadvalda ko‘rsatilmagan."
        )
    if p.cov == "clustered":
        notes.append(
            "Standart xatolar obyektlar bo‘yicha klasterlangan: ular geteroskedastiklik va obyekt ichidagi "
            "avtokorrelyatsiyaga chidamli."
        )
        if n_entities < FEW_CLUSTERS:
            notes.append(
                f"Klasterlar (obyektlar) soni kam ({n_entities} < {FEW_CLUSTERS}): klasterlangan standart "
                "xatolar va p-qiymatlar taxminiy, haqiqiy noaniqlik kattaroq bo‘lishi mumkin."
            )
    if "fe" in fits and "re" in fits:
        h = hausman(_fit("fe", data, p, "unadjusted"), _fit("re", data, p, "unadjusted"), p.x)
        if h is None:
            notes.append("Hausman testini hisoblab bo‘lmadi (kovariatsiya farqi musbat aniqlanmagan).")
        else:
            stat, hdf, pval = h
            summary.update(
                {"hausman_stat": clean_float(stat), "hausman_df": hdf, "hausman_p": clean_float(pval)}
            )
            tables.append(
                Table(
                    name="hausman",
                    columns=["statistic", "df", "p_value"],
                    rows=[[clean_float(stat), hdf, clean_float(pval)]],
                )
            )
            fe_chosen = pval < HAUSMAN_ALPHA
            summary["preferred_model"] = "fe" if fe_chosen else "re"
            p_txt = f"{pval:.3e}" if pval != 0 and abs(pval) < 1e-3 else f"{pval:.4g}"
            notes.append(
                f"Hausman testi p = {p_txt} "
                + (
                    "< 0.05 — asosiy model: fixed effects (FE)."
                    if fe_chosen
                    else "≥ 0.05 — asosiy model: random effects (RE)."
                )
                + " Xulosa shu modelga tayanadi; boshqa modellar faqat solishtirish uchun berilgan."
            )
            notes.append(
                "Hausman testi klassik shaklda (gomoskedastik, klasterlanmagan kovariatsiyalar bilan) "
                "hisoblandi; geteroskedastiklik yoki obyekt ichidagi avtokorrelyatsiya bo‘lsa, "
                "uning xulosasi taxminiy."
            )
    if summary["periods"] < 3:
        notes.append("Davrlar soni juda kam; panel natijalari ishonchsiz bo‘lishi mumkin.")
    return AnalysisResult(
        tool="panel", summary=summary, tables=tables, notes=notes, n_obs=int(len(data)), dropped_rows=dropped
    )
