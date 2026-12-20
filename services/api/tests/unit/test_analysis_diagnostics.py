"""Golden tests of the model diagnostics (overnight sprint, Team B).

Every statistic is recomputed here by hand with numpy/scipy from its textbook formula, independently of the
statsmodels helpers the tools call. Published reference: Hausman test on the Grunfeld data (10 firms),
Baltagi, Econometric Analysis of Panel Data (5th ed., 2013), sec. 4.3.1, example 1: m1 = 2.33 (χ²(2)); also
reproduced by R plm `phtest` (plm's inst/tests/test_phtest_Hausman_regression.R). The p-value 0.3119 is
χ²(2) upper tail at 2.33, i.e. exp(−2.33/2).
"""

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from scipy import stats
from statsmodels.tsa.arima.model import ARIMA

from app.analysis.diagnostics import condition_number, ljung_box, ljung_box_lags
from app.analysis.forecast import naive_sigma
from app.analysis.numbers import check_numbers
from app.analysis.tools import run_tool
from app.analysis.types import AnalysisError, result_numbers

LONGLEY_X = ["GNPDEFL", "GNP", "UNEMP", "ARMED", "POP", "YEAR"]


def table(res, name):
    return next(t for t in res.tables if t.name == name)


def diag_row(res, prefix):
    return next(r for r in table(res, "diagnostics").rows if r[0].startswith(prefix))


@pytest.fixture(scope="module")
def longley():
    return sm.datasets.longley.load_pandas().data


@pytest.fixture(scope="module")
def hetero():
    """Cross-section whose error variance grows with x (Breusch–Pagan must reject)."""
    rng = np.random.default_rng(7)
    x1 = rng.uniform(1, 10, 200)
    x2 = rng.normal(0, 1, 200)
    y = 1 + 0.5 * x1 - 0.3 * x2 + rng.normal(0, 1, 200) * x1
    return pd.DataFrame({"y": y, "x1": x1, "x2": x2})


def _ols_resid(df, y, xs):
    X = np.column_stack([np.ones(len(df)), df[xs].to_numpy()])
    beta, *_ = np.linalg.lstsq(X, df[y].to_numpy(), rcond=None)
    return df[y].to_numpy() - X @ beta, X


def _hand_bp(e, X):
    """Koenker's studentized LM: n·R² of the regression of e² on X (with intercept)."""
    u = e**2
    g, *_ = np.linalg.lstsq(X, u, rcond=None)
    fit = X @ g
    r2 = 1 - np.sum((u - fit) ** 2) / np.sum((u - u.mean()) ** 2)
    lm = len(e) * r2
    k = X.shape[1] - 1
    return lm, k, stats.chi2.sf(lm, k)


def _hand_jb(e):
    d = e - e.mean()
    m2, m3, m4 = np.mean(d**2), np.mean(d**3), np.mean(d**4)
    s, k = m3 / m2**1.5, m4 / m2**2
    jb = len(e) / 6 * (s**2 + (k - 3) ** 2 / 4)
    return jb, stats.chi2.sf(jb, 2)


def _hand_q(e, lags):
    d = e - e.mean()
    n = len(e)
    den = np.sum(d**2)
    r = [np.sum(d[k:] * d[:-k]) / den for k in range(1, lags + 1)]
    return n * (n + 2) * sum(rk**2 / (n - k) for k, rk in enumerate(r, start=1))


@pytest.mark.parametrize("data,y,xs", [("longley", "TOTEMP", LONGLEY_X), ("hetero", "y", ["x1", "x2"])])
def test_breusch_pagan_and_jarque_bera_match_hand_formulas(request, data, y, xs):
    df = request.getfixturevalue(data)
    res = run_tool("ols", df, {"y": y, "x": xs, "robust": "none"})
    e, X = _ols_resid(df, y, xs)
    lm, k, p = _hand_bp(e, X)
    bp = diag_row(res, "Breusch–Pagan")
    assert bp[1] == pytest.approx(lm, rel=1e-7) and bp[2] == k and bp[3] == pytest.approx(p, rel=1e-6)
    jb, jp = _hand_jb(e)
    row = diag_row(res, "Jarque–Bera")
    assert row[1] == pytest.approx(jb, rel=1e-7) and row[2] == 2 and row[3] == pytest.approx(jp, rel=1e-6)
    assert table(res, "diagnostics").columns == ["test", "statistic", "df", "p_value", "conclusion"]


