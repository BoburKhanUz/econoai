"""Official data as a chat tool (ADR-028, ADR-029) on real PostgreSQL. World Bank and SIAT answer
with recorded real responses; the language model is a fake. No network."""

import io

import docx
import httpx
import pytest
from sqlalchemy import text

from app.auth.service import create_user
from app.core.config import Settings, get_settings
from app.datasources import service as wb_service
from app.datasources import siat_service
from app.datasources.siat import SiatClient
from app.datasources.worldbank import WorldBankClient
from app.db.models import User
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from tests.fakes import FakeProvider
from tests.integration.test_auto_data import Env
from tests.integration.test_chat_tools import conversation, kinds, stored, turn
from tests.integration.test_documents import PW, login

pytestmark = pytest.mark.integration
ROUTE = (
    '{"tool": "data", "indicators": [{"name": "inflyatsiya", "synonyms_en": ["inflation"]}], '
    '"country": "UZB", "year_from": null, "year_to": null}'
)
PLAN = '{"tool": "forecast", "params": {"value": "inflyatsiya", "time": "Yil", "horizon": 3}, "reason": "r"}'


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    session.execute(text("TRUNCATE connector_cache"))
    session.commit()
    siat_service.clear_memo()
    user: User = create_user(session, "d1@uni.uz", PW)
    e = Env(session, user.id)
    options = {"user_agent": "EconoAI/0.1 (test)", "retries": 0, "transport": httpx.MockTransport(e.handler)}
    monkeypatch.setattr(wb_service, "client_from_settings", lambda: WorldBankClient(**options))
    monkeypatch.setattr(siat_service, "client_from_settings", lambda: SiatClient(**options))
    yield e
    siat_service.clear_memo()


class Model:
    def __init__(self, route=ROUTE, plan=PLAN):
        self.route, self.plan = route, plan
        self.provider = FakeProvider("ollama", "local", respond=self.respond)

    def respond(self, messages):
        system = messages[0].content
        if "yo‘naltiruvchisiz" in system:
            return self.route
        if "rejalashtiruvchisisiz" in system:
            return self.plan
        return "Prognoz jadvalda ko‘rsatilgan."


def client(model):
    c = login("d1@uni.uz")
    rt = LLMRuntime(Settings(_env_file=None), {"ollama": model.provider}, ProviderHealthBook(60, 30))
    c.app.dependency_overrides[get_llm_runtime] = lambda: rt
    return c


def test_question_loads_official_data_and_computes(env):
    m = Model()
    c = client(m)
    conv = conversation(c)
    status, ev = turn(c, conv, "O‘zbekistonda inflyatsiyani 3 yilga prognoz qil")
    got = kinds(ev)
    assert status == 200 and got[:3] == ["turn", "route", "tool_data"], ev
    assert got[-2:] == ["done", "saved"] and got.count("done") == 1 and "result" in got
    d = dict(ev)
    assert d["route"] == {"tool": "data", "by": "ai", "note": None}
    data = d["tool_data"]["data"]
    assert data["indicators"][0]["id"] == "FP.CPI.TOTL.ZG" and data["indicators"][0]["url"].startswith(
        "https://"
    )
    run = d["result"]["run"]
    assert run["dataset_id"] == data["dataset"]["id"] and d["saved"]["run_id"] == run["id"]
    answer = stored(c, conv)[1]
    assert answer["tool"] == "data" and answer["tool_data"] == data
    assert answer["analysis_run"]["id"] == run["id"] and answer["content"] == d["done"]["text"]

    # «Endi …»: the same table again, no new request to the statistics services.
    sent = len(env.urls)
    m.route = '{"tool": "previous"}'
    _, ev = turn(c, conv, "Endi shuni 5 yilga prognoz qil")
    again = dict(ev)
    assert again["tool_data"]["data"]["dataset"] == data["dataset"] and len(env.urls) == sent
    assert again["result"]["run"]["id"] != run["id"]


def test_report_cites_both_publishers_of_a_joined_table(env):
    """CC BY 4.0: inflation is the World Bank's, wages are SIAT's; the report must name both."""
    route = (
        '{"tool": "data", "indicators": [{"name": "inflyatsiya", "synonyms_en": []}, '
        '{"name": "ish haqi", "synonyms_en": []}]}'
    )
    plan = '{"tool": "describe", "params": {}, "reason": "tavsif"}'
    c = client(Model(route=route, plan=plan))
    _, ev = turn(c, conversation(c), "Ish haqi va inflyatsiya qanday o‘zgargan?")
    run = dict(ev)["saved"]["run_id"]
    section = {"kind": "run", "run_id": run, "include_interpretation": False}
    r = c.post("/api/reports/docx", json={"title": "Aralash", "sections": [section]})
    assert r.status_code == 200, r.text
    lines = [x.text for x in docx.Document(io.BytesIO(r.content)).paragraphs]
    refs = lines[[i for i, x in enumerate(lines) if "dabiyotlar" in x][-1] :]
    assert any("World Development Indicators" in x for x in refs), refs
    assert any("SIAT" in x for x in refs), refs
    source = [x for x in lines if "«" in x and "World Bank" in x and "Statistika agentligi" in x]
    assert len(source) == 1, lines


def test_unknown_indicator_is_explained_and_nothing_is_computed(env):
    route = '{"tool": "data", "indicators": [{"name": "kosmik turizm", "synonyms_en": ["space tourism"]}]}'
    c = client(Model(route=route))
    conv = conversation(c)
    _, ev = turn(c, conv, "Kosmik turizm daromadi qanday o‘zgargan?")
    assert kinds(ev) == ["turn", "route", "error", "saved"]
    assert dict(ev)["error"]["code"] == "no_match" and "yuklang" in dict(ev)["error"]["message"]
    answer = stored(c, conv)[1]
    assert answer["status"] == "error" and answer["analysis_run"] is None and env.datasets() == 0


def test_personal_data_is_never_turned_into_a_statistics_request(env):
    c = client(Model())
    conv = conversation(c)
    _, ev = turn(c, conv, "JSHSHIR 31234567890123 uchun inflyatsiyani ko‘rsat", tool="data")
    assert dict(ev)["error"]["code"] == "unavailable" and env.urls == []


def test_services_down_is_an_error_message(env):
    env.down = {"api.worldbank.org", "data360api.worldbank.org", "api.siat.stat.uz"}
    c = client(Model())
    _, ev = turn(c, conversation(c), "Inflyatsiya qanday o‘zgargan?")
    assert "error" in kinds(ev) and kinds(ev)[-1] == "saved" and env.datasets() == 0
