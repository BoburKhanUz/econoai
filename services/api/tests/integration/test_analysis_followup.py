"""Follow-up context and clarifying questions through `stream_ask` on real PostgreSQL, fake LLM (ADR-030).

The chat endpoint does not pass a context yet, so the turns are prepared here the way it will do it."""

import asyncio
import json

import pytest
from sqlalchemy import select

from app.analysis import assistant
from app.core.config import Settings
from app.db.models import AnalysisRun, ChatMessage, User
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from tests.fakes import FakeProvider
from tests.integration.test_analysis_assistant import (
    OLS_PLAN,
    ask,
    by_kind,
    client,
    dataset,
    env,  # noqa: F401 (fixture)
)
from tests.integration.test_chat import parse_sse
from tests.integration.test_chat_analysis import analyze, conversation

pytestmark = pytest.mark.integration
CLARIFY = json.dumps(
    {"clarify": {"question": "Qaysi biri kerak?", "options": ["x prognozi", "y prognozi"]}},
    ensure_ascii=False,
)
FORECAST_Y = '{"tool": "forecast", "params": {"value": "y", "time": "yil", "horizon": 5}}'


def planner(*plans):
    """Fake LLM: the given plans one by one, any other prompt gets a short text without numbers."""
    replies = iter(plans)

    def respond(messages):
        return next(replies) if "rejalashtiruvchisisiz" in messages[0].content else "Sharh."

    return FakeProvider("ollama", "local", respond=respond)


def prepared(session, ds, question, **fields):
    user_id = session.scalar(select(User.id).where(User.email == "s1@uni.uz"))
    p = assistant.prepare(session, user_id, ds, question, None, None)
    for k, v in fields.items():
        setattr(p, k, v)
    return p


def run(p, *providers):
    rt = LLMRuntime(
        settings=Settings(_env_file=None),
        providers={x.name: x for x in providers},
        book=ProviderHealthBook(60, 30),
    )

    async def collect():
        return "".join([ev async for ev in assistant.stream_ask(p, rt)])

    return parse_sse(asyncio.run(collect()))


def kinds(events):
    return [k for k, _ in events if k != "delta"]


def test_a_follow_up_is_planned_with_the_previous_turn(env, session):  # noqa: F811
    c = client(planner(OLS_PLAN))
    ds, conv = dataset(c), conversation(c)
    analyze(c, conv, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    rows = session.scalars(select(ChatMessage).order_by(ChatMessage.id)).all()
    context = assistant.prior_turns(session, rows)
    assert [(t.question, t.tool, t.params["y"]) for t in context] == [
        ("x y ga qanday ta’sir qiladi?", "ols", "y")
    ]

    llm = planner(FORECAST_Y)
    events = run(prepared(session, ds, "Endi buni 5 yilga prognoz qil", context=context), llm)
    assert kinds(events) == ["meta", "plan", "result", "start", "done"]
    assert dict(events)["plan"]["params"]["value"] == "y"
    plan_prompt, interpret_prompt = llm.calls[0], llm.calls[1]
    assert '→ {"tool": "ols", "params": {"y": "y", "x": ["x"]}}' in plan_prompt[-1].content
    # The old result never reaches the interpretation (its numbers would pass for results of this run).
    assert "oldingi tahlillar" not in "".join(m.content for m in interpret_prompt)
    assert "qanday ta’sir qiladi" not in interpret_prompt[-1].content


def test_a_clarifying_question_ends_the_turn_without_a_run(env, session):  # noqa: F811
    ds = dataset(client())
    events = run(prepared(session, ds, "Tahlil qiling", allow_clarify=True), planner(CLARIFY))
    assert kinds(events) == ["meta", "clarify", "done"]
    ev = dict(events)
    assert ev["clarify"] == {"question": "Qaysi biri kerak?", "options": ["x prognozi", "y prognozi"]}
    assert ev["done"].pop("latency_ms") >= 0
    assert ev["done"] == {"text": "Qaysi biri kerak?", "clarify": True, "check": None}
    assert session.scalars(select(AnalysisRun)).all() == []


def test_a_forecast_without_a_named_indicator_is_asked_back_by_code(env, session):  # noqa: F811
    ds = dataset(client())
    events = run(prepared(session, ds, "5 yilga prognoz qiling", allow_clarify=True), planner(FORECAST_Y))
    options = ["5 yilga prognoz qiling: y", "5 yilga prognoz qiling: x"]
    assert dict(events)["clarify"]["options"] == options
    # with an earlier analysis in the conversation the question refers to it: no question back
    turn = assistant.PriorTurn("y tavsifi", "describe", {"columns": ["y"]}, "")
    p = prepared(session, ds, "5 yilga prognoz qiling", allow_clarify=True, context=[turn])
    assert "result" in kinds(run(p, planner(FORECAST_Y)))


def test_no_second_clarification_in_a_row(env, session):  # noqa: F811
    ds = dataset(client())
    asked = assistant.PriorTurn("Prognoz", None, None, "Qaysi biri kerak?")
    llm = planner(CLARIFY, FORECAST_Y)
    events = run(prepared(session, ds, "y", allow_clarify=True, context=[asked]), llm)
    assert "clarify" not in kinds(events) and dict(events)["plan"]["attempts"] == 2
    assert '"clarify"' not in llm.calls[0][0].content
    # a bare column name as the answer completes the question that was asked back
    assert llm.calls[0][-1].content == "Savol: Prognoz: y"


def test_a_bad_clarification_goes_to_the_repair_round(env, session):  # noqa: F811
    ds = dataset(client())
    bad = '{"clarify": {"question": "Nima?", "options": ["birinchisi", "ikkinchisi"]}}'
    llm = planner(bad, OLS_PLAN)
    events = run(prepared(session, ds, "x va y tahlili", allow_clarify=True), llm)
    assert dict(events)["plan"]["tool"] == "ols" and dict(events)["plan"]["attempts"] == 2
    assert "«birinchisi» variantida mavjud ustun" in llm.calls[1][-1].content
    events = run(prepared(session, ds, "x va y tahlili", allow_clarify=True), planner(bad, bad))
    assert kinds(events) == ["meta", "error"] and dict(events)["error"]["code"] == "plan_failed"


def test_the_analysis_page_never_asks_back(env):  # noqa: F811
    c = client(planner(FORECAST_Y))
    _, events = ask(c, dataset_id=dataset(c), question="5 yilga prognoz qiling")
    assert "clarify" not in by_kind(events) and by_kind(events)["plan"][0]["tool"] == "forecast"


def test_personal_data_in_an_earlier_question_keeps_the_plan_local(env, session):  # noqa: F811
    ds = dataset(client())
    turn = assistant.PriorTurn("Menga +998 90 123 45 67 ga yozing", "describe", {}, "")
    cloud = FakeProvider("anthropic", "cloud", text=OLS_PLAN)
    events = run(prepared(session, ds, "Regressiya", context=[turn]), cloud)
    assert cloud.calls == [] and dict(events)["meta"]["local_only"] is True


def test_not_applicable_says_what_the_data_allows(env, session):  # noqa: F811
    ds = dataset(client())
    events = run(prepared(session, ds, "Ob-havo qanday?"), planner('{"tool": null, "reason": "mos emas"}'))
    err = dict(events)["error"]
    assert err["code"] == "not_applicable"
    assert "«x», «y»" in err["message"] and "20 davr («yil»)" in err["message"]
    assert "Johansen" not in err["message"]
