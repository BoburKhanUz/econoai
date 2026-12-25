"""Difference-in-differences (statsmodels OLS): the effect of a policy on the treated group, with
cluster-robust standard errors by entity, a 2×2 table of group means and a pre-period (parallel trends) check.

Computed, never generated (rule 10): the coefficients, standard errors, p-values and confidence intervals come
from statsmodels OLS; group means are pandas means of the data. Design (docs/user-guide/farqlar-farqi.md,
ADR-023):
- Canonical 2×2 regression: y = a + b·treated + c·post + δ·(treated × post) [+ controls]. With
  `fixed_effects` the regression is the two-way fixed effects (TWFE) form y = α_i + λ_t + δ·D [+ controls],
  with entity and period dummies (treated and post are then absorbed, unless they vary within an entity or a
  period). δ is the DiD estimate.
- Standard errors are clustered by entity when an entity column is given (statsmodels CR1:
  G/(G−1)·(N−1)/(N−K), K counting every regressor including the dummies; t with G−1 degrees of freedom —
  the same as Stata `regress …, vce(cluster entity)`), otherwise heteroskedasticity-robust HC1.
- The parallel trends assumption cannot be proven. The tool shows the period means of both groups and, with
  at least two pre-treatment periods, tests a differential linear trend before the treatment.
- Staggered adoption (treated entities starting in different periods) is only flagged: TWFE can then be
  biased (Goodman-Bacon 2021); Callaway–Sant’Anna style estimators are not offered.
"""

import warnings

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from statsmodels.regression.linear_model import OLS

from app.analysis.frame import complete_rows, numeric_frame, require_columns
from app.analysis.regression import coef_table
from app.analysis.types import AnalysisError, AnalysisResult, Series, Table, clean_float

ALPHA = 0.05
FEW_CLUSTERS = 20  # as the panel tool: cluster-robust inference is unreliable with few clusters
FEW_TREATED_CLUSTERS = 5
GROUP_UZ = {1: "Tajriba guruhi", 0: "Nazorat guruhi"}
# Name of the interaction (treated × post) in the coefficient table. A plain word, so that the claim check
# (`claims._coef_facts`) recognises «farqlar farqi … ahamiyatli» and does not confuse it with the treated and
# post terms, whose names a «treated × post» label would contain.
DID_TERM = "farqlar_farqi"


class DidParams(BaseModel):
    y: str = Field(description="outcome")
    treated: str = Field(
        description="treatment group indicator column (1 = treated group, 0 = control group)"
    )
    post: str | None = Field(default=None, description="post-period indicator column (1 = after the policy)")
    treatment_start: float | None = Field(
        default=None, description="first policy period, e.g. 2017 (instead of post; needs time)"
    )
    time: str | None = Field(
        default=None, description="time column (year); needed for trends and time effects"
    )
    entity: str | None = Field(default=None, description="entity column (region, firm); SE clustered by it")
    controls: list[str] = Field(default=[], max_length=10, description="control variables")
    fixed_effects: bool = Field(
        default=False, description="entity and time fixed effects (needs entity, time)"
    )


def param_problem(p: DidParams) -> str | None:
    """Design errors visible from the parameters alone (also used by the AI plan validator)."""
    if p.post is None and p.treatment_start is None:
        return (
            "Davr belgisini kiriting: «post» ustuni (siyosatdan keyin = 1) yoki «treatment_start» "
            "(boshlanish davri)."
        )
    if p.post is not None and p.treatment_start is not None:
        return "«post» va «treatment_start» dan faqat bittasini kiriting."
    if p.treatment_start is not None and not p.time:
        return "«treatment_start» bilan vaqt ustuni («time») ham kerak."
    if p.fixed_effects and not (p.entity and p.time):
        return "Fixed effects uchun obyekt («entity») va vaqt («time») ustunlari kerak."
    named = [p.y, p.treated, p.post, p.time, p.entity]
    named = [c for c in named if c]
    if len(set(named)) != len(named):
        return "y, treated, post, time va entity ustunlari bir-biridan farq qilishi kerak."
    if set(p.controls) & set(named):
        return "Nazorat o‘zgaruvchilari y, treated, post, time yoki entity bo‘lmasligi kerak."
    return None


