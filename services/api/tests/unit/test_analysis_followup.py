"""Follow-up context and clarifying questions of the analysis planner (ADR-030); no LLM, no DB."""

import json
from types import SimpleNamespace

import pytest

from app.analysis.assistant import (
    COLUMN_FIELDS,
    TOOL_LABELS_UZ,
    PlanError,
    parse_plan,
    plan_messages,
)
from app.analysis.followup import (
    CLARIFY_RULE,
    ClarifyError,
    PriorTurn,
    answered_question,
    clean_clarify,
    context_block,
    data_allows_uz,
    forecast_choice,
    last_was_clarification,
    prior_turns,
)
from app.analysis.structure import Structure


def _ds(*numeric, text=(), time="yil", provenance=None):
    columns = [{"name": time, "type": "integer", "missing": 0}] if time else []
    columns += [{"name": c, "type": "text", "missing": 0} for c in text]
    columns += [{"name": c, "type": "numeric", "missing": 0} for c in numeric]
    return SimpleNamespace(title="Makro", rows=20, columns=columns, provenance=provenance)


DS = _ds("YaIM_jami", "YaIM_jon_boshiga", "Eksport", "ln_Eksport")
FORECAST = {"value": "Eksport", "time": "yil", "horizon": 3, "method": "auto", "confidence": 0.95}


# --- prompt ---------------------------------------------------------------------------------------


def test_the_prompt_is_unchanged_without_context_and_clarification():
    plain = plan_messages(DS, "Eksport prognozi?")
    assert plan_messages(DS, "Eksport prognozi?", None, None, False) == plain
    assert plan_messages(DS, "Eksport prognozi?", None, [], False) == plain
    assert plain[1].content == "Savol: Eksport prognozi?" and "clarify" not in plain[0].content


def test_context_goes_before_the_question_and_the_clarify_rule_to_the_end_of_the_system_prompt():
    system, user = plan_messages(
        DS, "Endi importni ham", None, [PriorTurn("Eksport prognozi", "forecast", FORECAST, "")], True
    )
    assert system.content == plan_messages(DS, "x")[0].content + CLARIFY_RULE
    assert user.content.endswith("\n\nSavol: Endi importni ham")
    assert '1. «Eksport prognozi» → {"tool": "forecast", "params": ' in user.content


def test_context_block_is_compact():
    block = context_block([PriorTurn("Savol", "forecast", FORECAST, "")], {"Eksport", "yil"}, COLUMN_FIELDS)
    plan = json.loads(block.split("→ ", 1)[1].split("\n", 1)[0])
    assert plan == {"tool": "forecast", "params": {"value": "Eksport", "time": "yil", "horizon": 3}}


def test_context_block_leaves_out_columns_of_another_dataset():
    turn = PriorTurn("Savol", "ols", {"y": "Import", "x": ["Eksport", "Narx"], "log_y": True}, "")
    block = context_block([turn], {"Eksport"}, COLUMN_FIELDS)
    assert "Import" not in block and "Narx" not in block and '"x": ["Eksport"], "log_y": true' in block


def test_context_block_keeps_three_turns_and_shows_a_clarification_as_a_question():
    turns = [PriorTurn(f"savol {i}", "describe", {}, "") for i in range(4)]
    block = context_block([*turns, PriorTurn("Prognoz", None, None, "Qaysi biri?")], set(), COLUMN_FIELDS)
    assert "savol 1" not in block and "savol 2" in block and "savol 3" in block
    assert "3. «Prognoz» → aniqlashtiruvchi savol berildi: «Qaysi biri?»" in block
    assert context_block([], set(), COLUMN_FIELDS) == ""


# --- parse ----------------------------------------------------------------------------------------


def test_clarify_is_parsed_only_when_allowed():
    text = '{"clarify": {"question": "Qaysi?", "options": ["a", "b"]}}'
    assert parse_plan(text, allow_clarify=True)["clarify"]["question"] == "Qaysi?"
    with pytest.raises(PlanError):
        parse_plan(text)
    # a chosen tool wins over a question written next to it
    both = '{"tool": "ols", "params": {}, "clarify": {"question": "Qaysi?", "options": []}}'
    assert parse_plan(both, allow_clarify=True)["tool"] == "ols"


# --- validation of the model's question -----------------------------------------------------------


def clean(question="Qaysi ko‘rsatkich?", options=("YaIM_jami", "YaIM_jon_boshiga"), ds=DS, contexts=()):
    return clean_clarify({"question": question, "options": list(options)}, ds, TOOL_LABELS_UZ, contexts)


