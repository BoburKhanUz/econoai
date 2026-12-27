"""Charts are drawn only from computed results (synthetic test data, rule 6)."""

import xml.etree.ElementTree as ET  # noqa: S405 - parsing SVG we just generated

import numpy as np
import pandas as pd
import pytest

from app.analysis.charts import NoChart, has_chart, render_chart
from app.analysis.tools import run_tool


@pytest.fixture
def df():
    rng = np.random.default_rng(7)
    n = 30
    x1 = rng.normal(10, 2, n)
    x2 = rng.normal(5, 1, n)
    return pd.DataFrame(
        {
            "yil": np.arange(1995, 1995 + n),
            "x1": x1,
            "x2": x2,
            "y": 3 + 2 * x1 - x2 + rng.normal(0, 1, n),
            "hudud": ["A", "B", "C"] * (n // 3),
        }
    )


def svg_of(tool, df, params):
    r = run_tool(tool, df, params)
    return render_chart(tool, r.model_dump(mode="json"), params, lambda: df)


def parse(svg: bytes):
    root = ET.fromstring(svg)  # noqa: S314
    assert root.tag.endswith("svg")
    return root


def texts(svg: bytes) -> str:
    return " ".join(t for el in parse(svg).iter() if el.tag.endswith("text") for t in el.itertext())


def test_forecast_chart_has_history_forecast_and_interval(df):
    svg = svg_of("forecast", df, {"value": "y", "time": "yil", "horizon": 5})
    t = texts(svg)
    assert "Haqiqiy qiymatlar" in t and "Prognoz" in t and "95% ishonch oralig‘i" in t
    assert "2029" in t or "2028" in t  # future period labels on the axis
    assert b"<script" not in svg


def test_forecast_interval_uses_requested_confidence(df):
    t = texts(svg_of("forecast", df, {"value": "y", "time": "yil", "confidence": 0.8}))
    assert "80% ishonch oralig‘i" in t


def test_ols_single_regressor_is_scatter_with_fit(df):
    t = texts(svg_of("ols", df, {"y": "y", "x": ["x1"]}))
    assert "Kuzatuvlar" in t and "OLS chizig‘i" in t


def test_ols_multi_regressor_is_coefficient_plot_without_constant(df):
    t = texts(svg_of("ols", df, {"y": "y", "x": ["x1", "x2"]}))
    assert "Regressiya koeffitsientlari" in t and "x1" in t and "x2" in t and "const" not in t


def test_panel_compare_has_three_models(df):
    t = texts(svg_of("panel", df, {"y": "y", "x": ["x1"], "entity": "hudud", "time": "yil"}))
    assert all(m in t for m in ("Pooled OLS", "Fixed effects", "Random effects"))


def test_correlation_heatmap_annotates_values(df):
    params = {"columns": ["x1", "x2", "y"]}
    r = run_tool("correlation", df, params)
    t = texts(render_chart("correlation", r.model_dump(mode="json"), params, lambda: df))
    r_xy = next(row for row in r.tables[0].rows if row[0] == "x1")[3]
    assert f"{r_xy:.2f}" in t and "Korrelyatsiya matritsasi" in t


def test_describe_has_no_chart(df):
    assert not has_chart("describe")
    with pytest.raises(NoChart):
        svg_of("describe", df, {"columns": ["x1"]})


def test_svg_is_deterministic(df):
    params = {"value": "y", "time": "yil"}
    assert svg_of("forecast", df, params) == svg_of("forecast", df, params)


def test_png_for_reports(df):
    params = {"value": "y", "time": "yil", "horizon": 3}
    r = run_tool("forecast", df, params)
    png = render_chart("forecast", r.model_dump(mode="json"), params, lambda: df, "png")
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(png) > 10_000


def test_large_values_get_a_unit_in_the_axis_label_instead_of_1e11(df):
    big = df.assign(big=df["y"] * 1e9)
    t = texts(svg_of("ols", big, {"y": "big", "x": ["x1"]}))
    assert "big, mlrd" in t and "1e" not in t
    assert "mlrd" not in texts(svg_of("ols", df, {"y": "y", "x": ["x1"]}))