def test_vif_and_condition_number_match_correlation_matrix(longley):
    res = run_tool("ols", longley, {"y": "TOTEMP", "x": LONGLEY_X, "robust": "none"})
    corr = np.corrcoef(longley[LONGLEY_X].to_numpy(), rowvar=False)
    expected_vif = np.diag(np.linalg.inv(corr))  # VIF_j = 1 / (1 − R²_j) = (R⁻¹)_jj
    got = {r[0]: r[1] for r in table(res, "vif").rows}
    for name, v in zip(LONGLEY_X, expected_vif, strict=True):
        assert got[name] == pytest.approx(v, rel=1e-6), name
    eig = np.linalg.eigvalsh(corr)
    assert res.summary["condition_number"] == pytest.approx(np.sqrt(eig.max() / eig.min()), rel=1e-6)
    assert res.summary["condition_number"] > 30
    assert any(n.startswith("Shart soni") for n in res.notes)
    assert res.tables[0].name == "coefficients"  # first table unchanged (hypothesis verdict, charts)


def test_condition_number_is_not_flagged_for_uncorrelated_regressors():
    rng = np.random.default_rng(1)
    x = rng.normal(100, 1, size=(500, 3))  # large means must not matter (no intercept collinearity)
    assert condition_number(x) < 1.5
    assert condition_number(x[:, :1]) is None


def test_heteroskedasticity_note_depends_on_standard_errors(hetero):
    plain = run_tool("ols", hetero, {"y": "y", "x": ["x1", "x2"], "robust": "none"})
    robust = run_tool("ols", hetero, {"y": "y", "x": ["x1", "x2"], "robust": "HC1"})
    assert diag_row(plain, "Breusch–Pagan")[4].startswith("H0 rad etildi")
    assert any("Breusch–Pagan" in n and "robust (HC1 yoki HC3)" in n for n in plain.notes)
    assert any("Breusch–Pagan" in n and "robust (HC1)" in n and "chidamli" in n for n in robust.notes)
    # the diagnostic itself does not depend on the covariance choice
    assert diag_row(plain, "Breusch–Pagan")[1] == pytest.approx(diag_row(robust, "Breusch–Pagan")[1])


def test_single_regressor_has_no_vif_table(hetero):
    res = run_tool("ols", hetero, {"y": "y", "x": ["x1"]})
    assert "vif" not in {t.name for t in res.tables} and "condition_number" not in res.summary


@pytest.mark.parametrize(
    "frame,params,msg",
    [
        (pd.DataFrame({"y": [3.0] * 10, "x": np.arange(10.0)}), {"y": "y", "x": ["x"]}, "o‘zgarmas"),
        (pd.DataFrame({"y": np.arange(10.0), "x": [1.0] * 10}), {"y": "y", "x": ["x"]}, "O‘zgarmas"),
        (
            pd.DataFrame({"y": np.arange(10.0), "x": [1.0, np.inf, *range(8)]}),
            {"y": "y", "x": ["x"]},
            "Cheksiz",
        ),
    ],
)
def test_degenerate_ols_inputs_are_uzbek_errors(frame, params, msg):
    with pytest.raises(AnalysisError, match=msg):
        run_tool("ols", frame, params)


@pytest.fixture(scope="module")
def grunfeld():
    df = sm.datasets.grunfeld.load_pandas().data
    df = df[df["firm"] != "American Steel"].copy()
    df["year"] = df["year"].astype(int)
    return df


def test_hausman_matches_published_grunfeld_value(grunfeld):
    res = run_tool(
        "panel", grunfeld, {"y": "invest", "x": ["value", "capital"], "entity": "firm", "time": "year"}
    )
    assert res.summary["hausman_stat"] == pytest.approx(2.33, abs=0.005)
    assert res.summary["hausman_p"] == pytest.approx(0.3119, abs=0.0005)
    assert res.summary["preferred_model"] == "re"
    assert any("Hausman testi klassik shaklda" in n for n in res.notes)
    assert any("Klasterlar (obyektlar) soni kam (10 < 20)" in n for n in res.notes)


