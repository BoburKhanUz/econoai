"""ADF unit root and Granger causality tools (P1-2).

The statistics are checked against an independent least-squares computation with numpy (same sample, same
regressors), not against statsmodels itself; critical values against MacKinnon's published asymptotic values.
"""

import numpy as np
import pandas as pd
import pytest

from app.analysis import runs
from app.analysis.timeseries import GrangerParams, UnitRootParams, granger, unit_root
from app.analysis.tools import TOOLS, run_tool
from app.analysis.types import AnalysisError


def table(result, name):
    t = next(t for t in result.tables if t.name == name)
    return [dict(zip(t.columns, r, strict=True)) for r in t.rows]


def ols_t_and_rss(y, X):
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    rss = float(resid @ resid)
    sigma2 = rss / (len(y) - X.shape[1])
    se = np.sqrt(np.diag(sigma2 * np.linalg.inv(X.T @ X)))
    return beta / se, rss


def manual_adf(v, lags, trend):
    """Δy_t = a [+ b·t] + γ·y_{t-1} + Σ δ_i Δy_{t-i};  ADF statistic = t(γ)."""
    dy = np.diff(v)
    rows = range(lags, len(dy))
    y = np.array([dy[t] for t in rows])
    cols = [np.ones(len(y)), np.array([v[t] for t in rows])]
    cols += [np.array([dy[t - i] for t in rows]) for i in range(1, lags + 1)]
    if trend == "ct":
        cols.append(np.arange(1, len(y) + 1, dtype=float))
    tstats, _ = ols_t_and_rss(y, np.column_stack(cols))
    return tstats[1], len(y)


def manual_granger_f(y, x, lag):
    """F test of x's lags in y_t = a + Σ α_i y_{t-i} + Σ β_i x_{t-i}."""
    rows = range(lag, len(y))
    target = np.array([y[t] for t in rows])
    own = [np.array([y[t - i] for t in rows]) for i in range(1, lag + 1)]
    other = [np.array([x[t - i] for t in rows]) for i in range(1, lag + 1)]
    ones = np.ones(len(target))
    _, rss_r = ols_t_and_rss(target, np.column_stack([ones, *own]))
    _, rss_u = ols_t_and_rss(target, np.column_stack([ones, *own, *other]))
    df_denom = len(target) - 2 * lag - 1
    return ((rss_r - rss_u) / lag) / (rss_u / df_denom), df_denom


@pytest.fixture(scope="module")
def series():
    rng = np.random.default_rng(42)
    n = 120
    walk = np.cumsum(rng.normal(size=n))  # I(1)
    ar = np.zeros(n)
    for t in range(1, n):
        ar[t] = 0.3 * ar[t - 1] + rng.normal()  # I(0)
    x = rng.normal(size=n)
    y = np.zeros(n)
    for t in range(1, n):
        y[t] = 0.2 * y[t - 1] + 0.8 * x[t - 1] + rng.normal(scale=0.5)  # x Granger-causes y
    return pd.DataFrame({"yil": np.arange(1900, 1900 + n), "walk": walk, "ar": ar, "x": x, "y": y})


@pytest.mark.parametrize("trend", ["c", "ct"])
@pytest.mark.parametrize("lags", [0, 2])
def test_adf_statistic_matches_manual_regression(series, trend, lags):
    r = unit_root(series, UnitRootParams(columns=["walk"], trend=trend, max_lag=lags, differences=False))
    row = table(r, "adf")[0]
    stat, nobs = manual_adf(series["walk"].to_numpy(), lags, trend)
    assert row["statistic"] == pytest.approx(stat, rel=1e-8)
    assert row["n_obs"] == nobs and row["lags"] == lags


@pytest.mark.parametrize(
    "trend,expected", [("c", (-3.4304, -2.8615, -2.5668)), ("ct", (-3.9638, -3.4126, -3.1279))]
)
def test_critical_values_approach_mackinnon_asymptotic(trend, expected):
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"v": np.cumsum(rng.normal(size=5000))})
    row = table(
        unit_root(df, UnitRootParams(columns=["v"], trend=trend, max_lag=0, differences=False)), "adf"
    )[0]
    assert (row["crit_1"], row["crit_5"], row["crit_10"]) == pytest.approx(expected, abs=0.01)


def test_adf_decisions_and_integration_order(series):
    r = unit_root(series, UnitRootParams(columns=["walk", "ar"], time="yil"))
    rows = {(x["column"], x["series"]): x for x in table(r, "adf")}
    assert rows[("ar", "daraja")]["p_value"] < 0.05 and rows[("ar", "daraja")]["conclusion"] == "statsionar"
    assert rows[("walk", "daraja")]["p_value"] > 0.05
    assert rows[("walk", "1-farq")]["p_value"] < 0.05
    assert {x["column"]: x["order"] for x in table(r, "integration_order")} == {"walk": "I(1)", "ar": "I(0)"}
    assert (
        r.summary["lag_selection"] == "AIC"
        and r.summary["trend"] == "konstanta"
        and "H0: qatorda birlik ildiz bor" in r.notes[0]
    )