def test_a_good_clarification_is_normalized():
    got = clean("Qaysi  ko‘rsatkich kerak.", ["YaIM_jami  prognozi", "YaIM jon boshiga prognozi"])
    assert got == {
        "question": "Qaysi ko‘rsatkich kerak?",
        "options": ["YaIM_jami prognozi", "YaIM jon boshiga prognozi"],
    }
    # real model text: an instruction after the question is dropped
    assert clean("Qaysi biri? Iltimos, aniqlang.")["question"] == "Qaysi biri?"


def test_options_may_differ_by_tool():
    got = clean(options=["Eksport: korrelyatsiya", "Eksport: prognoz"])
    assert len(got["options"]) == 2


@pytest.mark.parametrize(
    "kwargs,message",
    [
        ({"question": " "}, "matni yo‘q"),
        ({"question": "Qaysi " + "juda " * 60 + "?"}, "belgidan oshmasin"),
        ({"options": ["Eksport"]}, "2–4"),
        ({"options": ["Eksport", "eksport "]}, "2–4"),
        ({"options": ["Eksport", "YaIM_jami", "YaIM_jon_boshiga", "ln_Eksport", "prognoz"]}, "2–4"),
        ({"options": ["Eksport", "Boshqa narsa"]}, "«Boshqa narsa»"),
        ({"options": ["Eksport", 5]}, "matnlar ro‘yxati"),
        ({"options": ["Eksport", "Eksport ko‘rsatkichi"]}, "bir xil tahlilni"),
        ({"options": ["Eksport", "YaIM_jami " + "a" * 120]}, "belgidan oshmasin"),
        ({"question": "Какой показатель?"}, "lotin"),
        ({"options": ["Eksport 4521 dan oshgan", "YaIM_jami"]}, "4521"),
    ],
)
def test_bad_clarifications_are_rejected(kwargs, message):
    with pytest.raises(ClarifyError, match=message):
        clean(**kwargs)
    with pytest.raises(ClarifyError):
        clean_clarify("Qaysi?", DS, TOOL_LABELS_UZ)


def test_numbers_of_the_question_may_be_repeated():
    options = ["Eksport 25 yilga", "YaIM_jami 25 yilga"]
    assert clean(options=options, contexts=["25 yilga prognoz"])["options"] == options


def test_short_and_nested_column_names_are_told_apart():
    ds = _ds("x", "y", "Investitsiya", "Investitsiya_aholi_boshiga")
    with pytest.raises(ClarifyError, match="«xarajat»"):
        clean(options=["xarajat", "y"], ds=ds)
    assert clean(options=["Investitsiyani", "Investitsiya_aholi_boshiga ni"], ds=ds)


def test_an_indicator_label_counts_as_a_column():
    meta = {"1": {"column": "siat_1299", "name": "Yalpi hududiy mahsulot", "unit": "mlrd so‘m"}}
    ds = _ds("siat_1299", "siat_1326", provenance={"indicator_meta": meta})
    assert clean(options=["Yalpi hududiy mahsulot", "siat_1326"], ds=ds)


# --- a forecast of a column the user did not choose -------------------------------------------------


@pytest.mark.parametrize("q", ["5 yilga prognoz qiling", "Kelgusi yillar uchun bashorat bering!", "Prognoz"])
def test_a_forecast_question_without_an_indicator_is_asked_back(q):
    got = forecast_choice(q, DS, "ln_Eksport", "yil")
    base = q.rstrip("!")
    assert got["options"] == [f"{base}: {c}" for c in ("YaIM_jami", "YaIM_jon_boshiga", "Eksport")]
    clean_clarify(got, DS, TOOL_LABELS_UZ, [q])  # the code's own question passes the same check


def test_a_name_shared_by_several_columns_is_asked_back_with_the_planned_one_first():
    got = forecast_choice("YaIMni 3 yilga prognoz qiling", DS, "YaIM_jon_boshiga", "yil")
    assert [o.split(": ")[1] for o in got["options"]] == ["YaIM_jon_boshiga", "YaIM_jami"]


@pytest.mark.parametrize(
    "q,column",
    [
        ("Eksportni 3 yilga prognoz qiling", "Eksport"),  # full name
        ("YaIM jon boshiga prognozi", "YaIM_jon_boshiga"),
        ("Jon boshiga YaIM prognozi", "YaIM_jon_boshiga"),
        ("Iqtisodiy o‘sishni prognoz qiling", "YaIM_jami"),  # unknown words: the model's reading stands
        ("Aholiga to‘g‘ri keladigan YaIM prognozi", "YaIM_jon_boshiga"),
    ],
)
def test_a_named_indicator_is_not_asked_back(q, column):
    assert forecast_choice(q, DS, column, "yil") is None


def test_a_single_candidate_is_not_asked_back():
    assert forecast_choice("Prognoz qiling", _ds("Eksport", "ln_Eksport"), "Eksport", "yil") is None


