"""Golden tests through EconoAI's own tool functions (stage-3 acceptance).

References (published, independent of the libraries under test):
- NIST StRD "Longley" certified regression values: https://www.itl.nist.gov/div898/strd/lls/data/Longley.shtml
- Grunfeld investment data, 10 firms 1935-1954 (Baltagi, Econometric Analysis of Panel Data, Table 2.1;
  identical to Stata `xtreg` on `webuse grunfeld`). Same values as spikes/03_econometrics/test_golden.py.
The datasets ship with statsmodels (public reference data, used only in tests).
"""

import warnings

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from statsmodels.tsa.stattools import adfuller, kpss

from app.analysis.forecast import d_rule
from app.analysis.timeseries import aic_max_lag
from app.analysis.tools import run_tool

NIST_LONGLEY = {
    "const": (-3482258.63459582, 890420.383607373),
    "GNPDEFL": (15.0618722713733, 84.9149257747669),
    "GNP": (-0.358191792925910e-01, 0.334910077722432e-01),
    "UNEMP": (-2.02022980381683, 0.488399681651699),
    "ARMED": (-1.03322686717359, 0.214274163161675),
    "POP": (-0.511041056535807e-01, 0.226073200069370),
    "YEAR": (1829.15146461355, 455.478499142212),
}
NIST_LONGLEY_R2 = 0.995479004577296

GRUNFELD = {
    "fe": {"value": 0.1101238, "capital": 0.3100653},
    "re": {"const": -57.83441, "value": 0.1097811, "capital": 0.3081130},
    "pooled": {"const": -42.71437, "value": 0.1155622, "capital": 0.2306785},
}


def coefs(result, table_name):
    t = next(t for t in result.tables if t.name == table_name)
    i_coef, i_se = t.columns.index("coef"), t.columns.index("std_err")
    return {r[0]: (r[i_coef], r[i_se]) for r in t.rows}


@pytest.fixture(scope="module")
def longley_df():
    ds = sm.datasets.longley.load_pandas()
    return ds.data


def test_ols_matches_nist_longley(longley_df):
    res = run_tool(
        "ols",
        longley_df,
        {"y": "TOTEMP", "x": ["GNPDEFL", "GNP", "UNEMP", "ARMED", "POP", "YEAR"], "robust": "none"},
    )
    got = coefs(res, "coefficients")
    for term, (coef, se) in NIST_LONGLEY.items():
        assert got[term][0] == pytest.approx(coef, rel=1e-7), term
        assert got[term][1] == pytest.approx(se, rel=1e-7), term
    assert res.summary["r_squared"] == pytest.approx(NIST_LONGLEY_R2, rel=1e-9)
    assert res.n_obs == 16
    assert any("Multikollinearlik" in n for n in res.notes)  # Longley is ill-conditioned on purpose


@pytest.fixture(scope="module")
def grunfeld_df():
    df = sm.datasets.grunfeld.load_pandas().data
    df = df[df["firm"] != "American Steel"].copy()  # statsmodels ships 11 firms; Baltagi uses 10
    df["year"] = df["year"].astype(int)
    assert df["firm"].nunique() == 10 and len(df) == 200
    return df


def test_panel_matches_baltagi_grunfeld(grunfeld_df):
    res = run_tool(
        "panel",
        grunfeld_df,
        {"y": "invest", "x": ["value", "capital"], "entity": "firm", "time": "year", "model": "compare"},
    )
    for kind, expected in GRUNFELD.items():
        got = coefs(res, f"coefficients_{kind}")
        for term, v in expected.items():
            assert got[term][0] == pytest.approx(v, rel=1e-4 if kind == "re" else 1e-5), (kind, term)
    assert res.summary["entities"] == 10 and res.summary["periods"] == 20 and res.n_obs == 200
    # Hausman: computed, valid range. (No published reference value is asserted here.)
    assert res.summary["hausman_df"] == 2 and 0 <= res.summary["hausman_p"] <= 1
    # the FE/RE decision is made by the program and stated in a note (not left to the AI interpretation)
    expected = "fe" if res.summary["hausman_p"] < 0.05 else "re"
    assert res.summary["preferred_model"] == expected
    assert any(n.startswith("Hausman testi p = ") and f"({expected.upper()})" in n for n in res.notes)


