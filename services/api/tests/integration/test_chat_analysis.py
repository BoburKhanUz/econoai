"""Analysis turns inside a chat conversation (chat-first UI) on real PostgreSQL, fake LLM (tests/fakes.py)."""

import pytest
from sqlalchemy import text

from app.auth.service import create_user
from app.llm.types import LLMError
from tests.fakes import FakeProvider
from tests.integration.test_analysis_assistant import OLS_PLAN, PW, client, dataset, result_json
from tests.integration.test_chat import parse_sse

pytestmark = pytest.mark.integration


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    create_user(session, "s1@uni.uz", PW)
    create_user(session, "s2@uni.uz", PW)


def interpretation(res) -> str:
    coef = next(row for row in res["tables"][0]["rows"] if row[0] == "x")
    return f"x bir birlikka oshsa, y o‘rtacha {coef[1]:.3f} ga oshadi."


def llm(interpret=interpretation, chat_text="Bu natija x ning ta’sirini ko‘rsatadi."):
    def respond(messages):
        if "rejalashtiruvchisisiz" in messages[0].content:
            return OLS_PLAN
        if any("Hisoblangan natija (JSON):" in m.content for m in messages if m.role == "user"):
            return interpret(result_json(messages))
        return chat_text

    return FakeProvider("ollama", "local", respond=respond)


def conversation(c) -> str:
    r = c.post("/api/chat/conversations", json={})
    assert r.status_code == 201
    return r.json()["id"]


def analyze(c, conv, **body):
    with c.stream("POST", f"/api/chat/conversations/{conv}/analyze", json=body) as r:
        r.read()
        if r.status_code != 200:
            return r.status_code, r.json()
        return 200, parse_sse(r.text)