def test_panel_time_invariant_regressor_is_an_uzbek_error():
    rng = np.random.default_rng(2)
    df = pd.DataFrame(
        {
            "e": np.repeat(list("abcd"), 5),
            "t": np.tile(np.arange(5), 4),
            "y": rng.normal(size=20),
            "area": np.repeat([1.0, 2.0, 3.0, 4.0], 5),
        }
    )
    with pytest.raises(AnalysisError, match="singib ketdi"):
        run_tool("panel", df, {"y": "y", "x": ["area"], "entity": "e", "time": "t"})


@pytest.fixture(scope="module")
def drifting():
    rng = np.random.default_rng(3)
    return np.cumsum(rng.normal(0.8, 1, 25)) + 10


def test_naive_interval_equals_random_walk_ml_interval(drifting):
    """Naive band = ARIMA(0,1,0) without drift (statsmodels ML): σ² = Σe²/(T−1), not the demeaned variance."""
    df = pd.DataFrame({"t": np.arange(2000, 2025), "v": drifting})
    res = run_tool("forecast", df, {"value": "v", "time": "t", "horizon": 3, "method": "naive"})
    rw = ARIMA(drifting, order=(0, 1, 0), trend="n").fit()
    ci = rw.get_forecast(3).conf_int(alpha=0.05)
    rows = table(res, "forecast").rows
    for (_, _, lo, hi), (elo, ehi) in zip(rows, ci, strict=True):
        assert lo == pytest.approx(elo, rel=1e-5) and hi == pytest.approx(ehi, rel=1e-5)
    # the previous formula (np.std of the differences) gave a band ~12% too narrow on this drifting series
    assert naive_sigma(drifting) / np.std(np.diff(drifting), ddof=1) > 1.1


def test_holdout_accuracy_matches_hand_computation(drifting):
    df = pd.DataFrame({"v": drifting})
    res = run_tool("forecast", df, {"value": "v", "horizon": 5, "method": "naive"})
    test_n = res.summary["holdout"]
    train, test = drifting[:-test_n], drifting[-test_n:]
    e = train[-1] - test
    row = table(res, "holdout").rows[0]
    assert table(res, "holdout").columns == ["model", "mae", "rmse", "mape_pct"]
    assert row[0] == "naive"
    assert row[1] == pytest.approx(np.mean(np.abs(e)), rel=1e-12)
    assert row[2] == pytest.approx(np.sqrt(np.mean(e**2)), rel=1e-12)
    assert row[3] == pytest.approx(np.mean(np.abs(e / test)) * 100, rel=1e-12)
    assert res.summary["mae_naive"] == row[1]


def test_mape_is_undefined_when_holdout_has_zero():
    v = np.array([3.0, 1, 4, 1, 5, 9, 2, 6, 5, 3, 0, 2], dtype=float)
    res = run_tool("forecast", pd.DataFrame({"v": v}), {"value": "v", "horizon": 2, "method": "naive"})
    assert table(res, "holdout").rows[0][3] is None
    assert any("MAPE aniqlanmagan" in n for n in res.notes)


def test_ljung_box_on_naive_residuals_matches_hand_q(drifting):
    df = pd.DataFrame({"v": drifting})
    res = run_tool("forecast", df, {"value": "v", "horizon": 3, "method": "naive"})
    e = np.diff(drifting)
    lags = ljung_box_lags(len(e), 0)
    q = _hand_q(e, lags)
    row = diag_row(res, "Ljung–Box")
    assert row[0].endswith(f"lag {lags}") and row[2] == lags
    assert row[1] == pytest.approx(q, rel=1e-8)
    assert row[3] == pytest.approx(stats.chi2.sf(q, lags), rel=1e-6)


def test_ljung_box_on_arima_residuals_uses_arma_degrees_of_freedom():
    rng = np.random.default_rng(11)
    e = rng.normal(size=60)
    y = np.zeros(60)
    for t in range(1, 60):
        y[t] = 0.6 * y[t - 1] + e[t]
    res = run_tool("forecast", pd.DataFrame({"v": y + 50}), {"value": "v", "horizon": 3, "method": "arima"})
    order = tuple(int(c) for c in res.summary["model"].removeprefix("ARIMA").strip("()").split(","))
    fit = ARIMA(y + 50, order=order, trend="c" if order[1] == 0 else "t").fit()
    resid = np.asarray(fit.resid)[fit.loglikelihood_burn :]
    arma_df = order[0] + order[2]
    lags = ljung_box_lags(len(resid), arma_df)
    row = diag_row(res, "Ljung–Box")
    assert row[2] == lags - arma_df
    assert row[1] == pytest.approx(_hand_q(resid, lags), rel=1e-4)


