"""Dataset structure detection and deterministic plan adjustments (P0-2 findings D1–D3; no LLM, no DB)."""

from types import SimpleNamespace

import pandas as pd
import pytest

from app.analysis.assistant import adjust_plan, plan_messages
from app.analysis.structure import Structure, describe_uz, detect_structure, is_log_column


def cols(df: pd.DataFrame, types: dict[str, str]) -> list[dict]:
    return [{"name": c, "type": types[c], "missing": 0} for c in df.columns]


def panel_frame() -> tuple[pd.DataFrame, list[dict]]:
    years = range(2010, 2014)
    rows = [(h, y, 1.0 + i + j) for i, h in enumerate(["A", "B", "C"]) for j, y in enumerate(years)]
    df = pd.DataFrame(rows, columns=["Hudud", "Yil", "ln_YHM"])
    df["Investitsiya"] = df["ln_YHM"] * 2
    return df, cols(df, {"Hudud": "text", "Yil": "integer", "ln_YHM": "numeric", "Investitsiya": "numeric"})


def test_panel_is_detected():
    df, c = panel_frame()
    s = detect_structure(df, c)
    assert s == Structure(time="Yil", entity="Hudud", n_entities=3, n_periods=4)
    assert s.panel and not s.series


def test_time_series_is_detected():
    df = pd.DataFrame({"Yil": range(2010, 2026), "YHM": range(16)})
    s = detect_structure(df, cols(df, {"Yil": "integer", "YHM": "integer"}))
    assert s == Structure(time="Yil", n_periods=16) and s.series


def test_datetime_column_counts_as_time_whatever_its_name():
    df = pd.DataFrame({"kun": pd.date_range("2024-01-01", periods=5, freq="MS"), "v": range(5)})
    assert detect_structure(df, cols(df, {"kun": "datetime", "v": "integer"})).time == "kun"


def test_integer_in_year_range_without_time_name_is_not_time():
    df = pd.DataFrame({"aholi": [1900, 1950, 2001], "v": [1.0, 2.0, 3.0]})
    assert detect_structure(df, cols(df, {"aholi": "integer", "v": "numeric"})) == Structure()


def test_ambiguous_structure_gives_no_hint():
    # two time-like columns
    df = pd.DataFrame({"yil": [2010, 2011], "baza_yili": [2000, 2001], "v": [1.0, 2.0]})
    types = {"yil": "integer", "baza_yili": "integer", "v": "numeric"}
    assert detect_structure(df, cols(df, types)) == Structure()
    # repeated years and two text columns that both identify the rows
    df, c = panel_frame()
    df["Kod"] = df["Hudud"].str.lower()
    assert detect_structure(df, [*c, {"name": "Kod", "type": "text", "missing": 0}]) == Structure()
    # repeated years, no entity column
    df = pd.DataFrame({"Yil": [2010, 2010, 2011], "v": [1.0, 2.0, 3.0]})
    assert detect_structure(df, cols(df, {"Yil": "integer", "v": "numeric"})) == Structure()


@pytest.mark.parametrize(
    "name,expected",
    [
        ("ln_YHM", True),
        ("log_gdp", True),
        ("LN YHM", True),
        ("logistika", False),
        ("YHM", False),
        ("lnx", False),
    ],
)
def test_log_column_names(name, expected):
    assert is_log_column(name) is expected


OLS = {"y": "ln_YHM", "x": ["Investitsiya"], "robust": "HC1", "constant": True, "log_y": True}
PANEL = Structure(time="Yil", entity="Hudud", n_entities=14, n_periods=16)
SERIES = Structure(time="Yil", n_periods=16)


def test_d1_no_log_of_a_log():
    tool, params, notes = adjust_plan("ols", OLS, None)
    assert tool == "ols" and params["log_y"] is False and "allaqachon logarifm" in notes[0]
    # a level variable keeps log_y
    tool, params, notes = adjust_plan("ols", {**OLS, "y": "YHM"}, None)
    assert params["log_y"] is True and notes == []


def test_d2_forecast_gets_the_time_column():
    plan = {"value": "YHM", "time": None, "horizon": 3, "method": "auto", "confidence": 0.95}
    tool, params, notes = adjust_plan("forecast", plan, SERIES)
    assert params["time"] == "Yil" and notes == ["vaqt ustuni «Yil» qo‘yildi"]
    # a chosen time column is kept; panel data (repeated years) is not a time series
    assert adjust_plan("forecast", {**plan, "time": "Sana"}, SERIES)[1]["time"] == "Sana"
    assert adjust_plan("forecast", plan, PANEL)[1]["time"] is None


