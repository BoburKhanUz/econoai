"""Every analysis tool and every table/column/summary key it produces has an Uzbek DOCX label, so a report
never shows a raw key such as "unit_root" or "crit_5" (app/reports/labels.py mirrors apps/web i18n)."""

import numpy as np
import pandas as pd
import pytest

from app.analysis.tools import TOOLS, run_tool
from app.reports import labels as L


def test_every_registered_tool_has_a_report_label():
    assert sorted(set(TOOLS) - set(L.TOOLS)) == []


@pytest.fixture
def panel() -> pd.DataFrame:
    rng = np.random.default_rng(3)
    rows = []
    for e in range(6):
        level = rng.normal(0, 2)
        for t in range(2005, 2025):
            x = 10 + 0.5 * (t - 2005) + rng.normal(0, 1)
            z = rng.normal(0, 1)
            rows.append(
                {
                    "hudud": f"H{e}",
                    "yil": t,
                    "x": x,
                    "z": z,
                    "y": 2 + 0.8 * x + 0.3 * z + level + rng.normal(),
                    "tajriba": int(e < 3),
                    "keyin": int(t >= 2015),
                }
            )
    return pd.DataFrame(rows)


def series(panel: pd.DataFrame) -> pd.DataFrame:
    return panel[panel["hudud"] == "H0"].reset_index(drop=True)


CASES = [
    ("describe", {}, False),
    ("correlation", {"columns": ["x", "y", "z"]}, False),
    ("ols", {"y": "y", "x": ["x", "z"]}, False),
    ("panel", {"y": "y", "x": ["x", "z"], "entity": "hudud", "time": "yil", "model": "compare"}, False),
    ("forecast", {"value": "y", "time": "yil", "horizon": 3}, True),
    ("forecast", {"value": "y", "time": "yil", "horizon": 3, "method": "arima"}, True),  # d_selection (B-04)
    ("unit_root", {"columns": ["x", "y"], "time": "yil"}, True),
    ("granger", {"y": "y", "x": "x", "time": "yil", "max_lag": 1}, True),
    ("var", {"columns": ["x", "y"], "time": "yil"}, True),
    ("irf", {"columns": ["x", "y"], "time": "yil", "horizon": 3}, True),
    ("cointegration", {"columns": ["x", "y"], "time": "yil"}, True),
    ("fevd", {"columns": ["x", "y"], "time": "yil", "horizon": 3}, True),
    ("engle_granger", {"y": "y", "x": "x", "time": "yil"}, True),
    (
        "did",
        {
            "y": "y",
            "treated": "tajriba",
            "post": "keyin",
            "entity": "hudud",
            "time": "yil",
            "controls": ["z"],
        },
        False,
    ),
    ("profitability", {"revenue": "y", "costs": ["x"], "group": "hudud", "time": "yil"}, False),
]


@pytest.mark.parametrize(
    ("tool", "params", "one_series"), CASES, ids=[c[0] + "-" + c[1].get("method", "") for c in CASES]
)
def test_result_keys_have_report_labels(panel, tool, params, one_series):
    result = run_tool(tool, series(panel) if one_series else panel, params)
    missing_tables = [t.name for t in result.tables if t.name not in L.TABLES]
    matrix = {"correlation", "p_values"}  # their columns are the user's column names
    missing_columns = sorted(
        {c for t in result.tables if t.name not in matrix for c in t.columns if c not in L.COLUMNS}
    )
    missing_summary = sorted(k for k in result.summary if k not in L.SUMMARY)
    assert (missing_tables, missing_columns, missing_summary) == ([], [], [])
