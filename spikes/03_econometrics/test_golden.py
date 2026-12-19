"""Spike 03: golden tests for the econometrics stack.

References (published, independent of the libraries under test):
- NIST StRD "Longley" certified regression values
  https://www.itl.nist.gov/div898/strd/lls/data/Longley.shtml
- Grunfeld investment data, 10 firms 1935-1954 (Baltagi, Econometric Analysis
  of Panel Data, Table 2.1; identical to Stata `xtreg` on webuse grunfeld).

Run: pytest -q test_golden.py
"""
import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from linearmodels.panel import PanelOLS, PooledOLS, RandomEffects

# --- NIST Longley certified values -------------------------------------------
NIST_LONGLEY = {
    "const": -3482258.63459582,
    "GNPDEFL": 15.0618722713733,
    "GNP": -0.358191792925910e-01,
    "UNEMP": -2.02022980381683,
    "ARMED": -1.03322686717359,
    "POP": -0.511041056535807e-01,
    "YEAR": 1829.15146461355,
}
NIST_LONGLEY_SE = {
    "const": 890420.383607373,
    "GNPDEFL": 84.9149257747669,
    "GNP": 0.334910077722432e-01,
    "UNEMP": 0.488399681651699,
    "ARMED": 0.214274163161675,
    "POP": 0.226073200069370,
    "YEAR": 455.478499142212,
}
NIST_LONGLEY_R2 = 0.995479004577296
NIST_LONGLEY_RESID_SD = 304.854073561965


@pytest.fixture(scope="module")
def longley():
    ds = sm.datasets.longley.load_pandas()
    return sm.OLS(ds.endog, sm.add_constant(ds.exog)).fit()


def test_longley_coefficients_match_nist(longley):
    for name, certified in NIST_LONGLEY.items():
        # NIST Longley is ill-conditioned on purpose; require >= 7 significant digits.
        assert longley.params[name] == pytest.approx(certified, rel=1e-7), name


def test_longley_standard_errors_match_nist(longley):
    for name, certified in NIST_LONGLEY_SE.items():
        assert longley.bse[name] == pytest.approx(certified, rel=1e-7), name


def test_longley_fit_statistics_match_nist(longley):
    assert longley.rsquared == pytest.approx(NIST_LONGLEY_R2, rel=1e-9)
    assert np.sqrt(longley.scale) == pytest.approx(NIST_LONGLEY_RESID_SD, rel=1e-9)


# --- Grunfeld panel (10 firms) -----------------------------------------------
# Published values (Baltagi Table 2.1 / Stata xtreg), rounded to 4-5 significant digits.
GRUNFELD_FE = {"value": 0.1101238, "capital": 0.3100653}
GRUNFELD_RE = {"const": -57.83441, "value": 0.1097811, "capital": 0.3081130}
GRUNFELD_POOLED = {"const": -42.71437, "value": 0.1155622, "capital": 0.2306785}


@pytest.fixture(scope="module")
def grunfeld():
    df = sm.datasets.grunfeld.load_pandas().data
    df = df[df["firm"] != "American Steel"].copy()  # statsmodels ships 11 firms; Baltagi uses 10
    assert df["firm"].nunique() == 10 and len(df) == 200
    df["year"] = df["year"].astype(int)
    df = df.set_index(["firm", "year"])
    df["const"] = 1.0
    return df


def test_grunfeld_fixed_effects(grunfeld):
    res = PanelOLS(grunfeld["invest"], grunfeld[["value", "capital"]], entity_effects=True).fit()
    for k, v in GRUNFELD_FE.items():
        assert res.params[k] == pytest.approx(v, rel=1e-5), k


def test_grunfeld_random_effects(grunfeld):
    res = RandomEffects(grunfeld["invest"], grunfeld[["const", "value", "capital"]]).fit()
    for k, v in GRUNFELD_RE.items():
        assert res.params[k] == pytest.approx(v, rel=1e-4), k


def test_grunfeld_pooled_ols(grunfeld):
    res = PooledOLS(grunfeld["invest"], grunfeld[["const", "value", "capital"]]).fit()
    for k, v in GRUNFELD_POOLED.items():
        assert res.params[k] == pytest.approx(v, rel=1e-5), k


# --- Forecasting smoke tests (no published golden value; sanity checks) --------
@pytest.fixture(scope="module")
def quarterly_infl():
    m = sm.datasets.macrodata.load_pandas().data
    idx = pd.period_range("1959Q1", periods=len(m), freq="Q")
    return pd.Series(m["infl"].values, index=idx, name="infl")


def test_arima_holdout_sanity(quarterly_infl):
    from statsmodels.tsa.arima.model import ARIMA

    train, test = quarterly_infl[:-8], quarterly_infl[-8:]
    fc = ARIMA(train, order=(2, 0, 1)).fit().get_forecast(8)
    mae_arima = np.mean(np.abs(fc.predicted_mean.values - test.values))
    mae_naive = np.mean(np.abs(train.iloc[-1] - test.values))
    ci = fc.conf_int(alpha=0.05)
    assert np.all(ci.iloc[:, 0].values < ci.iloc[:, 1].values)
    # Record, do not over-claim: ARIMA should at least not be wildly worse than naive.
    print(f"\nARIMA(2,0,1) MAE={mae_arima:.3f}  naive MAE={mae_naive:.3f}")
    assert mae_arima < 3 * mae_naive


def test_ets_and_sktime_run(quarterly_infl):
    from sktime.forecasting.arima import AutoARIMA  # noqa: F401  (import check only)
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    y = quarterly_infl[:-8]
    fc = ExponentialSmoothing(y.values, trend="add").fit().forecast(8)
    assert np.isfinite(fc).all() and len(fc) == 8


def test_adf_and_granger_run():
    from statsmodels.tsa.stattools import adfuller, grangercausalitytests

    m = sm.datasets.macrodata.load_pandas().data
    stat, p, *_ = adfuller(m["infl"], result_object=False)
    assert 0 <= p <= 1
    g = grangercausalitytests(m[["infl", "unemp"]], maxlag=2)  # statsmodels 0.15 removed `verbose`
    assert set(g) == {1, 2}