def test_analysis_turn_is_saved_with_its_run_and_dataset(env):
    c = client(llm())
    ds, conv = dataset(c), conversation(c)
    status, events = analyze(c, conv, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    assert status == 200
    kinds = [k for k, _ in events if k != "delta"]
    assert kinds == ["turn", "meta", "plan", "result", "start", "done", "saved"]
    ev = dict(events)
    run_id = ev["result"]["run"]["id"]
    assert ev["saved"]["run_id"] == run_id and ev["saved"]["message_id"]

    got = c.get(f"/api/chat/conversations/{conv}").json()
    assert got["title"] == "x y ga qanday ta’sir qiladi?"
    user, answer = got["messages"]
    assert user["role"] == "user" and user["dataset_id"] == ds
    assert user["dataset"] == {"id": ds, "title": "seriya.csv"} or user["dataset"]["id"] == ds
    assert user["analysis_run"] is None
    assert answer["role"] == "assistant" and answer["status"] == "complete"
    assert answer["content"] == ev["done"]["text"]
    assert answer["analysis_run_id"] == run_id
    # The table comes from the stored run, not from the model's text.
    assert answer["analysis_run"]["tool"] == "ols" and answer["analysis_run"]["result"]["tables"]
    assert answer["analysis_run"]["interpretation"] == ev["done"]["text"]
    assert answer["provider"] == "ollama" and answer["locality"] == "local"


def test_given_tool_skips_planning_and_bad_params_are_reported(env):
    model = llm()
    c = client(model)
    ds, conv = dataset(c), conversation(c)
    body = {"dataset_id": ds, "question": "x va y", "tool": "ols", "params": {"y": "y", "x": ["x"]}}
    status, events = analyze(c, conv, **body)
    assert status == 200 and dict(events)["plan"]["tool"] == "ols" and dict(events)["saved"]["run_id"]
    assert not any("rejalashtiruvchisisiz" in call[0].content for call in model.calls)

    status, events = analyze(c, conv, **{**body, "params": {"y": "yo‘q", "x": ["x"]}})
    assert status != 200 or "error" in dict(events)
    if status == 200:
        assert dict(events)["saved"]["run_id"] is None


def test_a_plain_follow_up_sees_the_interpretation_in_its_history(env):
    model = llm()
    c = client(model)
    ds, conv = dataset(c), conversation(c)
    _, events = analyze(c, conv, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    done = dict(events)["done"]["text"]
    with c.stream(
        "POST", f"/api/chat/conversations/{conv}/messages", json={"content": "Soddaroq tushuntir"}
    ) as r:
        r.read()
    sent = model.calls[-1]
    assert [m.role for m in sent[1:]] == ["user", "assistant", "user"]
    assert sent[2].content == done
    assert len(c.get(f"/api/chat/conversations/{conv}").json()["messages"]) == 4


def test_a_confidential_dataset_makes_the_conversation_local_only(env):
    c = client(llm())
    ds, conv = dataset(c, confidential=True), conversation(c)
    status, events = analyze(c, conv, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    assert status == 200
    ev = dict(events)
    assert ev["turn"]["conversation"]["local_only"] is True
    assert ev["turn"]["conversation"]["local_only_reason"] == "sensitive_data"
    assert ev["meta"]["local_only"] is True
    got = c.get(f"/api/chat/conversations/{conv}").json()
    assert got["local_only"] is True


def test_a_local_only_conversation_keeps_the_analysis_local(env):
    c = client(llm())
    ds = dataset(c)
    conv = c.post("/api/chat/conversations", json={"local_only": True}).json()["id"]
    _, events = analyze(c, conv, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    assert dict(events)["meta"]["local_only"] is True


def test_interrupted_interpretation_keeps_the_run_as_a_partial_answer(env):
    def broken(_res):
        raise LLMError("ollama", "upstream", "cut")

    c = client(llm(interpret=broken))
    ds, conv = dataset(c), conversation(c)
    status, events = analyze(c, conv, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    assert status == 200
    kinds = [k for k, _ in events]
    assert "result" in kinds and kinds[-2:] == ["error", "saved"]
    answer = c.get(f"/api/chat/conversations/{conv}").json()["messages"][1]
    assert answer["status"] == "partial" and answer["analysis_run_id"] == dict(events)["result"]["run"]["id"]
    assert answer["error_code"]


def test_ownership_and_validation(env):
    c1, c2 = client(llm()), client(llm(), email="s2@uni.uz")
    ds1, conv1 = dataset(c1), conversation(c1)
    conv2 = conversation(c2)
    assert analyze(c2, conv1, dataset_id=ds1, question="savol")[0] == 404  # someone else's conversation
    assert analyze(c2, conv2, dataset_id=ds1, question="savol")[0] == 404  # someone else's dataset
    status, body = analyze(c1, conv1, dataset_id=ds1, question="   ")
    assert status == 422 and body["detail"] == "Savolni yozing."
    assert c1.get(f"/api/chat/conversations/{conv1}").json()["messages"] == []


def test_deleting_the_run_or_the_dataset_keeps_the_conversation_text(env, session):
    c = client(llm())
    ds, conv = dataset(c), conversation(c)
    _, events = analyze(c, conv, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    run_id = dict(events)["result"]["run"]["id"]
    assert c.delete(f"/api/analysis/runs/{run_id}").status_code == 204
    user, answer = c.get(f"/api/chat/conversations/{conv}").json()["messages"]
    assert answer["analysis_run_id"] is None and answer["analysis_run"] is None and answer["content"]
    assert c.delete(f"/api/datasets/{ds}").status_code == 204
    user, _ = c.get(f"/api/chat/conversations/{conv}").json()["messages"]
    assert user["dataset_id"] is None and user["dataset"] is None and user["content"]
    assert session.execute(text("SELECT count(*) FROM messages")).scalar() == 2


def test_question_back_about_an_attached_file_and_the_answer_in_context(env):
    ask_back = '{"clarify": {"question": "Nima kerak?", "options": ["x va y korrelyatsiyasi", "y prognozi"]}}'
    replies = [ask_back, OLS_PLAN, OLS_PLAN]
    plans = []

    def respond(messages):
        if "rejalashtiruvchisisiz" in messages[0].content:
            plans.append(messages[-1].content)
            return replies.pop(0)
        return "Sharh."

    c = client(FakeProvider("ollama", "local", respond=respond))
    ds, conv = dataset(c), conversation(c)
    _, events = analyze(c, conv, dataset_id=ds, question="Tahlil qiling")
    assert [k for k, _ in events if k != "delta"] == ["turn", "meta", "clarify", "done", "saved"]
    messages = c.get(f"/api/chat/conversations/{conv}").json()["messages"]
    assert messages[1]["content"] == "Nima kerak?" and messages[1]["tool_data"]["dataset_id"] == ds
    _, events = analyze(c, conv, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    assert dict(events)["saved"]["run_id"] and "Nima kerak?" in plans[1]
    analyze(c, conv, dataset_id=ds, question="Endi buni logarifmda")
    assert '"tool": "ols"' in plans[2]


def test_an_analysis_written_again_replaces_the_answer_only_when_complete(env):
    failing = [False]

    def interpret(res):
        if failing[0]:
            raise LLMError("ollama", "upstream", "cut")
        return interpretation(res)

    c = client(llm(interpret=interpret))
    ds, conv = dataset(c), conversation(c)
    body = {"dataset_id": ds, "question": "x y ga qanday ta’sir qiladi?"}

    def messages():
        return c.get(f"/api/chat/conversations/{conv}").json()["messages"]

    analyze(c, conv, **body)
    old = messages()
    failing[0] = True
    _, events = analyze(c, conv, **body, replace=True)
    assert [k for k, _ in events][-2:] == ["error", "saved"] and dict(events)["saved"]["message_id"] is None
    assert messages() == old
    failing[0] = False
    _, events = analyze(c, conv, **body, replace=True)
    new = messages()
    assert [m["id"] for m in new] == [m["id"] for m in old]
    assert new[1]["analysis_run_id"] == dict(events)["saved"]["run_id"] != old[1]["analysis_run_id"]
    assert analyze(c, conv, dataset_id=dataset(c), question=body["question"], replace=True)[0] == 409
