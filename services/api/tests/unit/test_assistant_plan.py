"""Plan parsing/validation for the AI analysis assistant (no LLM, no DB)."""

from types import SimpleNamespace

import pytest

from app.analysis.assistant import (
    PlanError,
    context_texts,
    parse_plan,
    plan_messages,
    tool_signatures,
    validate_plan,
)
from app.analysis.numbers import check_numbers
from app.analysis.types import AnalysisResult, Series, result_numbers

DS = SimpleNamespace(
    title="Hududlar",
    rows=40,
    columns=[
        {"name": "yil", "type": "integer", "missing": 0},
        {"name": "hudud", "type": "text", "missing": 0},
        {"name": "inflyatsiya", "type": "numeric", "missing": 2},
        {"name": "yaim", "type": "numeric", "missing": 0},
    ],
)


def test_signatures_list_every_tool_with_defaults():
    s = tool_signatures()
    for name in ("describe(", "correlation(", "ols(", "panel(", "forecast("):
        assert name in s
    assert "horizon: integer = 5" in s and '"fe"|"re"|"pooled"|"compare"' in s


def test_plan_prompt_has_columns_but_no_data_values():
    system = plan_messages(DS, "Inflyatsiya prognozi?")[0].content
    assert "- inflyatsiya: numeric, 2" in system and "40 qator" in system


def test_parse_plan_accepts_fenced_json_with_prose():
    text = 'Mana reja:\n```json\n{"tool": "forecast", "params": {"value": "inflyatsiya", "time": "yil"}}\n```'
    assert parse_plan(text)["tool"] == "forecast"


@pytest.mark.parametrize("text", ["salom", "{tool: forecast}", '{"params": {}}'])
def test_parse_plan_rejects_garbage(text):
    with pytest.raises(PlanError):
        parse_plan(text)


def test_validate_fills_defaults():
    tool, params, fixes = validate_plan(
        {"tool": "forecast", "params": {"value": "inflyatsiya", "time": "yil"}}, DS
    )
    assert tool == "forecast" and params["horizon"] == 5 and params["method"] == "auto" and fixes == []


def test_validate_corrects_unique_near_miss_column_names():
    # Observed with gemma4:e4b: "inflatsiya" for the column "inflyatsiya", repeated even after a repair round.
    tool, params, fixes = validate_plan({"tool": "ols", "params": {"y": "inflatsiya", "x": ["YAIM"]}}, DS)
    assert params["y"] == "inflyatsiya" and params["x"] == ["yaim"]
    assert fixes == ["inflatsiya → inflyatsiya", "YAIM → yaim"]


def test_validate_rejects_unknown_columns_tools_and_bad_params():
    with pytest.raises(PlanError, match="Bunday ustun yo‘q: eksport"):
        validate_plan({"tool": "ols", "params": {"y": "inflyatsiya", "x": ["eksport"]}}, DS)
    with pytest.raises(PlanError, match="Noma’lum tahlil vositasi"):
        validate_plan({"tool": "garch", "params": {}}, DS)
    with pytest.raises(PlanError, match="horizon"):
        validate_plan({"tool": "forecast", "params": {"value": "yaim", "horizon": 500}}, DS)


def test_history_years_given_to_the_llm_are_not_flagged():
    # Seen with a real model: years from history_tail were reported as unverified.
    r = AnalysisResult(
        tool="forecast", series=[Series(name="history", x=[2022, 2023, 2024], y=[8.1, 9.0, 9.8])]
    )
    text = "2024 yilda inflyatsiya 9.8 edi, 2022 yilda 8.1."
    check = check_numbers(text, result_numbers(r), context_texts(None, {}, r, DS))
    assert check.unverified == []
