"""Independent checks of the analysis tools (overnight QA, complements tests/unit/test_analysis_golden.py).

Every expected value here comes from a published reference or from a separate computation written in this
file with numpy/scipy formulas — never from the tool's own output and never from the library function the tool
calls for the same quantity (statsmodels OLS, linearmodels panel, scipy.stats.pearsonr/spearmanr):

- NIST StRD Longley certified values (coefficients, SE, R², residual SS, F):
  https://www.itl.nist.gov/div898/strd/lls/data/Longley.shtml
- Anscombe (1973), "Graphs in Statistical Analysis", The American Statistician 27(1):17–21,
  https://doi.org/10.1080/00031305.1973.10478966 — mean x = 9, var x = 11, mean y ≈ 7.50, r ≈ 0.816.
- Grunfeld, 10 firms (Baltagi, Econometric Analysis of Panel Data): FE within and Swamy–Arora RE written out
  below; the same numbers are printed by Stata `xtreg, fe` / `xtreg, re` / `hausman fe re` on
  `webuse grunfeld` (FE SE .0118567/.0173545, RE SE 28.89893/.0104927/.0171805, chi2(2) = 2.33, p = 0.3119).
  Hausman chi2(2) = 2.33, Prob>chi2 = 0.3119 is shown in Statalist posts with this exact setup:
  https://www.stata.com/statalist/archive/2010-07/msg00165.html ,
  https://stata.com/statalist/archive/2003-10/msg00057.html ; R plm reproduces 2.33 from Baltagi's textbook:
  https://rdrr.io/cran/plm/src/inst/tests/test_phtest_Hausman_regression.R .
  The standard errors above were not re-checked against a Stata listing; they are asserted
  through the separate numpy computation in this file.
- HC1/HC3 sandwich formulas: MacKinnon & White (1985), https://doi.org/10.1016/0304-4076(85)90158-7
"""

import math

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from scipy import stats

from app.analysis.tools import run_tool

# ------------------------------------------------------------------ OLS (NIST Longley)

LONGLEY_X = ["GNPDEFL", "GNP", "UNEMP", "ARMED", "POP", "YEAR"]
NIST = {
    "const": (-3482258.63459582, 890420.383607373),
    "GNPDEFL": (15.0618722713733, 84.9149257747669),
    "GNP": (-0.358191792925910e-01, 0.334910077722432e-01),
    "UNEMP": (-2.02022980381683, 0.488399681651699),
    "ARMED": (-1.03322686717359, 0.214274163161675),
    "POP": (-0.511041056535807e-01, 0.226073200069370),
    "YEAR": (1829.15146461355, 455.478499142212),
}
NIST_R2 = 0.995479004577296
NIST_RSS = 836424.055505915
NIST_F = 330.285339234588
N_LONGLEY, K_LONGLEY = 16, 7  # observations, parameters incl. constant


def table(result, name):
    t = next(t for t in result.tables if t.name == name)
    return {r[0]: dict(zip(t.columns, r, strict=True)) for r in t.rows}


@pytest.fixture(scope="module")
def longley():
    return sm.datasets.longley.load_pandas().data


@pytest.fixture(scope="module")
def longley_numpy(longley):
    X = np.column_stack([np.ones(len(longley)), longley[LONGLEY_X].to_numpy(float)])
    y = longley["TOTEMP"].to_numpy(float)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return X, y, beta, y - X @ beta


def test_ols_fit_statistics_follow_from_nist_certified_values(longley):
    res = run_tool("ols", longley, {"y": "TOTEMP", "x": LONGLEY_X, "robust": "none"})
    s = res.summary
    n, k = N_LONGLEY, K_LONGLEY
    assert s["f_statistic"] == pytest.approx(NIST_F, rel=1e-8)
    assert s["adj_r_squared"] == pytest.approx(1 - (1 - NIST_R2) * (n - 1) / (n - k), rel=1e-9)
    assert s["f_p_value"] == pytest.approx(stats.f.sf(NIST_F, k - 1, n - k), rel=1e-6)
    llf = -n / 2 * (math.log(2 * math.pi) + math.log(NIST_RSS / n) + 1)
    assert s["aic"] == pytest.approx(-2 * llf + 2 * k, rel=1e-9)
    assert s["bic"] == pytest.approx(-2 * llf + math.log(n) * k, rel=1e-9)