def test_panel_time_effects_in_every_model(grunfeld_df):
    """time_effects=True: pooled and RE get period dummies too, so FE/RE/Hausman compare one specification.

    Reference: statsmodels OLS with year dummies (pooled) and with firm + year dummies (two-way FE, LSDV).
    """
    res = run_tool(
        "panel",
        grunfeld_df,
        {
            "y": "invest",
            "x": ["value", "capital"],
            "entity": "firm",
            "time": "year",
            "model": "compare",
            "time_effects": True,
        },
    )
    pooled = sm.OLS.from_formula("invest ~ value + capital + C(year)", grunfeld_df).fit()
    lsdv = sm.OLS.from_formula("invest ~ value + capital + C(firm) + C(year)", grunfeld_df).fit()
    got_pooled, got_fe = coefs(res, "coefficients_pooled"), coefs(res, "coefficients_fe")
    for term in ("value", "capital"):
        assert got_pooled[term][0] == pytest.approx(pooled.params[term], rel=1e-8)
        assert got_fe[term][0] == pytest.approx(lsdv.params[term], rel=1e-8)
    assert set(coefs(res, "coefficients_re")) == {"const", "value", "capital"}  # dummies not shown
    assert set(got_pooled) == {"const", "value", "capital"}
    assert res.summary["hausman_df"] == 2 and 0 <= res.summary["hausman_p"] <= 1
    assert any("Vaqt effektlari barcha modellarga" in n for n in res.notes)


# ------------------------------------------------------------------ ARIMA d by ADF/KPSS (B-04)
# Simulated series of known type with fixed seeds. Expected d follows from the data-generating process
# (stationary AR(1) -> d = 0; random walk, with or without drift -> d = 1), and the test statistics in the
# result must equal statsmodels' adfuller/kpss (constant only, ADF lags by AIC) called here directly.
# 5% critical values (hand-checkable): ADF with a constant ~ -2.89 for n = 120; KPSS (level) 0.463.


def ar1(n: int, phi: float, seed: int, mu: float = 10.0, burn: int = 100) -> np.ndarray:
    rng = np.random.default_rng(seed)
    e = rng.normal(size=n + burn)
    x = np.zeros(n + burn)
    for i in range(1, n + burn):
        x[i] = phi * x[i - 1] + e[i]
    return mu + x[burn:]


