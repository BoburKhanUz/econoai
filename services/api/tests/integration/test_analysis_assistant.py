"""AI analysis assistant on real PostgreSQL with fake LLM providers (tests/fakes.py, rule 6).

Proves rule 10: the numbers shown come from the computation; the LLM only plans and explains, and any
number in its text that is not in the computed result is flagged and stored as unverified.
"""

import json
import re
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.auth.service import create_user
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.main import create_app
from tests.fakes import FakeProvider
from tests.integration.test_chat import parse_sse

pytestmark = pytest.mark.integration
PW = "as-test-parol-1"
OLS_PLAN = '{"tool": "ols", "params": {"y": "y", "x": ["x"]}}'


def make_csv() -> bytes:
    rng = np.random.default_rng(11)
    lines = ["yil,x,y"]
    for i, year in enumerate(range(2001, 2021)):
        x = 10 + i + rng.normal(0, 1)
        lines.append(f"{year},{x:.4f},{4 + 0.8 * x + rng.normal(0, 0.4):.4f}")
    return "\n".join(lines).encode()


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    create_user(session, "s1@uni.uz", PW)
    create_user(session, "s2@uni.uz", PW)


def client(*providers, email="s1@uni.uz"):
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
        params={"filename": "seriya.csv", "confidential": str(confidential).lower()},
        content=make_csv(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def ask(c, **body):
    with c.stream("POST", "/api/analysis/ask", json=body) as r:
        r.read()
        if r.status_code != 200:
            return r.status_code, r.json()
        return 200, parse_sse(r.text)


def by_kind(events):
    out = {}
    for kind, data in events:
        out.setdefault(kind, []).append(data)
    return out


def result_json(messages) -> dict:
    """What the interpreting LLM was given: the computed result (JSON after the marker)."""
    user = messages[-1].content
    # the JSON is followed by optional blocks (regression direction, column meanings)
    return json.JSONDecoder().raw_decode(user.split("Hisoblangan natija (JSON):\n", 1)[1])[0]


def planner_then(interpretation):
    """Fake LLM: answers the planning prompt with OLS_PLAN, the interpretation prompt via `interpretation`."""

    def respond(messages):
        if "rejalashtiruvchisisiz" in messages[0].content:
            return OLS_PLAN
        return interpretation(result_json(messages))

    return respond


def test_plan_compute_interpret_and_flag_invented_number(env):
    def interpretation(res):
        coef = next(row for row in res["tables"][0]["rows"] if row[0] == "x")
        return (
            f"x bir birlikka oshsa, y o‘rtacha {coef[1]:.3f} ga oshadi (p = {coef[4]:.4f}). "
            f"R² = {res['summary']['r_squared']:.2f}. Elastiklik 42.7 ga teng."
        )

    llm = FakeProvider("ollama", "local", respond=planner_then(interpretation))
    c = client(llm)
    ds = dataset(c)
    status, events = ask(c, dataset_id=ds, question="x y ga qanday ta’sir qiladi?")
    assert status == 200
    ev = by_kind(events)
    assert [k for k, _ in events if k != "delta"] == ["meta", "plan", "result", "start", "done"]
    assert (
        ev["plan"][0]["tool"] == "ols" and ev["plan"][0]["source"] == "llm" and ev["plan"][0]["attempts"] == 1
    )
    run = ev["result"][0]["run"]
    assert run["origin"] == "assistant" and run["question"] == "x y ga qanday ta’sir qiladi?"

    # The interpreting LLM received exactly the computed result, and the computation equals a manual run.
    manual = c.post(
        "/api/analysis/runs", json={"dataset_id": ds, "tool": "ols", "params": {"y": "y", "x": ["x"]}}
    )
    assert manual.json()["result"] == run["result"]
    sent = result_json(llm.calls[-1])
    coef = next(row for row in run["result"]["tables"][0]["rows"] if row[0] == "x")[1]
    assert next(row for row in sent["tables"][0]["rows"] if row[0] == "x")[1] == pytest.approx(coef, rel=1e-5)

    done = ev["done"][0]
    assert done["check"]["unverified"] == ["42.7"]
    assert f"{coef:.3f}" in done["check"]["verified"]

    stored = c.get(f"/api/analysis/runs/{run['id']}").json()
    assert "42.7" in stored["interpretation"]
    assert stored["interpretation_meta"]["check"]["unverified"] == ["42.7"]
    assert stored["interpretation_meta"]["provider"] == "ollama"


def test_numbers_in_plan_text_never_become_results(env):
    """A plan that smuggles 'results' is reduced to tool + validated params; numbers come from the tool."""

    def respond(messages):
        if "rejalashtiruvchisisiz" in messages[0].content:
            fake_result = {"coef": 99.9, "r_squared": 0.99}
            plan = {"tool": "ols", "params": {"y": "y", "x": ["x"]}, "result": fake_result}
            return json.dumps(plan)
        return "Natija yuqorida."

    c = client(FakeProvider("ollama", "local", respond=respond))
    status, events = ask(c, dataset_id=dataset(c), question="Regressiya")
    run = by_kind(events)["result"][0]["run"]
    assert 99.9 not in [row[1] for row in run["result"]["tables"][0]["rows"]]
    assert run["result"]["summary"]["r_squared"] != 0.99
    assert by_kind(events)["plan"][0]["params"] == {
        "y": "y",
        "x": ["x"],
        "robust": "HC1",
        "constant": True,
        "log_y": False,
    }


def test_plan_is_repaired_once(env):
    replies = iter(['{"tool": "ols", "params": {"y": "daromad", "x": ["x"]}}', OLS_PLAN])

    def respond(messages):
        if "rejalashtiruvchisisiz" in messages[0].content:
            return next(replies)
        return "Sharh."

    llm = FakeProvider("ollama", "local", respond=respond)
    c = client(llm)
    status, events = ask(c, dataset_id=dataset(c), question="Regressiya")
    assert by_kind(events)["plan"][0]["attempts"] == 2
    assert "Bunday ustun yo‘q: daromad" in llm.calls[1][-1].content


def test_plan_failure_stores_nothing(env):
    c = client(FakeProvider("ollama", "local", text="Kechirasiz, bilmayman."))
    status, events = ask(c, dataset_id=dataset(c), question="Regressiya")
    err = by_kind(events)["error"][0]
    assert err["code"] == "plan_failed" and "qo‘lda" in err["message"]
    assert c.get("/api/analysis/runs").json() == []


def test_not_applicable_question(env):
    c = client(FakeProvider("ollama", "local", text='{"tool": null, "reason": "savol tahlilga oid emas"}'))
    status, events = ask(c, dataset_id=dataset(c), question="Ob-havo qanday?")
    ev = by_kind(events)
    assert ev["plan"][0]["tool"] is None and ev["error"][0]["code"] == "not_applicable"


def test_confidential_dataset_never_reaches_cloud(env):
    cloud = FakeProvider("anthropic", "cloud", text=OLS_PLAN)
    c = client(cloud)
    status, events = ask(c, dataset_id=dataset(c, confidential=True), question="Regressiya")
    ev = by_kind(events)
    assert ev["meta"][0]["local_only"] is True and ev["meta"][0]["dataset_confidential"] is True
    assert ev["error"][0]["code"] == "local_required"
    assert ev["error"][0]["message"].startswith("Ma’lumotlar to‘plami yoki savol maxfiy")
    assert cloud.calls == []


def test_sensitive_question_is_local_only(env):
    cloud = FakeProvider("anthropic", "cloud", text=OLS_PLAN)
    local = FakeProvider("ollama", "local", respond=planner_then(lambda res: "Sharh."))
    c = client(cloud, local)
    status, events = ask(c, dataset_id=dataset(c), question="Regressiya, menga +998 90 123 45 67 ga yozing")
    ev = by_kind(events)
    assert ev["meta"][0]["local_only"] is True and ev["meta"][0]["privacy_findings"]
    assert cloud.calls == [] and ev["start"][0]["locality"] == "local"


def test_explicit_tool_works_without_any_llm(env):
    c = client()  # no providers configured at all
    ds = dataset(c)
    status, events = ask(c, dataset_id=ds, question="", tool="forecast", params={"value": "y", "time": "yil"})
    ev = by_kind(events)
    assert ev["plan"][0]["source"] == "user"
    run = ev["result"][0]["run"]
    assert [row[0] for row in run["result"]["tables"][0]["rows"]] == [2021, 2022, 2023, 2024, 2025]
    assert ev["error"][0]["code"] == "no_provider"
    assert c.get(f"/api/analysis/runs/{run['id']}").json()["interpretation"] is None


def test_no_llm_without_tool_suggests_manual(env):
    c = client()
    status, events = ask(c, dataset_id=dataset(c), question="Regressiya")
    err = by_kind(events)["error"][0]
    assert err["code"] == "no_provider" and "qo‘lda" in err["message"]


def test_interpret_existing_run(env):
    def respond(messages):
        res = result_json(messages)
        return f"Prognoz modeli: {res['summary']['model']}. Gorizont {res['summary']['horizon']} yil."

    c = client(FakeProvider("ollama", "local", respond=respond))
    ds = dataset(c)
    run = c.post(
        "/api/analysis/runs",
        json={"dataset_id": ds, "tool": "forecast", "params": {"value": "y", "time": "yil"}},
    ).json()
    with c.stream("POST", f"/api/analysis/runs/{run['id']}/interpret", json={}) as r:
        r.read()
        events = parse_sse(r.text)
    done = by_kind(events)["done"][0]
    assert done["check"]["unverified"] == [] and done["run_id"] == run["id"]
    stored = c.get(f"/api/analysis/runs/{run['id']}").json()
    assert stored["interpretation"].startswith("Prognoz modeli:") and stored["origin"] == "manual"


def test_validation_and_ownership(env):
    c1 = client(FakeProvider("ollama", "local"))
    ds = dataset(c1)
    assert ask(c1, dataset_id=ds, question="  ")[0] == 422
    assert ask(c1, dataset_id=ds, question="", tool="garch", params={})[0] == 422
    c2 = client(FakeProvider("ollama", "local"), email="s2@uni.uz")
    assert ask(c2, dataset_id=ds, question="Regressiya")[0] == 404
    run = c1.post("/api/analysis/runs", json={"dataset_id": ds, "tool": "describe", "params": {}}).json()
    assert c2.post(f"/api/analysis/runs/{run['id']}/interpret", json={}).status_code == 404
    assert re.match(r"^\d+$", str(run["id"]))


DEMO = Path(__file__).resolve().parents[4] / "demo" / "data"


def upload(c, name: str) -> str:
    r = c.post(
        "/api/datasets",
        params={"filename": name},
        content=(DEMO / name).read_bytes(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_real_model_mistakes_are_corrected_and_reported(env):
    """The exact plans the real model produced on the demo data in P0-2
    (docs/audit/2026-12-20-p0-ai-planning-real.md): OLS with log_y on ln_YHM for the panel question,
    and a forecast without a time column."""
    plans = iter(
        [
            '{"tool": "ols", "params": {"y": "ln_YHM", "x": ["Investitsiya_aholi_boshiga"], "log_y": true}}',
            '{"tool": "forecast", "params": {"value": "YHM_aholi_boshiga", "time": null, "horizon": 3}}',
        ]
    )
    prompts = []

    def respond(messages):
        if "rejalashtiruvchisisiz" in messages[0].content:
            prompts.append(messages[0].content)
            return next(plans)
        return "Sharh."

    c = client(FakeProvider("ollama", "local", respond=respond))
    status, events = ask(c, dataset_id=upload(c, "hududlar_panel_2010_2025.xlsx"), question="Ta’sir?")
    plan = by_kind(events)["plan"][0]
    assert "obyekt ustuni «Hudud» (14 ta), vaqt ustuni «Yil» (16 davr)" in prompts[0]
    assert plan["tool"] == "panel" and plan["params"]["entity"] == "Hudud" and plan["params"]["time"] == "Yil"
    assert "log_y" not in plan["params"] and len(plan["adjustments"]) == 2
    summary = by_kind(events)["result"][0]["run"]["result"]["summary"]
    assert summary["entities"] == 14 and "hausman_p" in summary

    status, events = ask(c, dataset_id=upload(c, "respublika_2010_2025.xlsx"), question="Prognoz?")
    plan = by_kind(events)["plan"][0]
    assert "vaqt qatori, vaqt ustuni «Yil» (16 davr)" in prompts[1]
    assert plan["params"]["time"] == "Yil" and plan["adjustments"] == ["vaqt ustuni «Yil» qo‘yildi"]
    periods = [r[0] for r in by_kind(events)["result"][0]["run"]["result"]["tables"][0]["rows"]]
    assert periods == [2026, 2027, 2028]


def test_granger_on_non_stationary_levels_is_run_on_differences(env):
    """P1-2 real-model finding: the model asked for Granger on levels of two I(1) series (ADF p 0.77 and 0.92
    on the demo data, docs/audit/2026-12-20-p1-adf-granger.md §4). D4 switches to first differences."""

    def respond(messages):
        if "rejalashtiruvchisisiz" in messages[0].content:
            return (
                '{"tool": "granger", "params": {"y": "ln_YHM", "x": "ln_Investitsiya", "time": "Yil", '
                '"max_lag": 1, "differences": false}}'
            )
        return "Sharh."

    c = client(FakeProvider("ollama", "local", respond=respond))
    status, events = ask(c, dataset_id=upload(c, "respublika_2010_2025.xlsx"), question="Granger?")
    plan = by_kind(events)["plan"][0]
    assert plan["params"]["differences"] is True
    assert len(plan["adjustments"]) == 1
    assert "«ln_YHM» ADF p = 0.766" in plan["adjustments"][0] and "birinchi farqlar" in plan["adjustments"][0]
    summary = by_kind(events)["result"][0]["run"]["result"]["summary"]
    assert summary["series"] == "1-farq" and summary["n_obs"] == 15


def test_interpretation_contradicting_the_result_is_reported(env):
    """N-2: the claim check runs on the interpretation; the finding is in `done` and stored with the run."""
    text = "x koeffitsiyenti statistik jihatdan ahamiyatsiz, shuning uchun x ning y ga ta’siri yo‘q."
    c = client(FakeProvider("ollama", "local", text=text))
    ds = dataset(c)
    body = {"dataset_id": ds, "tool": "ols", "params": {"y": "y", "x": ["x"]}}
    run = c.post("/api/analysis/runs", json=body).json()
    coef = next(t for t in run["result"]["tables"] if t["name"] == "coefficients")
    assert next(row for row in coef["rows"] if row[0] == "x")[4] < 0.05  # x is significant in the fixture
    with c.stream("POST", f"/api/analysis/runs/{run['id']}/interpret", json={}) as r:
        r.read()
        events = parse_sse(r.text)
    claims = by_kind(events)["done"][0]["check"]["claims"]
    assert [(f["subject"], f["claim"]) for f in claims["contradictions"]] == [("x", "ahamiyatsiz")]
    stored = c.get(f"/api/analysis/runs/{run['id']}").json()
    assert stored["interpretation_meta"]["check"]["claims"] == claims