def test_ols_t_p_and_confidence_intervals_from_nist_coefficients(longley):
    rows = table(run_tool("ols", longley, {"y": "TOTEMP", "x": LONGLEY_X, "robust": "none"}), "coefficients")
    df = N_LONGLEY - K_LONGLEY
    tcrit = stats.t.ppf(0.975, df)
    for term, (coef, se) in NIST.items():
        r = rows[term]
        assert r["t"] == pytest.approx(coef / se, rel=1e-6), term
        assert r["p_value"] == pytest.approx(2 * stats.t.sf(abs(coef / se), df), rel=1e-5), term
        assert r["ci_low"] == pytest.approx(coef - tcrit * se, rel=1e-6, abs=1e-9), term
        assert r["ci_high"] == pytest.approx(coef + tcrit * se, rel=1e-6, abs=1e-9), term


def test_ols_durbin_watson_from_numpy_residuals(longley, longley_numpy):
    *_, e = longley_numpy
    dw = float(np.sum(np.diff(e) ** 2) / np.sum(e**2))
    res = run_tool("ols", longley, {"y": "TOTEMP", "x": LONGLEY_X, "robust": "none"})
    assert res.summary["durbin_watson"] == pytest.approx(dw, rel=1e-6)
    assert float(e @ e) == pytest.approx(NIST_RSS, rel=1e-7)  # the numpy fit itself is certified


def _sandwich(X, e, kind):
    n, k = X.shape
    bread = np.linalg.inv(X.T @ X)
    if kind == "HC1":
        w = e**2 * n / (n - k)
    else:  # HC3
        h = np.einsum("ij,jk,ik->i", X, bread, X)
        w = e**2 / (1 - h) ** 2
    return bread @ (X.T * w) @ X @ bread


@pytest.mark.parametrize("kind", ["HC1", "HC3"])
def test_ols_robust_standard_errors_match_the_sandwich_formula(longley, longley_numpy, kind):
    X, _, beta, e = longley_numpy
    V = _sandwich(X, e, kind)
    res = run_tool("ols", longley, {"y": "TOTEMP", "x": LONGLEY_X, "robust": kind})
    rows = table(res, "coefficients")
    for i, term in enumerate(["const", *LONGLEY_X]):
        assert rows[term]["std_err"] == pytest.approx(math.sqrt(V[i, i]), rel=1e-6), (kind, term)
    # under robust covariance the overall F is the Wald test of all slopes = 0 with the same V
    R = np.eye(K_LONGLEY)[1:]
    rb = R @ beta
    wald_f = float(rb @ np.linalg.solve(R @ V @ R.T, rb)) / (K_LONGLEY - 1)
    assert res.summary["f_statistic"] == pytest.approx(wald_f, rel=1e-6)


def test_ols_robust_p_values_and_intervals_use_one_reference_distribution(longley):
    """With robust SE statsmodels uses the normal distribution unless use_t=True (Stata/R use t(n−k)).

    Whichever is used, the p-value and the interval of each coefficient must agree with each other.
    See docs/audit/overnight/qa.md (finding for the economic-ai team).
    """
    rows = table(run_tool("ols", longley, {"y": "TOTEMP", "x": LONGLEY_X, "robust": "HC1"}), "coefficients")
    df = N_LONGLEY - K_LONGLEY
    used = set()
    for term, r in rows.items():
        z = r["coef"] / r["std_err"]
        half = (r["ci_high"] - r["ci_low"]) / 2
        if r["p_value"] == pytest.approx(2 * stats.norm.sf(abs(z)), rel=1e-6):
            used.add("normal")
            assert half == pytest.approx(stats.norm.ppf(0.975) * r["std_err"], rel=1e-6), term
        elif r["p_value"] == pytest.approx(2 * stats.t.sf(abs(z), df), rel=1e-6):
            used.add("t")
            assert half == pytest.approx(stats.t.ppf(0.975, df) * r["std_err"], rel=1e-6), term
        else:
            pytest.fail(f"{term}: p-value matches neither the normal nor the t({df}) distribution")
    assert len(used) == 1


# ------------------------------------------------------------------ panel (Grunfeld): FE, RE, Hausman


@pytest.fixture(scope="module")
def grunfeld():
    df = sm.datasets.grunfeld.load_pandas().data
    df = df[df["firm"] != "American Steel"].copy()  # Baltagi's 10 firms
    df["year"] = df["year"].astype(int)
    return df.sort_values(["firm", "year"]).reset_index(drop=True)


