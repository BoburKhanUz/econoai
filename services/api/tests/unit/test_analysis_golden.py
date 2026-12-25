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
from pydantic import ValidationError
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


# ------------------------------------------------------------------ VAR, impulse responses, Johansen
# Reference values below were produced by other software than the code under test and are copied verbatim:
# - R package `vars` (VAR, VARselect, irf with boot = FALSE) on Δlog(realgdp, realcons, realinv) of the US
#   macrodata (statsmodels' bundled copy, 1959Q1–2009Q3), VAR(2) with a constant. Script and stored output:
#   statsmodels/tsa/vector_ar/tests/var.R and tests/results/vars_results.npz (statsmodels' own test suite).
# - JMulTi (Lütkepohl & Krätzig) on the same macrodata in levels (realcons, realgdp, realinv), VAR(4) with a
#   constant, and its lag search up to 10 lags: statsmodels/tsa/vector_ar/tests/JMulTi_results/
#   macrodata_jmulti_c.txt and macrodata_jmulti_c_lagorder.txt (printed with 3–4 decimals, compared at that
#   precision).
# - Johansen: no published table matches an unrestricted model on the bundled Danish data (Johansen &
#   Juselius 1990 used seasonal dummies), so the statistics are checked against an independent textbook
#   reduced-rank regression in numpy (Johansen 1988; Lütkepohl 2005, ch. 7), and the critical value of the
#   last hypothesis (one common trend, unrestricted constant) against its exact χ²(1) quantiles.

R_VARS_EQS = ["realgdp", "realcons", "realinv"]
R_VARS_TERMS = ["const"] + [f"{c}(t-{i})" for i in (1, 2) for c in R_VARS_EQS]
R_VARS_COEF = [  # rows: R_VARS_TERMS; columns: equations R_VARS_EQS
    [0.0015269723529158544, 0.005459603048402539, -0.02390252088527764],
    [-0.27943473587305184, -0.10046797808205485, -1.97097367379581],
    [0.6750157517485424, 0.2686395525227134, 4.414162326990264],
    [0.033219450793946774, 0.02573872652220415, 0.22547895322388853],
    [0.008221084912580555, -0.12317392770605443, 0.3807858492371746],
    [0.29045762812920883, 0.23249943591732136, 0.8002809175290293],
    [-0.007320907532428127, 0.023503761040979707, -0.12407906157659883],
]
R_VARS_SE = [
    [0.0011190205021849168, 0.0009690469778955306, 0.0058627441569700095],
    [0.169662667084976, 0.14692411307869205, 0.8888923913067142],
    [0.13128502534984174, 0.11368992508162204, 0.6878252130006585],
    [0.02619387125804535, 0.022683312533087908, 0.13723427351570822],
    [0.17352233516355128, 0.15026650017519333, 0.9091138675275061],
    [0.14590394087772843, 0.12634958224138662, 0.7644162686828472],
    [0.02578605367156698, 0.022330151532965133, 0.13509764584216039],
]
R_VARS_CRIT_P2 = {"aic": -27.92933943967129, "hqic": -27.789187688321583, "bic": -27.583016116183746}
R_VARS_ORTH_IRF = {  # impulse -> steps 0..5 -> responses (realgdp, realcons, realinv); Cholesky order = these
    "realgdp": [
        [0.007557357219752236, 0.003948403413668315, 0.02972434157321242],
        [0.0015408726821578582, 0.0010664916255201816, 0.00923575489996933],
        [0.0015874964105555918, 0.0010551760558416706, 0.006102514196485799],
        [0.0007262051539604352, 0.0005562787500837443, 0.003199064883156089],
        [0.0005537000868358786, 0.0003520396722562061, 0.0024372344590635623],
        [0.0003079984190444812, 0.00021674897409108682, 0.0013369479853037147],
    ],
    "realcons": [
        [0.0, 0.005219256972675799, -0.01593559385372415],
        [0.0029937089930834665, 0.000991936965470755, 0.019445506482528015],
        [0.002111631850388755, 0.0013051320985438103, 0.00901674690789421],
        [0.000760821255683657, 0.0006894587307924545, 0.0031531908594739904],
        [0.0006879775935656037, 0.0004452087814044681, 0.0029845646103117077],
        [0.0003908528054047277, 0.00026799713044743445, 0.0017324202804285334],
    ],
    "realinv": [
        [0.0, 0.0, 0.020741992721114832],
        [0.0006890376065674764, 0.0005338724781743238, 0.004676882806534488],
        [0.00017134455810606506, 0.000682084896451223, -0.0005205835547221123],
        [0.0005217378718553543, 0.00030179909990059973, 0.0026650577026759623],
        [0.00034979575853114173, 0.00022249591743758265, 0.0015804716569096742],
        [0.00017738402507880077, 0.00013384975583249413, 0.0007585745605878197],
    ],
}
JMULTI_LEVELS_EQS = ["realcons", "realgdp", "realinv"]
JMULTI_LEVELS_COEF = {  # term -> (coef, std. dev.) per equation realcons, realgdp, realinv
    "const": ([3.263, 17.568, -7.535], [10.803, 18.426, 13.283]),
    "realcons(t-1)": ([1.399, 1.268, 0.936], [0.112, 0.192, 0.138]),
    "realgdp(t-1)": ([-0.238, 0.566, -0.153], [0.089, 0.152, 0.109]),
    "realinv(t-1)": ([0.285, 0.324, 1.159], [0.104, 0.177, 0.128]),
    "realcons(t-4)": ([-0.446, -0.444, -0.117], [0.129, 0.219, 0.158]),
}
# modulus of the roots of the reverse characteristic polynomial (|z| > 1 for a stable VAR)
JMULTI_LEVELS_Z = [
    1.5287,
    1.5287,
    2.1209,
    2.1209,
    4.1522,
    4.1522,
    1.5245,
    1.5245,
    1.0538,
    1.0538,
    1.3179,
    0.9958,
]