def test_ljung_box_rejects_autocorrelated_residuals():
    rng = np.random.default_rng(5)
    d = np.zeros(80)
    for t in range(1, 80):
        d[t] = 0.8 * d[t - 1] + rng.normal()
    row = ljung_box(d)
    assert row[3] < 0.001 and row[4].startswith("H0 rad etildi")
    df = pd.DataFrame({"v": np.cumsum(d) + 100})
    res = run_tool("forecast", df, {"value": "v", "horizon": 3, "method": "naive"})
    assert any("avtokorrelyatsiya qolgan" in n for n in res.notes)


def test_new_diagnostic_numbers_pass_the_ai_number_check(longley, drifting):
    """Every number an interpretation may quote from the new diagnostics is in the computed result."""
    ols = run_tool("ols", longley, {"y": "TOTEMP", "x": LONGLEY_X, "robust": "none"})
    bp, jb = diag_row(ols, "Breusch–Pagan"), diag_row(ols, "Jarque–Bera")
    vif_gnp = next(r[1] for r in table(ols, "vif").rows if r[0] == "GNP")
    text = (
        f"Breusch–Pagan statistikasi {bp[1]:.3f}, p = {bp[3]:.3f}; Jarque–Bera p = {jb[3]:.2f}. "
        f"GNP uchun VIF {vif_gnp:.1f}, shart soni {ols.summary['condition_number']:.1f}."
    )
    check = check_numbers(text, result_numbers(ols), ols.notes)
    assert check.unverified == [] and check.checked == 5
    fc = run_tool("forecast", pd.DataFrame({"v": drifting}), {"value": "v", "horizon": 3, "method": "naive"})
    lb, hold = diag_row(fc, "Ljung–Box"), table(fc, "holdout").rows[0]
    text = f"Ljung–Box Q = {lb[1]:.2f} (p = {lb[3]:.3f}); RMSE {hold[2]:.2f}, MAPE {hold[3]:.1f}%."
    assert check_numbers(text, result_numbers(fc), fc.notes).unverified == []
    assert check_numbers("Q = 123.45", result_numbers(fc), fc.notes).unverified == ["123.45"]


@pytest.mark.parametrize("hc", ["HC1", "HC3"])
def test_robust_inference_uses_t_distribution_like_stata(longley, hc):
    """HC p-values and 95% intervals from t(n − k) (Stata `regress, vce(robust)`, R `coeftest(vcovHC)`).

    Hand sandwich: (X'X)⁻¹ X' diag(w·e²) X (X'X)⁻¹ with HC1 w = n/(n−k), HC3 w = 1/(1−h)². Before the fix the
    p-values came from the normal distribution — smaller than the reference on this 16-row sample.
    """
    xs = ["GNPDEFL", "UNEMP", "ARMED"]
    res = run_tool("ols", longley, {"y": "TOTEMP", "x": xs, "robust": hc})
    e, X = _ols_resid(longley, "TOTEMP", xs)
    n, k = X.shape
    xtx_inv = np.linalg.inv(X.T @ X)
    if hc == "HC1":
        w = np.full(n, n / (n - k))
    else:
        h = np.einsum("ij,jk,ik->i", X, xtx_inv, X)
        w = 1 / (1 - h) ** 2
    cov = xtx_inv @ (X.T * (w * e**2)) @ X @ xtx_inv
    beta = xtx_inv @ X.T @ longley["TOTEMP"].to_numpy()
    se = np.sqrt(np.diag(cov))
    tq = stats.t.ppf(0.975, n - k)
    rows = res.tables[0].rows
    assert res.tables[0].columns[3] == "t"
    for row, b, s in zip(rows, beta, se, strict=True):
        assert row[1] == pytest.approx(b, rel=1e-7) and row[2] == pytest.approx(s, rel=1e-7)
        assert row[4] == pytest.approx(2 * stats.t.sf(abs(b / s), n - k), rel=1e-6)
        assert row[5] == pytest.approx(b - tq * s, rel=1e-7) and row[6] == pytest.approx(b + tq * s, rel=1e-7)
        assert row[4] > 2 * stats.norm.sf(abs(b / s))  # the old normal-based p-value was too small