@pytest.fixture(scope="module")
def grunfeld_numpy(grunfeld):
    """Within (FE) and Swamy–Arora random effects written out with numpy (balanced panel)."""
    x_cols = ["value", "capital"]
    y = grunfeld["invest"].to_numpy(float)
    X = grunfeld[x_cols].to_numpy(float)
    firm = grunfeld["firm"].to_numpy()
    ybar = grunfeld.groupby("firm")["invest"].transform("mean").to_numpy()
    Xbar = grunfeld.groupby("firm")[x_cols].transform("mean").to_numpy()
    nt, n, k = len(y), len(set(firm)), len(x_cols)
    t = nt // n
    # FE: within transformation, homoskedastic covariance with NT − N − K degrees of freedom
    Xw, yw = X - Xbar, y - ybar
    A = np.linalg.inv(Xw.T @ Xw)
    b_fe = A @ Xw.T @ yw
    e_fe = yw - Xw @ b_fe
    s2_e = float(e_fe @ e_fe) / (nt - n - k)
    V_fe = s2_e * A
    # between regression on firm means: sigma²_1 = T·RSS_b/(N − K − 1); theta = 1 − sqrt(sigma²_e/sigma²_1)
    means = grunfeld.groupby("firm")[["invest", *x_cols]].mean()
    Zb = np.column_stack([np.ones(n), means[x_cols].to_numpy()])
    bb, *_ = np.linalg.lstsq(Zb, means["invest"].to_numpy(), rcond=None)
    eb = means["invest"].to_numpy() - Zb @ bb
    s2_1 = t * float(eb @ eb) / (n - k - 1)
    theta = 1 - math.sqrt(s2_e / s2_1)
    # RE: OLS on quasi-demeaned data, residual variance with NT − K − 1 degrees of freedom
    Zs = np.column_stack([np.full(nt, 1 - theta), X - theta * Xbar])
    ys = y - theta * ybar
    B = np.linalg.inv(Zs.T @ Zs)
    b_re = B @ Zs.T @ ys
    e_re = ys - Zs @ b_re
    V_re = float(e_re @ e_re) / (nt - k - 1) * B
    d = b_fe - b_re[1:]
    h = float(d @ np.linalg.solve(V_fe - V_re[1:, 1:], d))
    groups = [np.flatnonzero(firm == f) for f in dict.fromkeys(firm)]
    meat = sum(np.outer(Xw[g].T @ e_fe[g], Xw[g].T @ e_fe[g]) for g in groups)
    return {
        "b_fe": b_fe,
        "se_fe": np.sqrt(np.diag(V_fe)),
        "b_re": b_re,
        "se_re": np.sqrt(np.diag(V_re)),
        "hausman": h,
        "se_fe_cluster_raw": np.sqrt(np.diag(A @ meat @ A)),
        "n": n,
        "nt": nt,
        "k": k,
    }


PANEL = {"y": "invest", "x": ["value", "capital"], "entity": "firm", "time": "year", "model": "compare"}


def test_panel_fe_re_and_hausman_match_the_numpy_implementation(grunfeld, grunfeld_numpy):
    res = run_tool("panel", grunfeld, {**PANEL, "cov": "unadjusted"})
    ref = grunfeld_numpy
    fe, re = table(res, "coefficients_fe"), table(res, "coefficients_re")
    for i, term in enumerate(["value", "capital"]):
        assert fe[term]["coef"] == pytest.approx(ref["b_fe"][i], rel=1e-8)
        assert fe[term]["std_err"] == pytest.approx(ref["se_fe"][i], rel=1e-6)
    for i, term in enumerate(["const", "value", "capital"]):
        assert re[term]["coef"] == pytest.approx(ref["b_re"][i], rel=1e-6)
        assert re[term]["std_err"] == pytest.approx(ref["se_re"][i], rel=1e-6)
    assert res.summary["hausman_stat"] == pytest.approx(ref["hausman"], rel=1e-6)
    assert res.summary["hausman_p"] == pytest.approx(stats.chi2.sf(ref["hausman"], 2), rel=1e-6)