def rows_of(result, name):
    t = next(t for t in result.tables if t.name == name)
    return [dict(zip(t.columns, r, strict=True)) for r in t.rows]


@pytest.fixture(scope="module")
def macro():
    return sm.datasets.macrodata.load_pandas().data


@pytest.fixture(scope="module")
def macro_dlog(macro):
    df = np.log(macro[R_VARS_EQS]).diff().dropna().reset_index(drop=True)
    assert len(df) == 202
    return df


def test_var_matches_r_vars_coefficients_and_standard_errors(macro_dlog):
    res = run_tool("var", macro_dlog, {"columns": R_VARS_EQS, "lags": 2, "max_lag": 2})
    got = {(r["equation"], r["term"]): r for r in rows_of(res, "var_coefficients")}
    for i, term in enumerate(R_VARS_TERMS):
        for j, eq in enumerate(R_VARS_EQS):
            assert got[(eq, term)]["coef"] == pytest.approx(R_VARS_COEF[i][j], rel=1e-9), (eq, term)
            assert got[(eq, term)]["std_err"] == pytest.approx(R_VARS_SE[i][j], rel=1e-9), (eq, term)
    assert res.n_obs == 200 and res.summary["lags"] == 2
    lag2 = next(r for r in rows_of(res, "lag_selection") if r["lag"] == 2)
    for name, ref in R_VARS_CRIT_P2.items():
        assert lag2[name] == pytest.approx(ref, rel=1e-10), name
    assert res.summary["aic"] == pytest.approx(R_VARS_CRIT_P2["aic"], rel=1e-10)
    assert res.summary["bic"] == pytest.approx(R_VARS_CRIT_P2["bic"], rel=1e-10)
    assert res.summary["stability"] == "barqaror" and res.summary["max_modulus"] < 1