def _binary(s: pd.Series, name: str) -> pd.Series:
    values = set(pd.unique(s.astype("float64")))
    if not values <= {0.0, 1.0}:
        shown = ", ".join(str(v) for v in sorted(values)[:5])
        raise AnalysisError(f"«{name}» faqat 0 va 1 qiymatli bo‘lishi kerak (hozir: {shown}).")
    return s.astype("float64")


def _prepare(df: pd.DataFrame, p: DidParams) -> tuple[pd.DataFrame, int, str]:
    problem = param_problem(p)
    if problem:
        raise AnalysisError(problem)
    nums = [p.y, p.treated, *([p.post] if p.post else []), *p.controls]
    data = numeric_frame(df, list(dict.fromkeys(nums)))
    extra = [c for c in (p.time, p.entity) if c]
    require_columns(df, extra)
    data = pd.concat([df[extra], data], axis=1)
    data, dropped = complete_rows(data, min_obs=len(p.controls) + 8)
    data = data.reset_index(drop=True)
    if p.time:
        t = data[p.time]
        if not pd.api.types.is_numeric_dtype(t):
            try:
                data[p.time] = pd.to_numeric(t)
            except (TypeError, ValueError) as e:
                raise AnalysisError("Vaqt ustuni raqam (yil) bo‘lishi kerak.") from e
    if p.entity:
        data[p.entity] = data[p.entity].astype(str)
    data["_treated"] = _binary(data[p.treated], p.treated)
    if p.post:
        data["_post"] = _binary(data[p.post], p.post)
        post_name = p.post
    else:
        data["_post"] = (data[p.time] >= p.treatment_start).astype("float64")
        post_name = f"{p.time} ≥ {p.treatment_start:g}"
    data["_did"] = data["_treated"] * data["_post"]
    cells = data.groupby(["_treated", "_post"]).size()
    missing = []
    if (data["_treated"] == 0).sum() == 0:
        missing.append("nazorat guruhi yo‘q (barcha kuzatuvlarda treated = 1)")
    if (data["_treated"] == 1).sum() == 0:
        missing.append("tajriba guruhi yo‘q (barcha kuzatuvlarda treated = 0)")
    if (data["_post"] == 0).sum() == 0:
        missing.append("siyosatdan oldingi davr yo‘q")
    if (data["_post"] == 1).sum() == 0:
        missing.append("siyosatdan keyingi davr yo‘q")
    if not missing:
        for (g, a), label in {
            (1.0, 0.0): "tajriba guruhining oldingi davri",
            (1.0, 1.0): "tajriba guruhining keyingi davri",
            (0.0, 0.0): "nazorat guruhining oldingi davri",
            (0.0, 1.0): "nazorat guruhining keyingi davri",
        }.items():
            if cells.get((g, a), 0) == 0:
                missing.append(f"{label} kuzatuvlari yo‘q")
    if missing:
        raise AnalysisError(
            "Farqlar farqi dizayni noto‘g‘ri: " + "; ".join(missing) + ". Ikkala guruh ham siyosatdan oldin "
            "va keyin kuzatilgan bo‘lishi kerak."
        )
    return data, dropped, post_name


def _dummies(s: pd.Series, prefix: str) -> pd.DataFrame:
    return pd.get_dummies(s.astype(str), prefix=prefix, prefix_sep="", drop_first=True, dtype=float)


def _varies_within(data: pd.DataFrame, col: str, by: str) -> bool:
    return bool((data.groupby(by)[col].nunique() > 1).any())


def _fit(y: pd.Series, X: pd.DataFrame, groups: pd.Series | None):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = OLS(y, X)
        if groups is not None:
            return model.fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(groups)[0]}, use_t=True)
        return model.fit(cov_type="HC1", use_t=True)