def test_panel_numbers_agree_with_published_stata_output(grunfeld):
    res = run_tool("panel", grunfeld, {**PANEL, "cov": "unadjusted"})
    fe, re = table(res, "coefficients_fe"), table(res, "coefficients_re")
    fe_se = (fe["value"]["std_err"], fe["capital"]["std_err"])
    assert fe_se == pytest.approx((0.0118567, 0.0173545), rel=1e-5)
    assert (re["const"]["std_err"], re["value"]["std_err"], re["capital"]["std_err"]) == pytest.approx(
        (28.89893, 0.0104927, 0.0171805), rel=1e-5
    )
    assert res.summary["hausman_stat"] == pytest.approx(2.33, abs=0.005)
    assert res.summary["hausman_p"] == pytest.approx(0.3119, abs=5e-5)
    assert res.summary["preferred_model"] == "re"  # p ≥ 0.05


def test_panel_clustered_se_is_the_entity_sandwich_with_a_small_sample_factor(grunfeld, grunfeld_numpy):
    """Cluster-robust FE SE = sqrt(c · diag((X'X)⁻¹ Σ_g X_g'e_g e_g'X_g (X'X)⁻¹)), within-transformed X.

    The factor c is a convention (linearmodels default: NT/(NT−K); Stata: G/(G−1)·(NT−1)/(NT−K)); it must be
    one number for all coefficients, between 1 and the larger of the two. See the report about G/(G−1).
    """
    ref = grunfeld_numpy
    rows = table(run_tool("panel", grunfeld, {**PANEL, "model": "fe", "cov": "clustered"}), "coefficients_fe")
    g, nt, k = ref["n"], ref["nt"], ref["k"]
    c_max = max(nt / (nt - k), g / (g - 1) * (nt - 1) / (nt - k))
    raw = ref["se_fe_cluster_raw"]
    factors = [(rows[term]["std_err"] / raw[i]) ** 2 for i, term in enumerate(["value", "capital"])]
    assert factors[0] == pytest.approx(factors[1], rel=1e-9), "one factor for all coefficients"
    assert 1 - 1e-9 <= factors[0] <= c_max + 1e-9, factors


# ------------------------------------------------------------------ describe and correlation (Anscombe 1973)

ANSCOMBE_X = [10, 8, 13, 9, 11, 14, 6, 4, 12, 7, 5]
ANSCOMBE_Y = {
    "y1": [8.04, 6.95, 7.58, 8.81, 8.33, 9.96, 7.24, 4.26, 10.84, 4.82, 5.68],
    "y2": [9.14, 8.14, 8.74, 8.77, 9.26, 8.10, 6.13, 3.10, 9.13, 7.26, 4.74],
    "y3": [7.46, 6.77, 12.74, 7.11, 7.81, 8.84, 6.08, 5.39, 8.15, 6.42, 5.73],
}


@pytest.fixture(scope="module")
def anscombe():
    return pd.DataFrame({"x": ANSCOMBE_X, **ANSCOMBE_Y})


def _quantile(values, q):
    """Linear interpolation between order statistics (Hyndman & Fan type 7)."""
    v = sorted(values)
    pos = (len(v) - 1) * q
    lo = math.floor(pos)
    return v[lo] + (v[min(lo + 1, len(v) - 1)] - v[lo]) * (pos - lo)


def test_describe_matches_anscombe_and_hand_formulas(anscombe):
    rows = table(run_tool("describe", anscombe, {}), "numeric")
    x = rows["x"]
    assert x["count"] == 11 and x["missing"] == 0
    assert x["mean"] == pytest.approx(9.0, abs=1e-12)  # Anscombe: mean of x = 9
    assert x["std"] == pytest.approx(math.sqrt(11.0), rel=1e-12)  # Anscombe: variance of x = 11
    for col, ys in ANSCOMBE_Y.items():
        r = rows[col]
        assert r["mean"] == pytest.approx(7.50, abs=0.005), col  # Anscombe: mean of y = 7.50
        m = sum(ys) / len(ys)
        assert r["std"] == pytest.approx(math.sqrt(sum((v - m) ** 2 for v in ys) / (len(ys) - 1)), rel=1e-12)
        assert (r["min"], r["max"]) == (min(ys), max(ys))
        for key, q in (("p25", 0.25), ("median", 0.5), ("p75", 0.75)):
            assert r[key] == pytest.approx(_quantile(ys, q), rel=1e-12), (col, key)