def test_orthogonalized_irf_matches_r_vars(macro_dlog):
    res = run_tool("irf", macro_dlog, {"columns": R_VARS_EQS, "lags": 2, "horizon": 5})
    got = {(r["impulse"], r["response"], r["step"]): r for r in rows_of(res, "irf")}
    for imp, steps in R_VARS_ORTH_IRF.items():
        for h, responses in enumerate(steps):
            for resp, ref in zip(R_VARS_EQS, responses, strict=True):
                row = got[(imp, resp, h)]
                assert row["value"] == pytest.approx(ref, rel=1e-8, abs=1e-15), (imp, resp, h)
                # the band is value ± z·se with the statsmodels asymptotic se (no published reference value)
                assert row["lower"] <= row["value"] <= row["upper"]
    assert res.summary["ordering"] == "realgdp → realcons → realinv"
    assert len(res.series) == 9 and res.series[0].name == "realgdp → realgdp"


def test_var_levels_match_jmulti_and_are_flagged_unstable(macro):
    """Levels of trending series: JMulTi's root |z| = 0.9958 < 1, so the VAR(4) is not stable."""
    res = run_tool("var", macro[JMULTI_LEVELS_EQS], {"columns": JMULTI_LEVELS_EQS, "lags": 4})
    got = {(r["equation"], r["term"]): r for r in rows_of(res, "var_coefficients")}
    for term, (coefs, ses) in JMULTI_LEVELS_COEF.items():
        for eq, c, s in zip(JMULTI_LEVELS_EQS, coefs, ses, strict=True):
            assert round(got[(eq, term)]["coef"], 3) == pytest.approx(c, abs=1e-9), (eq, term)
            assert round(got[(eq, term)]["std_err"], 3) == pytest.approx(s, abs=1e-9), (eq, term)
    assert res.n_obs == 199
    z = sorted(round(1 / r["modulus"], 4) for r in rows_of(res, "var_stability"))
    assert z == sorted(JMULTI_LEVELS_Z)
    assert res.summary["stability"] == "barqaror emas"
    assert res.summary["max_modulus"] == pytest.approx(1 / 0.9958, abs=1e-3)
    assert any(n.startswith("VAR barqaror emas") for n in res.notes)
    assert any("statsionar bo‘lmasligi mumkin" in n for n in res.notes)  # ADF warning (as Granger)


@pytest.mark.parametrize(("criterion", "expected"), [("aic", 4), ("bic", 2)])
def test_var_lag_order_matches_jmulti_search(macro, criterion, expected):
    """JMulTi, lags of levels searched up to 10 on the common sample (T = 193): AIC 4, HQ 2, SC (BIC) 2."""
    res = run_tool(
        "var", macro[JMULTI_LEVELS_EQS], {"columns": JMULTI_LEVELS_EQS, "max_lag": 10, "criterion": criterion}
    )
    assert res.summary["lags"] == expected and res.summary["max_lag_tested"] == 10
    chosen = {r["lag"]: r["chosen_by"] for r in rows_of(res, "lag_selection")}
    assert chosen[4] == "AIC" and chosen[2] == "BIC, HQIC"


def johansen_textbook(x: np.ndarray, lagged_diffs: int, constant: bool):
    """Reduced-rank regression: Δx_t and x_{t-1} on [1,] Δx_{t-1..t-k}; eigenvalues of S11⁻¹S10S00⁻¹S01."""
    dx = np.diff(x, axis=0)
    t = len(dx) - lagged_diffs
    y0, y1 = dx[lagged_diffs:], x[lagged_diffs:-1]
    z = [dx[lagged_diffs - i : -i] for i in range(1, lagged_diffs + 1)]
    if constant:
        z.insert(0, np.ones((t, 1)))
    z = np.column_stack(z) if z else np.empty((t, 0))

    def resid(a):
        if z.shape[1] == 0:
            return a
        return a - z @ np.linalg.lstsq(z, a, rcond=None)[0]

    r0, r1 = resid(y0), resid(y1)
    s00, s11, s01 = r0.T @ r0 / t, r1.T @ r1 / t, r0.T @ r1 / t
    lam = np.sort(np.linalg.eigvals(np.linalg.solve(s11, s01.T) @ np.linalg.solve(s00, s01)).real)[::-1]
    trace = [-t * np.sum(np.log(1 - lam[r:])) for r in range(len(lam))]
    return lam, np.array(trace), -t * np.log(1 - lam), t


