import numpy as np
import pandas as pd
import pytest

from app.analysis.forecast import future_labels
from app.analysis.tools import TOOLS, run_tool
from app.analysis.types import AnalysisError, result_numbers


@pytest.fixture
def df():
    rng = np.random.default_rng(42)
    x = np.arange(30, dtype=float)
    return pd.DataFrame(
        {
            "year": np.arange(1995, 2025),
            "x": x,
            "y": 2.0 + 0.5 * x + rng.normal(0, 0.3, 30),
            "z": rng.normal(0, 1, 30),
            "region": ["A", "B", "C"] * 10,
        }
    )


def test_registry_has_the_stage3_and_timeseries_tools():
    assert set(TOOLS) == {
        "describe",
        "dynamics",
        "correlation",
        "ols",
        "panel",
        "forecast",
        "unit_root",
        "granger",
        "var",
        "irf",
        "cointegration",
        "fevd",
        "engle_granger",
        "did",
        "profitability",
    }


def test_describe_numeric_and_categorical(df):
    res = run_tool("describe", df, {})
    names = {t.name for t in res.tables}
    assert names == {"numeric", "categorical"}
    num = next(t for t in res.tables if t.name == "numeric")
    row = next(r for r in num.rows if r[0] == "x")
    assert row[1] == 30 and row[3] == pytest.approx(14.5)


def test_correlation_detects_linear_relation(df):
    res = run_tool("correlation", df, {"columns": ["x", "y", "z"]})
    assert res.summary["strongest_pair"] == "x – y" and res.summary["strongest_r"] > 0.99
    assert res.summary["strongest_p"] < 1e-10


def test_ols_recovers_slope_and_reports_dropped_rows(df):
    d = df.copy()
    d.loc[3, "y"] = np.nan
    res = run_tool("ols", d, {"y": "y", "x": ["x"]})
    coef = {r[0]: r[1] for r in res.tables[0].rows}
    assert coef["x"] == pytest.approx(0.5, abs=0.02)
    assert res.dropped_rows == 1 and res.n_obs == 29


@pytest.mark.parametrize(
    "tool,params,msg",
    [
        ("ols", {"y": "y", "x": ["nope"]}, "Ustun topilmadi"),
        ("ols", {"y": "y", "x": ["region"]}, "Raqamli bo‘lmagan"),
        ("ols", {"y": "y", "x": ["y"]}, "mustaqil"),
        ("panel", {"y": "y", "x": ["x"], "entity": "region", "time": "x"}, "farq qilishi"),
        ("forecast", {"value": "region"}, "Raqamli bo‘lmagan"),
    ],
)
def test_user_errors_are_uzbek(df, tool, params, msg):
    with pytest.raises(AnalysisError) as e:
        run_tool(tool, df, params)
    assert msg in e.value.message


def test_collinear_regressors_rejected(df):
    d = df.assign(x2=df["x"] * 2)
    with pytest.raises(AnalysisError, match="kollinear"):
        run_tool("ols", d, {"y": "y", "x": ["x", "x2"]})


def test_panel_duplicate_entity_time_rejected(df):
    d = df.assign(t=1)
    with pytest.raises(AnalysisError, match="yagona"):
        run_tool("panel", d, {"y": "y", "x": ["x"], "entity": "region", "time": "t"})


def test_forecast_trend_series_with_interval_and_naive_baseline(df):
    res = run_tool("forecast", df, {"value": "y", "time": "year", "horizon": 4})
    fc = next(t for t in res.tables if t.name == "forecast")
    assert [r[0] for r in fc.rows] == [2025, 2026, 2027, 2028]
    for _, mean, lo, hi in fc.rows:
        assert lo < mean < hi
    assert res.summary["mae_naive"] is not None and "holdout" in res.summary
    hist, future = res.series
    assert hist.x[0] == 1995 and future.lower is not None
    # a clear linear trend: the chosen model must beat "last value"
    assert res.summary["better_than_naive"] is True


def test_forecast_rejects_interior_gaps_and_short_series(df):
    d = df.copy()
    d.loc[10, "y"] = np.nan
    with pytest.raises(AnalysisError, match="o‘rtasida"):
        run_tool("forecast", d, {"value": "y", "time": "year"})
    with pytest.raises(AnalysisError, match="kamida"):
        run_tool("forecast", df.head(5), {"value": "y"})


def test_forecast_naive_method(df):
    res = run_tool("forecast", df, {"value": "y", "time": "year", "horizon": 3, "method": "naive"})
    fc = next(t for t in res.tables if t.name == "forecast")
    assert len({r[1] for r in fc.rows}) == 1  # flat at the last value
    assert fc.rows[2][3] - fc.rows[2][2] > fc.rows[0][3] - fc.rows[0][2]  # band widens


def test_future_labels():
    assert future_labels([2020, 2021, 2022], 2) == [2023, 2024]
    assert future_labels(list(pd.to_datetime(["2024-01-01", "2024-02-01", "2024-03-01"])), 2) == [
        "2024-04-01",
        "2024-05-01",
    ]
    assert future_labels(["a", "b"], 2) == ["+1", "+2"]


def test_result_numbers_collects_everything(df):
    res = run_tool("ols", df, {"y": "y", "x": ["x"]})
    nums = result_numbers(res)
    assert res.summary["r_squared"] in nums and res.tables[0].rows[1][1] in nums


def _few_entities():
    rng = np.random.default_rng(5)
    rows = []
    for e in ["A", "B", "C"]:
        for t in range(2000, 2010):
            x1, x2 = rng.normal(), rng.normal()
            rows.append({"e": e, "t": t, "x1": x1, "x2": x2, "y": 1 + x1 - x2 + rng.normal(0, 0.3)})
    return pd.DataFrame(rows)


def test_panel_compare_skips_random_effects_with_too_few_entities():
    params = {"y": "y", "x": ["x1", "x2"], "entity": "e", "time": "t"}
    r = run_tool("panel", _few_entities(), params)
    assert [t.name for t in r.tables] == ["coefficients_pooled", "coefficients_fe"]
    assert "hausman_p" not in r.summary
    assert any("Random effects" in n and "hisoblanmadi" in n for n in r.notes)
    with pytest.raises(AnalysisError, match="obyektlar soni"):
        run_tool("panel", _few_entities(), {**params, "model": "re"})
