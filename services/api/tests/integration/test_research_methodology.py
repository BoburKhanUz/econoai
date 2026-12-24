"""Methodology (A5/A6) and hypothesis tests on real PostgreSQL with a fake LLM (rule 6)."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.auth.service import create_user
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.main import create_app
from tests.fakes import FakeProvider

pytestmark = pytest.mark.integration
PW = "meth-test-parol-1"
ANSWER = {
    "methods": [{"id": "panel_fe_re", "why": "Hududlar 10 yil kuzatilgan."}, {"id": "deep_learning"}],
    "research_questions": ["Investitsiya YHM ga qanday ta’sir qiladi?"],
    "hypotheses": [
        {"statement": "Investitsiya YHM ni oshiradi", "y": "yhm", "x_main": "invest", "controls": ["mehnat"],
         "expected_sign": "+", "tool": "panel", "entity": "hudud", "time": "yil"},
        {"statement": "Eksport YHM ni oshiradi", "y": "yhm", "x_main": "eksport", "expected_sign": "+",
         "tool": "ols"},
    ],
}  # fmt: skip


def make_csv() -> bytes:
    rng = np.random.default_rng(5)
    lines = ["hudud,yil,invest,mehnat,yhm"]
    for r in range(8):
        effect = rng.normal(0, 2)
        for year in range(2010, 2020):
            inv, lab = rng.normal(10, 2), rng.normal(5, 1)
            y = 3 + 0.6 * inv - 0.8 * lab + effect + rng.normal(0, 0.5)
            lines.append(f"h{r},{year},{inv:.4f},{lab:.4f},{y:.4f}")
    return "\n".join(lines).encode()


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    create_user(session, "m1@uni.uz", PW)
    create_user(session, "m2@uni.uz", PW)


def client(*providers, email="m1@uni.uz") -> TestClient:
    rt = LLMRuntime(
        settings=Settings(_env_file=None),
        providers={p.name: p for p in providers},
        book=ProviderHealthBook(60, 30),
    )
    app = create_app()
    app.dependency_overrides[get_llm_runtime] = lambda: rt
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def dataset(c, confidential=False) -> str:
    r = c.post(
        "/api/datasets",
        params={"filename": "panel.csv", "confidential": str(confidential).lower()},
        content=make_csv(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_methods_catalogue(env):
    r = client().get("/api/research/methods")
    assert r.status_code == 200
    ids = {m["id"]: m for m in r.json()}
    assert ids["panel_fe_re"]["available"] and ids["unit_root"]["available"]
    assert ids["granger_var"]["tool"] == "granger"
    assert ids["cointegration"]["available"] and ids["cointegration"]["tool"] == "cointegration"


def test_methodology_validates_against_dataset_then_hypothesis_is_tested(env):
    llm = FakeProvider("ollama", "local", text=json.dumps(ANSWER, ensure_ascii=False))
    c = client(llm)
    ds = dataset(c)
    r = c.post("/api/research/methodology", json={"question": "Investitsiya hududlar YHM ini oshiradimi?",
                                                   "dataset_id": ds})  # fmt: skip
    assert r.status_code == 200, r.text
    body = r.json()
    assert [m["id"] for m in body["methods"]] == ["panel_fe_re"]
    assert body["methods"][0]["refs"] and body["dataset"]["id"] == ds
    [h] = body["hypotheses"]  # the eksport hypothesis names a missing column: dropped, reported
    assert any("eksport" in d for d in body["dropped"])
    assert h["testable"] and h["tool"] == "panel" and h["spec"]["controls"] == ["mehnat"]
    assert body["check"]["unverified"] == []
    assert body["llm"]["attempts"] == 1

    r = c.post("/api/research/hypotheses/test", json={**h["spec"], "dataset_id": ds})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["run"]["origin"] == "hypothesis" and out["run"]["question"] == "Investitsiya YHM ni oshiradi"
    v = out["verdict"]
    assert v["status"] == "supported" and v["model"] in ("fe", "re") and v["coef"] > 0 and v["p_value"] < 0.05
    assert v["model_reason"].startswith("Hausman testi p =")

    swapped = {**h["spec"], "x_main": "mehnat", "controls": ["invest"], "dataset_id": ds}
    wrong = c.post("/api/research/hypotheses/test", json=swapped)
    assert wrong.json()["verdict"]["status"] == "opposite"

    # another user cannot test on this dataset
    other = client(email="m2@uni.uz")
    assert (
        other.post("/api/research/hypotheses/test", json={**h["spec"], "dataset_id": ds}).status_code == 404
    )


def test_bad_json_gets_one_repair_round(env):
    replies = iter(["kechirasiz", json.dumps(ANSWER)])
    llm = FakeProvider("ollama", "local", respond=lambda m: next(replies))
    c = client(llm)
    r = c.post("/api/research/methodology", json={"question": "Investitsiya va o‘sish bog‘liqligi qanday?"})
    assert r.status_code == 200, r.text
    assert r.json()["llm"]["attempts"] == 2 and "JSON" in llm.calls[1][-1].content
    assert all(h["testable"] is False for h in r.json()["hypotheses"])


def test_confidential_dataset_never_reaches_a_cloud_model(env):
    cloud = FakeProvider("anthropic", "cloud", text=json.dumps(ANSWER))
    c = client(cloud)
    ds = dataset(c, confidential=True)
    r = c.post(
        "/api/research/methodology", json={"question": "Investitsiya YHM ni oshiradimi?", "dataset_id": ds}
    )
    assert r.status_code == 503 and "lokal" in r.json()["detail"]
    assert cloud.calls == []


def test_invalid_hypothesis_columns_are_422(env):
    c = client()
    ds = dataset(c)
    spec = {
        "statement": "Eksport ta’siri",
        "y": "yhm",
        "x_main": "eksport",
        "expected_sign": "+",
        "tool": "ols",
    }
    r = c.post("/api/research/hypotheses/test", json={**spec, "dataset_id": ds})
    assert r.status_code == 422 and "eksport" in r.json()["detail"]


def sse(r) -> list[dict]:
    """Events of an SSE response body (keep-alive comments skipped)."""
    out = []
    for block in r.text.split("\n\n"):
        lines = [x for x in block.split("\n") if x and not x.startswith(":")]
        if lines:
            event = lines[0].removeprefix("event: ")
            out.append({"event": event, **json.loads(lines[1].removeprefix("data: "))})
    return out


def test_methodology_stream_gives_the_same_result_as_the_json_endpoint(env):
    llm = FakeProvider("ollama", "local", text=json.dumps(ANSWER, ensure_ascii=False))
    c = client(llm)
    ds = dataset(c)
    q = {"question": "Investitsiya hududlar YHM ini oshiradimi?", "dataset_id": ds}
    r = c.post("/api/research/methodology/stream", json=q)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse(r)
    assert [e["event"] for e in events[:3]] == ["meta", "stage", "start"] and events[-1]["event"] == "done"
    assert events[0]["dataset"]["id"] == ds and events[0]["local_only"] is False
    done = events[-1]
    plain = c.post("/api/research/methodology", json=q).json()
    assert {k: v for k, v in done.items() if k not in ("event", "latency_ms")} == plain
    [h] = done["hypotheses"]
    assert h["testable"] and h["spec"]["controls"] == ["mehnat"]


def test_methodology_stream_errors(env):
    cloud = FakeProvider("anthropic", "cloud", text=json.dumps(ANSWER))
    c = client(cloud)
    ds = dataset(c, confidential=True)
    q = {"question": "Investitsiya YHM ni oshiradimi?", "dataset_id": ds}
    events = sse(c.post("/api/research/methodology/stream", json=q))
    assert events[0]["event"] == "meta" and events[0]["local_only"] is True
    assert events[-1]["event"] == "error" and events[-1]["code"] == "local_required"
    assert "lokal" in events[-1]["message"] and cloud.calls == []
    # someone else's dataset: plain 404 before the stream starts
    other = client(email="m2@uni.uz")
    assert other.post("/api/research/methodology/stream", json=q).status_code == 404
    assert client().post("/api/research/methodology/stream", json={"question": "qisqa"}).status_code == 422