DANISH = ["lrm", "lry", "ibo", "ide"]


@pytest.fixture(scope="module")
def danish():
    return sm.datasets.danish_data.load_pandas().data.reset_index(drop=True)


@pytest.mark.parametrize("lags", [2, 3])
@pytest.mark.parametrize("det_order", [0, -1])
def test_johansen_matches_textbook_reduced_rank_regression(danish, lags, det_order):
    res = run_tool("cointegration", danish, {"columns": DANISH, "lags": lags, "det_order": det_order})
    lam, trace, maxeig, t = johansen_textbook(danish[DANISH].to_numpy(), lags - 1, constant=det_order == 0)
    tr, me = rows_of(res, "johansen_trace"), rows_of(res, "johansen_maxeig")
    assert [r["statistic"] for r in tr] == pytest.approx(trace, rel=1e-8)
    assert [r["statistic"] for r in me] == pytest.approx(maxeig, rel=1e-8)
    assert [r["eigenvalue"] for r in tr] == pytest.approx(lam, rel=1e-8)
    assert res.n_obs == t == len(danish) - lags
    # sequential reading at 5%: the rank is the first H0 not rejected
    expected = next((r for r in range(4) if trace[r] <= tr[r]["crit_5"]), 4)
    assert res.summary["rank_trace"] == expected
    assert [r["conclusion"] for r in tr][: expected + 1] == ["H0 rad etildi"] * expected + ["H0 rad etilmadi"]


def test_johansen_last_critical_values_are_chi2_quantiles(danish):
    """With an unrestricted constant the test of r = K−1 (one common stochastic trend with drift) is χ²(1)."""
    from scipy.stats import chi2

    res = run_tool("cointegration", danish, {"columns": DANISH, "lags": 2})
    for name in ("johansen_trace", "johansen_maxeig"):
        last = rows_of(res, name)[-1]
        assert (last["crit_10"], last["crit_5"], last["crit_1"]) == pytest.approx(
            chi2.ppf([0.90, 0.95, 0.99], 1), abs=1e-4
        )


def test_johansen_without_lagged_differences_is_not_used(danish):
    """statsmodels 0.15 `coint_johansen(k_ar_diff=0)` regresses on x_t instead of x_{t-1} (it then differs
    from the textbook statistic); the tool therefore never asks it for zero lagged differences."""
    from statsmodels.tsa.vector_ar.vecm import coint_johansen

    _, trace, _, _ = johansen_textbook(danish[DANISH].to_numpy(), 0, constant=True)
    assert not np.allclose(coint_johansen(danish[DANISH].to_numpy(), 0, 0).lr1, trace, rtol=1e-3)
    res = run_tool("cointegration", danish, {"columns": DANISH})  # AIC; at least 2 lags in levels
    assert res.summary["lags"] >= 2 and res.summary["lag_diff"] >= 1
    with pytest.raises(ValidationError):
        run_tool("cointegration", danish, {"columns": DANISH, "lags": 1})


# ---------------------------------------------------------- FEVD, Engle–Granger, difference-in-differences
# - FEVD: the shares at horizons 1–6 are rebuilt from R `vars` orthogonalized impulse responses above
#   (R_VARS_ORTH_IRF; FEVD_h[k, j] = Σ_{i<h} θ_i[k, j]² / Σ_j Σ_{i<h} θ_i[k, j]², Lütkepohl 2005), and
#   at horizon 10 from a VAR(2) estimated here by numpy least squares and its MA(∞) recursion — neither uses
#   statsmodels' VAR code.
# - Engle–Granger: Stata `egranger` output on the simulated data of statsmodels' own test suite
#   (statsmodels/tsa/tests/test_stattools.py::test_coint, RandomState(123)); the Stata 1% critical value
#   −3.952043522638 differs from statsmodels' from the 4th decimal (noted there), hence its looser tolerance.
#   The statistic is also recomputed by hand: OLS residuals and an ADF regression without deterministic terms.
# - Difference-in-differences: no public dataset with a clear licence is used (we could not establish one for
#   Card–Krueger's data); simulated panels with a known effect instead: a noise-free panel (the estimate must
#   equal the effect), and a noisy one checked against an OLS with the interaction and a cluster-robust (CR1)
#   sandwich in numpy.