def _design(
    data: pd.DataFrame, p: DidParams, did_term: str, post_name: str
) -> tuple[pd.DataFrame, list[str]]:
    """Regressors (const first) and the names of the reported terms (dummies are not reported)."""
    X = pd.DataFrame({"const": 1.0, did_term: data["_did"]}, index=data.index)
    # with fixed effects a group (period) indicator constant within each entity (period) is absorbed
    if not p.fixed_effects or _varies_within(data, "_treated", p.entity):
        X[p.treated] = data["_treated"]
    if not p.fixed_effects or _varies_within(data, "_post", p.time):
        X[post_name] = data["_post"]
    for c in p.controls:
        X[c] = data[c]
    # under fixed effects the constant is the baseline entity and period: not reported
    reported = [c for c in X.columns if not (p.fixed_effects and c == "const")]
    if p.fixed_effects:
        X = pd.concat([X, _dummies(data[p.entity], "_obyekt_"), _dummies(data[p.time], "_vaqt_")], axis=1)
    return X, reported


def _period_means(data: pd.DataFrame, p: DidParams) -> tuple[list[list], list[Series], object | None]:
    """Mean outcome of both groups per period; phase «keyin» once the treated group is in the post period."""
    rows, first_post = [], None
    treated_y: list[float | None] = []
    control_y: list[float | None] = []
    periods = sorted(pd.unique(data[p.time]))
    for t in periods:
        at = data[data[p.time] == t]
        tr, co = at[at["_treated"] == 1], at[at["_treated"] == 0]
        post = bool(len(tr) and tr["_post"].mean() > 0)
        if post and first_post is None:
            first_post = t
        m_t = clean_float(tr[p.y].mean()) if len(tr) else None
        m_c = clean_float(co[p.y].mean()) if len(co) else None
        diff = clean_float(m_t - m_c) if m_t is not None and m_c is not None else None
        rows.append([_period(t), "keyin" if post else "oldin", m_t, m_c, diff])
        treated_y.append(m_t)
        control_y.append(m_c)
    x = [_period(t) for t in periods]
    series = [
        Series(name=GROUP_UZ[1], x=x, y=treated_y),
        Series(name=GROUP_UZ[0], x=x, y=control_y),
    ]
    return rows, series, first_post


def _period(t):
    f = float(t)
    return int(f) if f.is_integer() else f


def _pre_trend(data: pd.DataFrame, p: DidParams, first_post) -> list | None:
    """Differential linear trend of the treated group before the policy (y on group, period dummies and
    treated × time, pre-period rows only). None when fewer than two pre-periods are observed."""
    if first_post is None:
        return None
    pre = data[data[p.time] < first_post]
    if pre[p.time].nunique() < 2 or pre["_treated"].nunique() < 2:
        return None
    t0 = float(pre[p.time].min())
    X = pd.DataFrame({"const": 1.0, "_treated": pre["_treated"]}, index=pre.index)
    X["_trend"] = pre["_treated"] * (pre[p.time].astype(float) - t0)
    X = pd.concat([X, _dummies(pre[p.time], "_vaqt_")], axis=1)
    if np.linalg.matrix_rank(X.to_numpy()) < X.shape[1]:
        return None
    res = _fit(pre[p.y], X, pre[p.entity] if p.entity else None)
    pv = float(res.pvalues["_trend"])
    return [
        "Oldingi davrlarda farqli chiziqli trend",
        clean_float(res.params["_trend"]),
        clean_float(res.bse["_trend"]),
        clean_float(pv),
        int(pre[p.time].nunique()),
        "H0 rad etildi: trendlar farq qiladi" if pv < ALPHA else "H0 rad etilmadi: farqli trend aniqlanmadi",
    ]


def _staggered(data: pd.DataFrame, p: DidParams) -> bool:
    """Treated entities whose post period starts at different times."""
    if not (p.entity and p.time):
        return False
    tr = data[(data["_treated"] == 1) & (data["_post"] == 1)]
    if tr.empty:
        return False
    return tr.groupby(p.entity)[p.time].min().nunique() > 1