def test_a_wage_is_not_mistaken_for_a_month():
    ds = _ds("oylik_maosh", "narx")
    assert forecast_choice("Oylikni prognoz qiling", ds, "oylik_maosh", "yil") is None


# --- the answer to a clarifying question ------------------------------------------------------------

ASKED = PriorTurn("5 yilga prognoz qiling.", None, None, "Qaysi ko‘rsatkich?")


@pytest.mark.parametrize(
    "answer,planned",
    [
        (
            "Eksport",
            "5 yilga prognoz qiling: Eksport",
        ),  # real model: planned as «no tool fits» when sent alone
        ("YaIM jon boshiga", "5 yilga prognoz qiling: YaIM jon boshiga"),
        ("5 yilga prognoz qiling: Eksport", "5 yilga prognoz qiling: Eksport"),
    ],
)
def test_a_bare_answer_completes_the_clarified_question(answer, planned):
    earlier = PriorTurn("q", "describe", {}, "")
    assert answered_question(answer, [earlier, ASKED], DS) == (planned, [earlier])


def test_a_new_question_after_a_clarification_stands_alone():
    for q in ("Eksport va YaIM korrelyatsiyasi qanday?", "Boshqa savol", "Ha"):
        assert answered_question(q, [ASKED], DS) == (q, [ASKED])
    earlier = PriorTurn("q", "describe", {}, "")
    assert answered_question("Eksport", [earlier], DS) == ("Eksport", [earlier])
    assert answered_question("Eksport", None, DS) == ("Eksport", [])


# --- conversation rows ----------------------------------------------------------------------------


class _Db:
    def __init__(self, rows):
        self.rows, self.queries = rows, 0

    def execute(self, _q):
        self.queries += 1
        return SimpleNamespace(all=lambda: self.rows)


def _msg(i, role, content, run=None, data=None, status="complete"):
    return SimpleNamespace(
        id=i, role=role, content=content, analysis_run_id=run, status=status, tool_data=data
    )


def test_prior_turns_keep_the_last_three_analysis_turns():
    msgs = [
        _msg(1, "user", "q1"),
        _msg(2, "assistant", "s", run=11),
        _msg(3, "user", "q2"),
        _msg(4, "assistant", "s", run=12),
        _msg(5, "user", "oddiy savol"),
        _msg(6, "assistant", "Yaxshimisiz?"),
        _msg(7, "user", "xato bergan savol"),
        _msg(8, "assistant", "", status="error"),
        _msg(9, "user", "run o‘chirilgan"),
        _msg(10, "assistant", "Koeffitsiyent 0.81 ga teng."),
        _msg(11, "user", "prognoz"),
        _msg(12, "assistant", "Qaysi ko‘rsatkich?", data={"kind": "clarify"}),
        _msg(13, "user", "q3"),
        _msg(14, "assistant", "qisman", run=13, status="partial"),
        _msg(15, "user", "hozirgi savol"),
    ]
    db = _Db([(12, "ols", {"y": "a"}), (13, "describe", {})])
    got = prior_turns(db, reversed(msgs))
    assert got == [
        PriorTurn("q2", "ols", {"y": "a"}, ""),
        PriorTurn("prognoz", None, None, "Qaysi ko‘rsatkich?"),
        PriorTurn("q3", "describe", {}, ""),
    ]
    assert not last_was_clarification(got) and last_was_clarification(got[:2])


def test_prior_turns_of_a_new_conversation_need_no_query():
    db = _Db([])
    assert prior_turns(db, [_msg(1, "user", "birinchi savol")]) == [] and db.queries == 0
    assert not last_was_clarification([]) and not last_was_clarification(None)


# --- not applicable -------------------------------------------------------------------------------


def test_data_allows_names_columns_and_time():
    series = data_allows_uz(DS, Structure(time="yil", n_periods=20))
    assert "«YaIM_jami», «YaIM_jon_boshiga», «Eksport», «ln_Eksport»" in series
    assert "20 davr («yil»)" in series and "«YaIM_jami» ni bir necha davrga prognoz qilish" in series

    panel = data_allows_uz(
        _ds("a", "b", text=["hudud"]), Structure(time="yil", entity="hudud", n_entities=14, n_periods=16)
    )
    assert "14 ta obyekt («hudud») bo‘yicha 16 davr" in panel and "prognoz" not in panel

    short = data_allows_uz(DS, Structure(time="yil", n_periods=4))
    assert "prognoz" not in short  # the forecast tool needs at least 8 periods
    assert "va yana 2 ta" in data_allows_uz(_ds(*"abcdefgh"), None)
    assert "raqamli ustun yo‘q" in data_allows_uz(_ds(text=["nomi"], time=None), None)