def r_vars_fevd() -> np.ndarray:
    """[horizon − 1, response, impulse] from the R `vars` orthogonalized impulse responses."""
    theta = np.zeros((6, 3, 3))
    for j, imp in enumerate(R_VARS_EQS):
        for h, responses in enumerate(R_VARS_ORTH_IRF[imp]):
            theta[h, :, j] = responses
    acc = np.cumsum(theta**2, axis=0)
    return acc / acc.sum(axis=2, keepdims=True)


def test_fevd_matches_shares_from_r_vars_impulse_responses(macro_dlog):
    res = run_tool("fevd", macro_dlog, {"columns": R_VARS_EQS, "lags": 2, "horizon": 6})
    ref = r_vars_fevd()
    got = {(r["response"], r["horizon"], r["impulse"]): r["share"] for r in rows_of(res, "fevd")}
    assert len(got) == 3 * 6 * 3
    for i, resp in enumerate(R_VARS_EQS):
        for h in range(1, 7):
            for j, imp in enumerate(R_VARS_EQS):
                assert got[(resp, h, imp)] == pytest.approx(ref[h - 1, i, j], rel=1e-7, abs=1e-14), (
                    resp,
                    h,
                    imp,
                )
    assert res.summary["ordering"] == "realgdp → realcons → realinv" and res.summary["horizon"] == 6
    assert any("Cholesky tartibi: realgdp → realcons → realinv" in n for n in res.notes)
    first = {(r["response"], r["impulse"]): r for r in rows_of(res, "fevd_summary")}
    assert first[("realgdp", "realgdp")]["share_first"] == pytest.approx(1.0)  # first in the Cholesky order
    assert len(res.series) == 9 and res.series[0].name == "realgdp → realgdp" and res.series[0].x[0] == 1


def numpy_var_fevd(y: np.ndarray, p: int, horizon: int) -> np.ndarray:
    """VAR(p) with a constant by least squares; MA Φ_i = Σ_j Φ_{i−j} A_j, θ_i = Φ_i P (Cholesky factor P)."""
    t, k = y.shape
    x = np.column_stack([np.ones(t - p)] + [y[p - i : t - i] for i in range(1, p + 1)])
    b = np.linalg.lstsq(x, y[p:], rcond=None)[0]
    a = [b[1 + (i - 1) * k : 1 + i * k].T for i in range(1, p + 1)]
    u = y[p:] - x @ b
    chol = np.linalg.cholesky(u.T @ u / len(u))
    phi = [np.eye(k)]
    for i in range(1, horizon):
        phi.append(sum(phi[i - j] @ a[j - 1] for j in range(1, min(i, p) + 1)))
    theta = np.array([f @ chol for f in phi])
    acc = np.cumsum(theta**2, axis=0)
    return acc / acc.sum(axis=2, keepdims=True)


def test_fevd_matches_numpy_ma_representation_at_long_horizons(macro_dlog):
    res = run_tool("fevd", macro_dlog, {"columns": R_VARS_EQS, "lags": 2, "horizon": 10})
    ref = numpy_var_fevd(macro_dlog[R_VARS_EQS].to_numpy(), 2, 10)
    for r in rows_of(res, "fevd"):
        i, j = R_VARS_EQS.index(r["response"]), R_VARS_EQS.index(r["impulse"])
        assert r["share"] == pytest.approx(ref[r["horizon"] - 1, i, j], rel=1e-9, abs=1e-14)
    total = {}
    for r in rows_of(res, "fevd"):
        total[(r["response"], r["horizon"])] = total.get((r["response"], r["horizon"]), 0) + r["share"]
    assert all(v == pytest.approx(1.0, abs=1e-12) for v in total.values())