def did(df: pd.DataFrame, p: DidParams) -> AnalysisResult:
    data, dropped, post_name = _prepare(df, p)
    did_term, did_label = DID_TERM, f"{p.treated} × {post_name}"
    X, reported = _design(data, p, did_term, post_name)
    if np.linalg.matrix_rank(X.to_numpy()) < X.shape[1]:
        raise AnalysisError(
            "Regressorlar chiziqli bog‘liq (masalan, nazorat o‘zgaruvchisi guruh yoki davr belgisini "
            "takrorlaydi): modelni baholab bo‘lmaydi. Nazorat o‘zgaruvchilarini kamaytiring."
        )
    n, k = X.shape
    if n - k < 2:
        raise AnalysisError(f"Kuzatuvlar juda kam: {n} kuzatuv va {k} ta regressor.")
    groups = data[p.entity] if p.entity else None
    res = _fit(data[p.y], X, groups)
    ci = res.conf_int()
    table = coef_table(
        res.params[reported],
        res.bse[reported],
        res.tvalues[reported],
        res.pvalues[reported],
        ci.loc[reported],
    )
    coef, se, pv = float(res.params[did_term]), float(res.bse[did_term]), float(res.pvalues[did_term])
    lo, hi = (float(v) for v in ci.loc[did_term])

    means = data.groupby(["_treated", "_post"])[p.y].mean()
    m = {key: float(v) for key, v in means.items()}
    change_t, change_c = m[(1.0, 1.0)] - m[(1.0, 0.0)], m[(0.0, 1.0)] - m[(0.0, 0.0)]
    did_rows = [
        [GROUP_UZ[1], clean_float(m[(1.0, 0.0)]), clean_float(m[(1.0, 1.0)]), clean_float(change_t)],
        [GROUP_UZ[0], clean_float(m[(0.0, 0.0)]), clean_float(m[(0.0, 1.0)]), clean_float(change_c)],
        [
            "Farq (tajriba − nazorat)",
            clean_float(m[(1.0, 0.0)] - m[(0.0, 0.0)]),
            clean_float(m[(1.0, 1.0)] - m[(0.0, 1.0)]),
            clean_float(change_t - change_c),
        ],
    ]
    tables = [
        table,
        Table(name="did_means", columns=["group", "pre_mean", "post_mean", "change"], rows=did_rows),
    ]
    series: list[Series] = []
    summary: dict = {
        "did_term": did_label,
        "did_coef": clean_float(coef),
        "did_std_err": clean_float(se),
        "did_p_value": clean_float(pv),
        "did_ci_low": clean_float(lo),
        "did_ci_high": clean_float(hi),
        "n_obs": int(n),
        "fixed_effects": "obyekt va vaqt" if p.fixed_effects else "yo‘q",
        "cov_type": "klaster (obyekt)" if groups is not None else "HC1",
        "r_squared": clean_float(res.rsquared),
        "confidence": 0.95,
        "alpha": ALPHA,
    }
    significant = pv < ALPHA
    notes = [
        (
            "Model: ikki yo‘nalishli fixed effects (obyekt va davr effektlari, dummy o‘zgaruvchilar "
            f"bilan) va {did_term} = {did_label}."
            if p.fixed_effects
            else f"Model: y = a + b·{p.treated} + c·({post_name}) + δ·{did_term}, {did_term} = {did_label}"
            + (" + nazorat o‘zgaruvchilari" if p.controls else "")
            + " (OLS)."
        ),
        f"Farqlar farqi bahosi δ = {coef:.4g} (p = {pv:.4g}): "
        + (
            "5% darajada ahamiyatli — siyosatdan keyin tajriba guruhida natija nazorat guruhiga nisbatan "
            "shuncha o‘zgargan."
            if significant
            else "5% darajada ahamiyatsiz — siyosat ta’siri aniqlanmadi."
        ),
        "δ ni siyosatning sababiy ta’siri deb talqin qilish parallel trendlar farazi bajarilganda o‘rinli: "
        "siyosat bo‘lmaganda ikki guruh natijasi bir xil sur’atda o‘zgargan bo‘lardi. Bu farazni isbotlab "
        "bo‘lmaydi; davrlar bo‘yicha o‘rtachalar jadvali va grafigida oldingi davrlarni solishtiring.",
        "Jadvaldagi 2×2 o‘rtachalar — nazorat o‘zgaruvchilarisiz xom o‘rtachalar; ularning farqlar farqi "
        "δ ga faqat nazorat o‘zgaruvchilari va fixed effects bo‘lmaganda teng.",
    ]
    if p.fixed_effects:
        absorbed = [c for c in (p.treated, post_name) if c not in reported]
        if absorbed:
            notes.append(
                f"{', '.join(absorbed)} fixed effects ga singib ketdi (obyekt yoki davr ichida o‘zgarmaydi), "
                "shuning uchun alohida koeffitsienti yo‘q."
            )
    if groups is not None:
        n_clusters = int(groups.nunique())
        treated_clusters = int(data.loc[data["_treated"] == 1, p.entity].nunique())
        summary.update(
            clusters=n_clusters,
            treated_entities=treated_clusters,
            control_entities=int(data.loc[data["_treated"] == 0, p.entity].nunique()),
        )
        notes.append(
            f"Standart xatolar obyektlar («{p.entity}») bo‘yicha klasterlangan (CR1, t taqsimoti G − 1 "
            "erkinlik darajasi bilan): obyekt ichidagi avtokorrelyatsiya va geteroskedastiklikka chidamli."
        )
        if n_clusters < FEW_CLUSTERS or treated_clusters < FEW_TREATED_CLUSTERS:
            notes.append(
                f"Klasterlar soni kam (jami {n_clusters}, tajriba guruhida {treated_clusters}): "
                "klasterlangan standart xatolar va p-qiymatlar taxminiy, haqiqiy noaniqlik kattaroq "
                "bo‘lishi mumkin."
            )
        if _varies_within(data, "_treated", p.entity):
            notes.append(
                f"«{p.treated}» bir obyekt ichida o‘zgaradi: guruh belgisi odatda obyekt uchun doimiy "
                "bo‘ladi (siyosatni qo‘llagan obyektlar = 1). Ehtimol bu ustun allaqachon treated × post — "
                "tekshiring."
            )
    else:
        notes.append(
            "Obyekt ustuni berilmagan: standart xatolar faqat geteroskedastiklikka chidamli (HC1), "
            "klasterlanmagan. Panel ma’lumotda obyekt ustunini kiriting — aks holda p-qiymat haddan tashqari "
            "kichik bo‘lishi mumkin (Bertrand, Duflo, Mullainathan 2004)."
        )
    if p.time:
        period_rows, series, first_post = _period_means(data, p)
        tables.append(
            Table(
                name="group_means",
                columns=["period", "phase", "treated_mean", "control_mean", "difference"],
                rows=period_rows,
            )
        )
        pre_periods = sum(1 for r in period_rows if r[1] == "oldin")
        summary.update(periods=len(period_rows), pre_periods=pre_periods)
        trend = _pre_trend(data, p, first_post)
        if trend is not None:
            tables.append(
                Table(
                    name="pre_trend",
                    columns=["test", "coef", "std_err", "p_value", "periods", "conclusion"],
                    rows=[trend],
                )
            )
            summary.update(pre_trend_p_value=trend[3])
            notes.append(
                "Parallel trendlar tekshiruvi: siyosatdan oldingi davrlarda tajriba guruhining nazorat "
                "guruhiga nisbatan qo‘shimcha chiziqli trendi baholandi. H0: oldingi davrlarda trendlar "
                "bir xil. "
                + (
                    "H0 rad etildi — parallel trendlar farazi shubhali, δ ni ehtiyotkorlik bilan talqin "
                    "qiling."
                    if trend[3] is not None and trend[3] < ALPHA
                    else "H0 rad etilmadi — lekin bu parallel trendlarni isbotlamaydi (test kuchi past "
                    "bo‘lishi mumkin)."
                )
            )
        else:
            notes.append(
                "Siyosatdan oldingi davrlar ikkitadan kam: parallel trendlarni ma’lumotda tekshirib "
                "bo‘lmaydi."
            )
    else:
        notes.append(
            "Vaqt ustuni berilmagan: davrlar bo‘yicha o‘rtachalar va parallel trendlar tekshirilmadi."
        )
    if _staggered(data, p):
        notes.append(
            "Tajriba guruhidagi obyektlarda siyosat turli davrlarda boshlangan (bosqichma-bosqich joriy "
            "etish): bunda ikki yo‘nalishli fixed effects bahosi noto‘g‘ri bo‘lishi mumkin "
            "(Goodman-Bacon 2021). "
            "Callaway–Sant’Anna usuli bu versiyada yo‘q — natijani ehtiyotkorlik bilan talqin qiling."
        )
    return AnalysisResult(
        tool="did",
        summary=summary,
        tables=tables,
        series=series,
        notes=notes,
        n_obs=int(n),
        dropped_rows=dropped,
    )