def test_granger_f_matches_manual_regressions_both_directions(series):
    r = granger(series, GrangerParams(y="y", x="x", max_lag=3))
    for lag, row in enumerate(table(r, "granger"), start=1):
        f, df_denom = manual_granger_f(series["y"].to_numpy(), series["x"].to_numpy(), lag)
        assert row["f_statistic"] == pytest.approx(f, rel=1e-8) and row["df_denom"] == df_denom
        assert row["df_num"] == lag and row["p_value"] < 0.001
    for lag, row in enumerate(table(r, "granger_reverse"), start=1):
        f, _ = manual_granger_f(series["x"].to_numpy(), series["y"].to_numpy(), lag)
        assert row["f_statistic"] == pytest.approx(f, rel=1e-8)
    assert r.summary["significant_lags"] == "1, 2, 3"
    assert "haqiqiy sabab-oqibatni isbotlamaydi" in " ".join(r.notes)


def test_granger_warns_on_non_stationary_levels_and_offers_differences(series):
    df = series.assign(walk2=series["walk"] + np.random.default_rng(3).normal(size=len(series)))
    r = granger(df, GrangerParams(y="walk2", x="walk", max_lag=2))
    assert any("statsionar bo‘lmasligi mumkin" in n and "Birinchi farqlar" in n for n in r.notes)
    d = granger(df, GrangerParams(y="walk2", x="walk", max_lag=2, differences=True))
    assert d.summary["series"] == "1-farq" and d.n_obs == len(df) - 1
    assert all(row[3] == "statsionar" for row in next(t for t in d.tables if t.name == "stationarity").rows)


def test_rows_are_ordered_by_the_time_column(series):
    shuffled = series.sample(frac=1, random_state=0)
    a = unit_root(series, UnitRootParams(columns=["walk"], max_lag=1))
    b = unit_root(shuffled, UnitRootParams(columns=["walk"], time="yil", max_lag=1))
    assert a.tables[0].rows == b.tables[0].rows
    g1 = granger(series, GrangerParams(y="y", x="x"))
    g2 = granger(shuffled, GrangerParams(y="y", x="x", time="yil"))
    assert g1.tables[0].rows == g2.tables[0].rows


def test_edge_gaps_are_dropped_interior_gaps_rejected(series):
    df = series.copy()
    df.loc[:1, "walk"] = np.nan
    r = unit_root(df, UnitRootParams(columns=["walk"], max_lag=0, differences=False))
    assert r.dropped_rows == 2 and table(r, "adf")[0]["n_obs"] == len(df) - 2 - 1
    df.loc[50, "walk"] = np.nan
    with pytest.raises(AnalysisError, match="o‘rtasida bo‘sh"):
        unit_root(df, UnitRootParams(columns=["walk"]))


def test_errors_are_uzbek_and_specific(series):
    panel = pd.DataFrame({"yil": [2020, 2020, 2021, 2021] * 3, "v": np.arange(12.0)})
    with pytest.raises(AnalysisError, match="takroriy"):
        unit_root(panel, UnitRootParams(columns=["v"], time="yil"))
    with pytest.raises(AnalysisError, match="kamida 10 kuzatuv"):
        unit_root(series.head(8), UnitRootParams(columns=["walk"]))
    with pytest.raises(AnalysisError, match="kamida 30 kuzatuv"):
        granger(series.head(20), GrangerParams(y="y", x="x", max_lag=8))
    with pytest.raises(AnalysisError, match="turli ustunlar"):
        granger(series, GrangerParams(y="x", x="x"))
    with pytest.raises(AnalysisError, match="o‘zgarmas"):
        unit_root(series.assign(c=1.0), UnitRootParams(columns=["c"]))
    with pytest.raises(AnalysisError, match="juda qisqa"):
        unit_root(series.head(12), UnitRootParams(columns=["walk"], max_lag=12))


def test_tools_are_registered_and_validated(series):
    assert {"unit_root", "granger"} <= set(TOOLS)
    assert runs.validate_params("granger", {"y": "y", "x": "x"})["max_lag"] == 2
    with pytest.raises(runs.RunError):
        runs.validate_params("unit_root", {"columns": []})
    r = run_tool("unit_root", series, {"columns": ["ar"], "time": "yil"})
    assert r.tool == "unit_root" and r.n_obs == len(series)


def test_aic_lag_search_is_capped_for_short_annual_series(series):
    from app.analysis.timeseries import aic_max_lag

    assert aic_max_lag(16) == 3 and aic_max_lag(120) == 12 and aic_max_lag(10) == 2
    short = series.head(16)
    row = table(unit_root(short, UnitRootParams(columns=["walk"], differences=False)), "adf")[0]
    assert row["lags"] <= 3 and row["n_obs"] >= 12


def test_multi_lag_note_only_when_several_lags(series):
    one = granger(series, GrangerParams(y="y", x="x", max_lag=1))
    two = granger(series, GrangerParams(y="y", x="x", max_lag=2))
    assert not any("Bir nechta lag" in n for n in one.notes)
    assert any("Bir nechta lag" in n for n in two.notes)