def _pearson(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    da, db = a - a.mean(), b - b.mean()
    r = float(da @ db / math.sqrt((da @ da) * (db @ db)))
    t = r * math.sqrt((len(a) - 2) / (1 - r**2))
    return r, float(2 * stats.t.sf(abs(t), len(a) - 2))


def test_pearson_correlation_matches_anscombe_and_the_t_formula(anscombe):
    res = run_tool("correlation", anscombe, {"columns": ["x", "y1", "y2", "y3"]})
    r_tab, p_tab = table(res, "correlation"), table(res, "p_values")
    for col, ys in ANSCOMBE_Y.items():
        r, p = _pearson(ANSCOMBE_X, ys)
        assert r == pytest.approx(0.816, abs=5e-4)  # Anscombe: r = 0.816 in every data set
        assert r_tab["x"][col] == pytest.approx(r, rel=1e-10) and r_tab[col]["x"] == r_tab["x"][col]
        assert p_tab["x"][col] == pytest.approx(p, rel=1e-8)
    assert r_tab["x"]["x"] == 1.0 and p_tab["x"]["x"] is None


def test_spearman_is_pearson_on_average_ranks(anscombe):
    df = anscombe.assign(tied=[1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6])  # ties get average ranks
    res = run_tool("correlation", df, {"columns": ["x", "y3", "tied"], "method": "spearman"})
    r_tab, p_tab = table(res, "correlation"), table(res, "p_values")
    ranks = df[["x", "y3", "tied"]].rank(method="average")
    for a, b in (("x", "y3"), ("x", "tied"), ("y3", "tied")):
        r, p = _pearson(ranks[a], ranks[b])
        assert r_tab[a][b] == pytest.approx(r, rel=1e-10), (a, b)
        assert p_tab[a][b] == pytest.approx(p, rel=1e-8), (a, b)


# ------------------------------------------------------------------ forecast: naive, MAE, interval level


@pytest.fixture(scope="module")
def trend_series():
    rng = np.random.default_rng(20261220)
    return pd.DataFrame({"yil": np.arange(1985, 2025), "v": 100 + np.cumsum(rng.normal(0.8, 2.0, 40))})


def test_naive_forecast_interval_and_holdout_mae_by_hand(trend_series):
    horizon, conf = 4, 0.9
    params = {"value": "v", "time": "yil", "horizon": horizon, "method": "naive", "confidence": conf}
    res = run_tool("forecast", trend_series, params)
    v = trend_series["v"].to_numpy()
    z = stats.norm.ppf(1 - (1 - conf) / 2)
    rows = next(t for t in res.tables if t.name == "forecast").rows
    assert [r[0] for r in rows] == [2025, 2026, 2027, 2028]
    # Formula-independent properties of the random-walk interval: centred on the last value, symmetric,
    # and its half-width grows with sqrt(h) at the z of the requested level. The exact sigma (FPP3 §5.5,
    # the ML sigma of ARIMA(0,1,0)) is asserted by the analysis team's golden test of the naive interval.
    sigma_1 = (rows[0][3] - rows[0][1]) / z
    assert sigma_1 > 0
    for h, (_, mean, lo, hi) in enumerate(rows, start=1):
        assert mean == pytest.approx(v[-1], rel=1e-12)
        assert mean - lo == pytest.approx(hi - mean, rel=1e-10)
        assert hi - mean == pytest.approx(z * sigma_1 * math.sqrt(h), rel=1e-10)
    test_n = max(1, min(horizon, len(v) // 5))
    train, test = v[:-test_n], v[-test_n:]
    assert res.summary["holdout"] == test_n
    assert res.summary["mae_naive"] == pytest.approx(float(np.mean(np.abs(train[-1] - test))), rel=1e-12)
    assert res.summary["better_than_naive"] is False


def test_arima_interval_width_scales_with_the_normal_quantile(trend_series):
    """Gaussian prediction intervals: half-width(95%) / half-width(80%) = z(0.975)/z(0.90) at every step."""
    params = {"value": "v", "time": "yil", "horizon": 3, "method": "arima"}
    wide = run_tool("forecast", trend_series, {**params, "confidence": 0.95}).tables[0].rows
    narrow = run_tool("forecast", trend_series, {**params, "confidence": 0.80}).tables[0].rows
    ratio = stats.norm.ppf(0.975) / stats.norm.ppf(0.90)
    for w, n in zip(wide, narrow, strict=True):
        assert w[1] == pytest.approx(n[1], rel=1e-12)  # same point forecast
        assert w[1] - w[2] == pytest.approx(w[3] - w[1], rel=1e-9)  # symmetric
        assert (w[3] - w[2]) / (n[3] - n[2]) == pytest.approx(ratio, rel=1e-9)
    widths = [w[3] - w[2] for w in wide]
    assert widths == sorted(widths)  # widens with the horizon