STATA_EGRANGER = {  # trend -> [statistic, crit 1%, crit 5%, crit 10%]; y0 on y1, 4 lagged differences
    "c": [-5.760696844656, -3.952043522638, -3.367006313729, -3.065831247948],
    "ct": [-5.615251442239, -4.406102369132, -3.82866685109, -3.532082997903],
}


@pytest.fixture(scope="module")
def egranger_data() -> pd.DataFrame:
    rs = np.random.RandomState(123)  # legacy generator: the same stream in every numpy version
    nobs = 200
    unit = rs.randn(nobs).cumsum()
    y = rs.randn(nobs, 4)
    y[:, :2] += unit[:, None]
    y += [1, 0, 0.5, 0]
    y = np.round(y, 4)
    return pd.DataFrame({"y0": y[:, 0], "y1": y[:, 1]})


def hand_engle_granger(y: np.ndarray, x: np.ndarray, trend: str, lags: int) -> float:
    n = len(y)
    reg = [np.ones(n), x] + ([np.arange(1, n + 1, dtype=float)] if trend == "ct" else [])
    z = np.column_stack(reg)
    e = y - z @ np.linalg.lstsq(z, y, rcond=None)[0]
    de = np.diff(e)
    rhs = np.column_stack([e[lags:-1]] + [de[lags - i : len(de) - i] for i in range(1, lags + 1)])
    lhs = de[lags:]
    b = np.linalg.lstsq(rhs, lhs, rcond=None)[0]
    u = lhs - rhs @ b
    s2 = u @ u / (len(lhs) - rhs.shape[1])
    se = np.sqrt(s2 * np.linalg.inv(rhs.T @ rhs)[0, 0])
    return float(b[0] / se)


@pytest.mark.parametrize("trend", ["c", "ct"])
def test_engle_granger_matches_stata_egranger(egranger_data, trend):
    res = run_tool("engle_granger", egranger_data, {"y": "y0", "x": "y1", "trend": trend, "lags": 4})
    stat, c1, c5, c10 = STATA_EGRANGER[trend]
    row = rows_of(res, "engle_granger")[0]
    assert row["direction"] == "y0 ~ y1" and row["lags"] == 4
    assert row["statistic"] == pytest.approx(stat, rel=1e-9)
    assert row["crit_1"] == pytest.approx(c1, abs=5e-4 if trend == "c" else 6e-7)
    assert row["crit_5"] == pytest.approx(c5, abs=6e-7)
    assert row["crit_10"] == pytest.approx(c10, abs=6e-7)
    y, x = egranger_data["y0"].to_numpy(), egranger_data["y1"].to_numpy()
    assert row["statistic"] == pytest.approx(hand_engle_granger(y, x, trend, 4), rel=1e-9)
    reverse = rows_of(res, "engle_granger")[1]
    assert reverse["direction"] == "y1 ~ y0"
    assert reverse["statistic"] == pytest.approx(hand_engle_granger(x, y, trend, 4), rel=1e-9)
    # a common stochastic trend: cointegrated at any usual level
    assert res.summary["cointegration"] == "aniqlandi" and row["conclusion"] == "H0 rad etildi"