def test_d2_unit_root_and_granger_get_the_time_column_and_skip_testing_it():
    ur = {"columns": ["Yil", "ln_YHM"], "time": None, "trend": "c", "max_lag": None, "differences": True}
    tool, params, notes = adjust_plan("unit_root", ur, SERIES)
    assert params["columns"] == ["ln_YHM"] and params["time"] == "Yil"
    assert notes == [
        "vaqt ustuni «Yil» test qilinadigan qatorlardan olib tashlandi",
        "vaqt ustuni «Yil» qo‘yildi",
    ]
    gr = {"y": "ln_YHM", "x": "ln_Investitsiya", "time": None, "max_lag": 2, "differences": False}
    assert adjust_plan("granger", gr, SERIES)[1]["time"] == "Yil"
    # the year as the only tested series, or as a Granger variable, is left for the user to see
    assert adjust_plan("unit_root", {**ur, "columns": ["Yil"]}, SERIES)[1] == {**ur, "columns": ["Yil"]}
    assert adjust_plan("granger", {**gr, "x": "Yil"}, SERIES)[1]["time"] is None
    assert adjust_plan("granger", gr, PANEL)[2] == []


def test_d3_ols_on_panel_becomes_panel_after_d1():
    tool, params, notes = adjust_plan("ols", OLS, PANEL)
    assert tool == "panel"
    assert params == {
        "y": "ln_YHM",
        "x": ["Investitsiya"],
        "entity": "Hudud",
        "time": "Yil",
        "model": "compare",
        "time_effects": False,
        "cov": "clustered",
    }
    assert len(notes) == 2 and "pooled OLS, FE va RE" in notes[1]


def test_d3_keeps_ols_when_the_switch_would_change_the_model():
    # log(y) requested on a level variable: the panel tool has no log_y, so the plan stays OLS
    assert adjust_plan("ols", {**OLS, "y": "YHM"}, PANEL)[0] == "ols"
    # the entity or time column is itself a regressor
    assert adjust_plan("ols", {**OLS, "x": ["Yil"]}, PANEL)[0] == "ols"
    # other tools are untouched
    assert adjust_plan("correlation", {"columns": ["a", "b"], "method": "pearson"}, PANEL)[2] == []


def test_planner_prompt_carries_the_structure_hint():
    columns = [{"name": "Yil", "type": "integer", "missing": 0}]
    ds = SimpleNamespace(title="Hududlar", rows=224, columns=columns)
    system = plan_messages(ds, "Savol", PANEL)[0].content
    assert describe_uz(PANEL) in system and "entity=«Hudud», time=«Yil»" in system
    assert "log_y=true qo‘ymang" in system
    assert "Ma’lumot tuzilmasi" not in plan_messages(ds, "Savol")[0].content


def _series_frame(n=60, seed=7):
    import numpy as np

    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "Yil": range(1960, 1960 + n),
            "walk1": np.cumsum(rng.normal(size=n)),
            "walk2": np.cumsum(rng.normal(size=n)),
            "noise1": rng.normal(size=n),
            "noise2": rng.normal(size=n),
        }
    )


def test_d4_granger_on_non_stationary_levels_uses_differences():
    frame = _series_frame()
    gr = {"y": "walk1", "x": "walk2", "time": "Yil", "max_lag": 2, "differences": False}
    tool, params, notes = adjust_plan("granger", gr, SERIES, frame)
    assert params["differences"] is True and len(notes) == 1
    assert notes[0].startswith("darajada nostatsionar qator (") and "birinchi farqlar" in notes[0]
    # stationary series, an explicit differences=true, no frame, or too few rows: the plan is kept
    noise = {**gr, "y": "noise1", "x": "noise2"}
    assert adjust_plan("granger", noise, SERIES, frame) == ("granger", noise, [])
    assert adjust_plan("granger", {**gr, "differences": True}, SERIES, frame)[2] == []
    assert adjust_plan("granger", gr, SERIES, None)[1]["differences"] is False
    assert adjust_plan("granger", {**gr, "max_lag": 8}, SERIES, frame.head(30))[2] == []