def random_walk(n: int, seed: int, drift: float = 0.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return 100 + np.cumsum(drift + rng.normal(size=n))


def arima_run(y: np.ndarray):
    df = pd.DataFrame({"yil": range(1901, 1901 + len(y)), "v": y})
    return run_tool("forecast", df, {"value": "v", "time": "yil", "horizon": 3, "method": "arima"})


def d_table(res) -> dict[str, list]:
    t = next(t for t in res.tables if t.name == "d_selection")
    assert t.columns == ["test", "statistic", "p_value", "lags", "crit_5", "conclusion"]
    return {r[0].split()[0]: r for r in t.rows}


def assert_tests_match_statsmodels(res, y: np.ndarray) -> tuple[float, float]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        adf = adfuller(y, maxlag=aic_max_lag(len(y)), regression="c", autolag="AIC", result_object=True)
        k_stat, k_p, k_lags, k_crit = kpss(y, regression="c", nlags="auto")
    rows = d_table(res)
    assert rows["ADF"][1:5] == pytest.approx([adf.statistic, adf.pvalue, adf.lags, adf.critical_values["5%"]])
    assert rows["KPSS"][1:5] == pytest.approx([k_stat, k_p, k_lags, k_crit["5%"]])
    assert rows["KPSS"][4] == pytest.approx(0.463)
    return adf.pvalue, k_p


def test_arima_d_stationary_ar1_gives_d0():
    y = ar1(120, 0.5, seed=0)
    res = arima_run(y)
    adf_p, kpss_p = assert_tests_match_statsmodels(res, y)
    rows = d_table(res)
    assert rows["ADF"][1] < rows["ADF"][4]  # ADF statistic below its 5% critical value: unit root rejected
    assert rows["KPSS"][1] < 0.463  # KPSS below its 5% critical value: stationarity not rejected
    assert adf_p < 0.05 and kpss_p >= 0.05
    assert res.summary["arima_d"] == 0
    assert res.summary["d_rule"] == "ADF va KPSS: qator statsionar → d = 0"
    assert res.summary["model"].startswith("ARIMA(") and ", 0, " in res.summary["model"]


@pytest.mark.parametrize("drift", [0.0, 0.5], ids=["random_walk", "random_walk_drift"])
def test_arima_d_random_walk_gives_d1(drift):
    y = random_walk(120, seed=0, drift=drift)
    res = arima_run(y)
    adf_p, kpss_p = assert_tests_match_statsmodels(res, y)
    rows = d_table(res)
    assert rows["ADF"][1] > rows["ADF"][4] and rows["KPSS"][1] > 0.463
    assert adf_p >= 0.05 and kpss_p < 0.05
    assert res.summary["arima_d"] == 1
    assert res.summary["d_rule"] == "ADF va KPSS: qator nostatsionar (birlik ildiz) → d = 1"
    assert ", 1, " in res.summary["model"]


def test_arima_d_disagreement_both_reject_is_conservative_d1():
    """Random walk (seed 2) where ADF rejects the unit root but KPSS rejects stationarity: d = 1."""
    y = random_walk(120, seed=2)
    res = arima_run(y)
    adf_p, kpss_p = assert_tests_match_statsmodels(res, y)
    assert adf_p < 0.05 and kpss_p < 0.05
    assert res.summary["arima_d"] == 1
    assert res.summary["d_rule"].startswith("testlar zid (ADF: statsionar, KPSS: nostatsionar)")


def test_arima_d_disagreement_neither_rejects_is_conservative_d1():
    """Short random walk (n = 30, seed 1): neither test rejects its H0 (low power): d = 1."""
    y = random_walk(30, seed=1)
    res = arima_run(y)
    adf_p, kpss_p = assert_tests_match_statsmodels(res, y)
    assert adf_p >= 0.05 and kpss_p >= 0.05
    assert res.summary["arima_d"] == 1
    assert res.summary["d_rule"].startswith("testlar aniq xulosa bermadi")


@pytest.mark.parametrize(
    ("adf_p", "kpss_p", "d"),
    [(0.01, 0.10, 0), (0.50, 0.01, 1), (0.01, 0.01, 1), (0.50, 0.10, 1), (0.049, 0.05, 0), (0.05, 0.10, 1)],
)
def test_d_rule_table(adf_p, kpss_p, d):
    assert d_rule(adf_p, kpss_p)[0] == d


def test_arima_d_short_series_skips_tests_and_uses_d1():
    y = ar1(9, 0.5, seed=0)
    res = arima_run(y)
    assert res.summary["arima_d"] == 1
    assert res.summary["d_rule"].startswith("qator birlik ildiz testlari uchun qisqa (9 < 10)")
    assert all(t.name != "d_selection" for t in res.tables)


def test_arima_d_keys_only_for_arima():
    y = random_walk(40, seed=0)
    df = pd.DataFrame({"yil": range(1901, 1941), "v": y})
    res = run_tool("forecast", df, {"value": "v", "time": "yil", "horizon": 3, "method": "ets"})
    assert "arima_d" not in res.summary and all(t.name != "d_selection" for t in res.tables)
