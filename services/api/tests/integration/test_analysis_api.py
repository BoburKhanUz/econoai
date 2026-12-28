"""Analysis runs API on real PostgreSQL with a synthetic uploaded CSV (rule 6)."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.auth.service import create_user
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "an-test-parol-1"


def make_csv() -> bytes:
    rng = np.random.default_rng(3)
    lines = ["yil,x,y"]
    for i, year in enumerate(range(2000, 2020)):
        x = 10 + i + rng.normal(0, 1)
        lines.append(f"{year},{x:.4f},{5 + 1.5 * x + rng.normal(0, 0.5):.4f}")
    return "\n".join(lines).encode()


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    create_user(session, "a1@uni.uz", PW)
    create_user(session, "a2@uni.uz", PW)


def login(email="a1@uni.uz"):
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def dataset(c) -> str:
    r = c.post(
        "/api/datasets",
        params={"filename": "seriya.csv"},
        content=make_csv(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_requires_login(env):
    c = TestClient(create_app())
    assert c.get("/api/analysis/tools").status_code == 401
    assert c.post("/api/analysis/runs", json={}).status_code == 401


def test_tools_list_exposes_param_schemas(env):
    tools = {t["name"]: t for t in login().get("/api/analysis/tools").json()}
    assert set(tools) == {
        "describe",
        "dynamics",
        "correlation",
        "ols",
        "panel",
        "forecast",
        "unit_root",
        "granger",
        "var",
        "irf",
        "cointegration",
        "fevd",
        "engle_granger",
        "did",
        "profitability",
    }
    assert "fixed_costs" in tools["profitability"]["params_schema"]["properties"]
    assert "max_lag" in tools["granger"]["params_schema"]["properties"]
    assert "horizon" in tools["forecast"]["params_schema"]["properties"]


def test_ols_run_is_stored_with_defaults_and_listed(env):
    c = login()
    ds = dataset(c)
    r = c.post("/api/analysis/runs", json={"dataset_id": ds, "tool": "ols", "params": {"y": "y", "x": ["x"]}})
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["params"]["robust"] == "HC1" and run["origin"] == "manual" and run["has_chart"]
    coefs = {row[0]: row[1] for row in run["result"]["tables"][0]["rows"]}
    assert coefs["x"] == pytest.approx(1.5, abs=0.15)
    assert run["result"]["n_obs"] == 20

    listed = c.get("/api/analysis/runs", params={"dataset_id": ds}).json()
    assert [x["id"] for x in listed] == [run["id"]]
    assert c.get(f"/api/analysis/runs/{run['id']}").json()["result"] == run["result"]


def test_forecast_chart_svg_with_interval(env):
    c = login()
    ds = dataset(c)
    params = {"value": "y", "time": "yil", "horizon": 3}
    run = c.post("/api/analysis/runs", json={"dataset_id": ds, "tool": "forecast", "params": params}).json()
    assert [row[0] for row in run["result"]["tables"][0]["rows"]] == [2020, 2021, 2022]
    r = c.get(f"/api/analysis/runs/{run['id']}/chart.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert "ishonch oralig‘i" in r.text and "<script" not in r.text


def test_errors_are_uzbek_and_not_stored(env):
    c = login()
    ds = dataset(c)

    def post(tool, params):
        return c.post("/api/analysis/runs", json={"dataset_id": ds, "tool": tool, "params": params})

    r = post("magic", {})
    assert r.status_code == 422 and "Noma’lum tahlil vositasi" in r.json()["detail"]
    r = post("ols", {"y": "y"})
    assert r.status_code == 422 and "«x» — kiritilmagan" in r.json()["detail"]
    r = post("forecast", {"value": "y", "horizon": 99})
    assert r.status_code == 422 and "«horizon» — juda katta" in r.json()["detail"]
    r = post("ols", {"y": "y", "x": ["yo‘q_ustun"]})
    assert r.status_code == 422 and "yo‘q_ustun" in r.json()["detail"]
    assert c.get("/api/analysis/runs").json() == []


def test_describe_has_no_chart(env):
    c = login()
    ds = dataset(c)
    run = c.post("/api/analysis/runs", json={"dataset_id": ds, "tool": "describe", "params": {}}).json()
    assert run["has_chart"] is False
    assert c.get(f"/api/analysis/runs/{run['id']}/chart.svg").status_code == 404


def test_owner_only_and_cascade_delete(env):
    c1, c2 = login(), login("a2@uni.uz")
    ds = dataset(c1)
    body = {"dataset_id": ds, "tool": "describe", "params": {}}
    assert c2.post("/api/analysis/runs", json=body).status_code == 404
    run = c1.post("/api/analysis/runs", json=body).json()
    for path in (f"/api/analysis/runs/{run['id']}", f"/api/analysis/runs/{run['id']}/chart.svg"):
        assert c2.get(path).status_code == 404
    assert c2.delete(f"/api/analysis/runs/{run['id']}").status_code == 404
    assert c2.get("/api/analysis/runs").json() == []

    assert c1.delete(f"/api/datasets/{ds}").status_code == 204
    assert c1.get(f"/api/analysis/runs/{run['id']}").status_code == 404


def test_delete_run(env):
    c = login()
    ds = dataset(c)
    run = c.post("/api/analysis/runs", json={"dataset_id": ds, "tool": "describe", "params": {}}).json()
    assert c.delete(f"/api/analysis/runs/{run['id']}").status_code == 204
    assert c.get(f"/api/analysis/runs/{run['id']}").status_code == 404
