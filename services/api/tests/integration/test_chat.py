"""Chat API on real PostgreSQL; LLM providers are test fakes injected via dependency override."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.main import create_app
from tests.fakes import FakeProvider

pytestmark = pytest.mark.integration
PW = "chat-test-parol-1"


def runtime(*providers, **settings_kw) -> LLMRuntime:
    return LLMRuntime(
        settings=Settings(_env_file=None, **settings_kw),
        providers={p.name: p for p in providers},
        book=ProviderHealthBook(60, 30),
    )


@pytest.fixture
def app_factory(session):
    def make(rt: LLMRuntime | None = None):
        app = create_app()
        if rt is not None:
            app.dependency_overrides[get_llm_runtime] = lambda: rt
        return app

    return make


def logged_in(app, email="a@uni.uz") -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200
    return c


@pytest.fixture
def users(session):
    return create_user(session, "a@uni.uz", PW), create_user(session, "b@uni.uz", PW)


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.split("\n\n"):
        lines = [ln for ln in block.split("\n") if ln and not ln.startswith(":")]
        if not lines:
            continue
        ev = next(ln[7:] for ln in lines if ln.startswith("event: "))
        data = json.loads("\n".join(ln[6:] for ln in lines if ln.startswith("data: ")))
        events.append((ev, data))
    return events


def send(client, conv_id, content):
    with client.stream("POST", f"/api/chat/conversations/{conv_id}/messages", json={"content": content}) as r:
        assert r.status_code == 200, r.read()
        assert r.headers["content-type"].startswith("text/event-stream")
        assert "no-transform" in r.headers["cache-control"]
        return parse_sse(r.read().decode())


def new_conv(client, **kw):
    r = client.post("/api/chat/conversations", json=kw)
    assert r.status_code == 201
    return r.json()


# --- auth and ownership --------------------------------------------------------------------------


def test_chat_requires_login(app_factory):
    c = TestClient(app_factory())
    assert c.get("/api/chat/conversations").status_code == 401
    assert c.post("/api/chat/conversations", json={}).status_code == 401


def test_users_cannot_see_each_others_conversations(app_factory, users):
    app = app_factory(runtime(FakeProvider("ollama", "local")))
    a, b = logged_in(app, "a@uni.uz"), logged_in(app, "b@uni.uz")
    conv = new_conv(a, title="A ning suhbati")
    assert [c["id"] for c in a.get("/api/chat/conversations").json()] == [conv["id"]]
    assert b.get("/api/chat/conversations").json() == []
    for r in (
        b.get(f"/api/chat/conversations/{conv['id']}"),
        b.patch(f"/api/chat/conversations/{conv['id']}", json={"title": "x"}),
        b.delete(f"/api/chat/conversations/{conv['id']}"),
        b.post(f"/api/chat/conversations/{conv['id']}/messages", json={"content": "salom"}),
    ):
        assert r.status_code == 404 and r.json()["detail"] == "Suhbat topilmadi."


# --- streaming and persistence -------------------------------------------------------------------


def test_stream_and_persist_answer_from_local_model(app_factory, users):
    local = FakeProvider("ollama", "local", text="YaIM — yalpi ichki mahsulot.")
    app = app_factory(runtime(local))
    a = logged_in(app)
    conv = new_conv(a)
    events = send(a, conv["id"], "  YaIM nima?  ")
    kinds = [e for e, _ in events]
    assert kinds[0] == "meta" and kinds[1] == "start" and kinds[-1] == "done"
    meta, start, done = events[0][1], events[1][1], events[-1][1]
    assert meta["route_reason"] == "local_first" and meta["local_only"] is False
    assert start == {"provider": "ollama", "model": "ollama-model", "locality": "local", "skipped": []}
    assert "".join(d["text"] for e, d in events if e == "delta") == "YaIM — yalpi ichki mahsulot."
    assert done["output_tokens"] == len(local.text) and done["latency_ms"] >= 0

    full = a.get(f"/api/chat/conversations/{conv['id']}").json()
    assert full["title"] == "YaIM nima?"  # first message becomes the title
    user_msg, answer = full["messages"]
    assert (user_msg["role"], user_msg["content"]) == ("user", "YaIM nima?")
    assert answer["role"] == "assistant" and answer["status"] == "complete"
    assert answer["content"] == local.text and answer["id"] == done["message_id"]
    assert (answer["provider"], answer["model"], answer["locality"]) == ("ollama", "ollama-model", "local")
    # the model got the Uzbek system prompt first
    sent = local.calls[0]
    assert sent[0].role == "system" and "o‘zbek tilida" in sent[0].content


def test_history_is_sent_on_the_next_turn(app_factory, users):
    local = FakeProvider("ollama", "local", text="birinchi javob")
    app = app_factory(runtime(local))
    a = logged_in(app)
    conv = new_conv(a)
    send(a, conv["id"], "birinchi savol")
    send(a, conv["id"], "ikkinchi savol")
    second = local.calls[1]
    assert [(m.role, m.content) for m in second[1:]] == [
        ("user", "birinchi savol"),
        ("assistant", "birinchi javob"),
        ("user", "ikkinchi savol"),
    ]


def test_conversation_list_is_ordered_by_last_activity(app_factory, users):
    app = app_factory(runtime(FakeProvider("ollama", "local")))
    a = logged_in(app)
    first, second = new_conv(a, title="1"), new_conv(a, title="2")
    send(a, first["id"], "yangilash")
    assert [c["id"] for c in a.get("/api/chat/conversations").json()] == [first["id"], second["id"]]


def test_empty_and_too_long_messages_are_rejected_in_uzbek(app_factory, users):
    app = app_factory(runtime(FakeProvider("ollama", "local")))
    a = logged_in(app)
    conv = new_conv(a)
    r = a.post(f"/api/chat/conversations/{conv['id']}/messages", json={"content": "   "})
    assert r.status_code == 422 and r.json()["detail"] == "Xabar bo‘sh bo‘lmasligi kerak."
    r = a.post(f"/api/chat/conversations/{conv['id']}/messages", json={"content": "x" * 9000})
    assert r.status_code == 422 and "juda uzun" in r.json()["detail"]


def test_delete_removes_messages_too(app_factory, users, session):
    app = app_factory(runtime(FakeProvider("ollama", "local")))
    a = logged_in(app)
    conv = new_conv(a)
    send(a, conv["id"], "salom")
    assert a.delete(f"/api/chat/conversations/{conv['id']}").status_code == 204
    assert session.execute(text("SELECT count(*) FROM messages")).scalar() == 0


# --- routing and privacy -------------------------------------------------------------------------


def test_falls_back_to_cloud_when_local_down_for_ordinary_conversation(app_factory, users):
    local = FakeProvider("ollama", "local", fail_with="unreachable")
    cloud = FakeProvider("anthropic", "cloud", text="bulutdan javob")
    app = app_factory(runtime(local, cloud, llm_cloud_enabled=True))
    a = logged_in(app)
    conv = new_conv(a)
    events = send(a, conv["id"], "Inflyatsiya nima?")
    start = next(d for e, d in events if e == "start")
    assert start["provider"] == "anthropic" and start["locality"] == "cloud"
    assert start["skipped"] == [{"provider": "ollama", "kind": "unreachable"}]
    answer = a.get(f"/api/chat/conversations/{conv['id']}").json()["messages"][1]
    assert answer["locality"] == "cloud" and answer["content"] == "bulutdan javob"


def test_sensitive_data_makes_conversation_local_only_and_never_reaches_cloud(app_factory, users):
    local = FakeProvider("ollama", "local", fail_with="unreachable")
    cloud = FakeProvider("anthropic", "cloud")
    app = app_factory(runtime(local, cloud, llm_cloud_enabled=True))
    a = logged_in(app)
    conv = new_conv(a)
    events = send(a, conv["id"], "Mijoz JSHSHIR 31234567890123, kredit tarixini tahlil qiling")
    meta = events[0][1]
    assert meta["local_only"] is True and meta["route_reason"] == "privacy_sensitive_data"
    assert meta["conversation"]["local_only_reason"] == "sensitive_data"
    assert meta["privacy_findings"] == ["JSHSHIR (shaxsiy identifikatsiya raqami)"]
    err = events[-1]
    assert err[0] == "error" and err[1]["code"] == "providers_failed"
    assert "tashqi (bulutli) API ga yuborilmadi" in err[1]["message"]
    assert cloud.calls == []  # the cloud provider was never contacted

    # sticky: a harmless follow-up in the same conversation still stays local
    send(a, conv["id"], "Oddiy savol: YaIM nima?")
    assert cloud.calls == []
    stored = a.get(f"/api/chat/conversations/{conv['id']}").json()
    assert stored["local_only"] is True
    assert stored["messages"][0]["privacy_flags"] == ["pinfl"]
    assert (
        stored["messages"][1]["status"] == "error"
        and stored["messages"][1]["error_code"] == "providers_failed"
    )


def test_user_marked_confidential_conversation_is_local_only_and_cannot_be_unmarked(app_factory, users):
    local = FakeProvider("ollama", "local", text="lokal")
    cloud = FakeProvider("openai", "cloud")
    app = app_factory(runtime(local, cloud, llm_cloud_enabled=True, llm_routing="cloud_first"))
    a = logged_in(app)
    conv = new_conv(a, local_only=True)
    assert conv["local_only"] is True and conv["local_only_reason"] == "user"
    events = send(a, conv["id"], "Dissertatsiya bobim haqida")
    assert events[0][1]["route_reason"] == "conversation_local_only"
    assert next(d for e, d in events if e == "start")["provider"] == "ollama"
    assert cloud.calls == []
    r = a.patch(f"/api/chat/conversations/{conv['id']}", json={"local_only": False})
    assert r.status_code == 409


def test_marking_existing_conversation_confidential(app_factory, users):
    app = app_factory(runtime(FakeProvider("ollama", "local")))
    a = logged_in(app)
    conv = new_conv(a)
    r = a.patch(f"/api/chat/conversations/{conv['id']}", json={"local_only": True, "title": "Maxfiy ish"})
    assert r.status_code == 200 and r.json()["local_only"] is True and r.json()["title"] == "Maxfiy ish"


def test_no_provider_configured_gives_uzbek_error_and_keeps_user_message(app_factory, users):
    app = app_factory(runtime())
    a = logged_in(app)
    conv = new_conv(a)
    events = send(a, conv["id"], "salom")
    assert [e for e, _ in events] == ["meta", "error"]
    assert events[1][1]["code"] == "no_provider" and "sozlanmagan" in events[1][1]["message"]
    msgs = a.get(f"/api/chat/conversations/{conv['id']}").json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"] and msgs[1]["status"] == "error"


def test_error_turns_are_not_sent_as_history(app_factory, users):
    app = app_factory(runtime())
    a = logged_in(app)
    conv = new_conv(a)
    send(a, conv["id"], "birinchi")  # fails: no provider
    local = FakeProvider("ollama", "local")
    app2 = app_factory(runtime(local))
    a2 = logged_in(app2)
    send(a2, conv["id"], "ikkinchi")
    assert [(m.role, m.content) for m in local.calls[0][1:]] == [("user", "birinchi"), ("user", "ikkinchi")]


def test_mid_stream_failure_saves_partial_answer(app_factory, users):
    local = FakeProvider("ollama", "local", text="uzun javob matni", fail_after=4)
    cloud = FakeProvider("openai", "cloud")
    app = app_factory(runtime(local, cloud, llm_cloud_enabled=True))
    a = logged_in(app)
    conv = new_conv(a)
    events = send(a, conv["id"], "savol")
    assert events[-1][0] == "error" and events[-1][1]["code"] == "stream_interrupted"
    assert cloud.calls == []  # no silent switch mid-answer
    answer = a.get(f"/api/chat/conversations/{conv['id']}").json()["messages"][1]
    assert answer["status"] == "partial" and answer["content"] == "uzun"


def test_llm_status_endpoint_reports_configuration(app_factory, users):
    body = logged_in(app_factory()).get("/api/system/llm").json()
    assert body["routing"] == "local_first" and body["cloud_enabled"] is False
    assert {p["name"]: p["status"] for p in body["providers"]} == {
        "ollama": "not_configured",
        "anthropic": "not_configured",
        "openai": "not_configured",
    }


def test_llm_status_is_refused_without_login(app_factory):
    rt = LLMRuntime(
        settings=Settings(_env_file=None, llm_ollama_model="ollama-model"),
        providers={"ollama": FakeProvider("ollama", "local")},
        book=ProviderHealthBook(60, 30),
    )
    # anonymous: nothing at all (QA-1); provider and model names are for signed-in users only
    r = TestClient(app_factory(rt)).get("/api/system/llm")
    assert r.status_code == 401 and r.json()["detail"] == "Tizimga kiring."


def test_llm_status_shows_model_and_detail_to_admins_only(app_factory, users, session):
    rt = LLMRuntime(
        settings=Settings(_env_file=None, llm_ollama_model="ollama-model"),
        providers={"ollama": FakeProvider("ollama", "local")},
        book=ProviderHealthBook(60, 30),
    )
    create_user(session, "boss@uni.uz", PW, role="admin")
    app = app_factory(rt)
    body = logged_in(app, "boss@uni.uz").get("/api/system/llm").json()
    ollama = next(p for p in body["providers"] if p["name"] == "ollama")
    assert ollama == {
        "name": "ollama",
        "locality": "local",
        "model": "ollama-model",
        "status": "ok",
        "detail": None,
    }
    # an ordinary user sees the states (the chat page needs them), not model names or error details
    body = logged_in(app).get("/api/system/llm").json()
    ollama = next(p for p in body["providers"] if p["name"] == "ollama")
    assert ollama == {"name": "ollama", "locality": "local", "model": None, "status": "ok", "detail": None}
    anthropic = next(p for p in body["providers"] if p["name"] == "anthropic")
    assert anthropic["status"] == "not_configured" and anthropic["detail"] is None