def did_panel(noise: float, seed: int = 11, n_entities: int = 24, n_treated: int = 10) -> pd.DataFrame:
    """Balanced panel 2000–2009, policy from 2005 in the first n_treated entities, true effect 1.5."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_entities):
        alpha = rng.normal(0, 2)
        for t in range(2000, 2010):
            treated, post = int(i < n_treated), int(t >= 2005)
            z = rng.normal()
            lam = 0.3 * (t - 2000) + 0.5 * np.sin(t)
            y = alpha + lam + 0.8 * z + 1.5 * treated * post + noise * rng.normal()
            rows.append({"hudud": f"H{i:02d}", "yil": t, "tajriba": treated, "keyin": post, "z": z, "y": y})
    return pd.DataFrame(rows)


@pytest.mark.parametrize("fixed_effects", [False, True])
def test_did_recovers_an_exact_effect_without_noise(fixed_effects):
    df = did_panel(noise=0.0)
    params = {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "hudud", "time": "yil"}
    res = run_tool("did", df, {**params, "controls": ["z"], "fixed_effects": fixed_effects})
    if fixed_effects:  # y = α_i + λ_t + 0.8 z + 1.5 D exactly
        assert res.summary["did_coef"] == pytest.approx(1.5, abs=1e-9)
    raw = run_tool("did", df.assign(y=df["y"] - 0.8 * df["z"]), params)  # 2×2 cell means, balanced panel
    assert raw.summary["did_coef"] == pytest.approx(1.5, abs=1e-9)
    assert rows_of(raw, "did_means")[2]["change"] == pytest.approx(1.5, abs=1e-9)


def cr1(x: np.ndarray, y: np.ndarray, groups: np.ndarray):
    """OLS and the cluster-robust CR1 covariance G/(G−1)·(N−1)/(N−K)·(X'X)⁻¹ Σ_g X_g'u_g u_g'X_g (X'X)⁻¹."""
    from scipy import stats

    n, k = x.shape
    b = np.linalg.lstsq(x, y, rcond=None)[0]
    u = y - x @ b
    bread = np.linalg.inv(x.T @ x)
    meat = np.zeros((k, k))
    labels = np.unique(groups)
    for g in labels:
        s = x[groups == g].T @ u[groups == g]
        meat += np.outer(s, s)
    big_g = len(labels)
    v = big_g / (big_g - 1) * (n - 1) / (n - k) * bread @ meat @ bread
    se = np.sqrt(np.diag(v))
    tq = stats.t.ppf(0.975, big_g - 1)
    p = 2 * stats.t.sf(np.abs(b / se), big_g - 1)
    return b, se, p, b - tq * se, b + tq * se


@pytest.mark.parametrize("fixed_effects", [False, True])
def test_did_matches_manual_ols_with_interaction_and_cluster_sandwich(fixed_effects):
    df = did_panel(noise=1.0)
    res = run_tool(
        "did",
        df,
        {
            "y": "y",
            "treated": "tajriba",
            "treatment_start": 2005,
            "entity": "hudud",
            "time": "yil",
            "controls": ["z"],
            "fixed_effects": fixed_effects,
        },
    )
    d = (df["tajriba"] * (df["yil"] >= 2005)).to_numpy(float)
    cols = [np.ones(len(df)), d, df["z"].to_numpy()]
    if fixed_effects:
        cols += [(df["hudud"] == h).to_numpy(float) for h in sorted(df["hudud"].unique())[1:]]
        cols += [(df["yil"] == t).to_numpy(float) for t in sorted(df["yil"].unique())[1:]]
    else:
        cols += [df["tajriba"].to_numpy(float), (df["yil"] >= 2005).to_numpy(float)]
    b, se, p, lo, hi = cr1(np.column_stack(cols), df["y"].to_numpy(), df["hudud"].to_numpy())
    s = res.summary
    assert s["did_coef"] == pytest.approx(b[1], rel=1e-9)
    assert s["did_std_err"] == pytest.approx(se[1], rel=1e-9)
    assert s["did_p_value"] == pytest.approx(p[1], rel=1e-6)
    assert (s["did_ci_low"], s["did_ci_high"]) == pytest.approx((lo[1], hi[1]), rel=1e-9)
    assert s["n_obs"] == 240 and s["clusters"] == 24 and s["did_term"] == "tajriba × yil ≥ 2005"
    assert s["did_ci_low"] < 1.5 < s["did_ci_high"]  # the true effect
    coef = {r["term"]: r for r in rows_of(res, "coefficients")}
    assert coef["farqlar_farqi"]["coef"] == pytest.approx(b[1], rel=1e-9)
    assert ("const" in coef) is not fixed_effects
