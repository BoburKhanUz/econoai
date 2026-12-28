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


CLARIFY = (
    '{"clarify": {"question": "Qaysi tahlil kerak?", '
    '"options": ["inflyatsiya prognozi", "inflyatsiya tavsifiy statistika"]}}'
)


def test_question_back_is_stored_and_its_option_continues_on_the_same_table(env):
    m = Model(plan=CLARIFY)
    c = client(m)
    conv = conversation(c)
    _, ev = turn(c, conv, "O‘zbekistonda inflyatsiya")
    assert [k for k in kinds(ev) if k != "ping"] == [
        "turn",
        "route",
        "tool_data",
        "meta",
        "clarify",
        "done",
        "saved",
    ]
    options = dict(ev)["clarify"]["options"]
    answer = stored(c, conv)[1]
    assert answer["content"] == "Qaysi tahlil kerak?" and answer["status"] == "complete"
    assert answer["tool_data"]["kind"] == "clarify" and answer["tool_data"]["options"] == options
    assert answer["analysis_run"] is None and env.datasets() == 1

    m.plan, urls, asked = PLAN, len(env.urls), len(m.provider.calls)
    _, ev = turn(c, conv, options[0])
    assert dict(ev)["route"]["by"] == "rule" and dict(ev)["route"]["tool"] == "data"
    assert dict(ev)["result"]["run"]["tool"] == "forecast"
    assert dict(ev)["tool_data"]["data"]["dataset"]["id"] == answer["tool_data"]["dataset_id"]
    assert env.datasets() == 1 and len(env.urls) == urls  # nothing is loaded again
    prompts = [x[0].content for x in m.provider.calls[asked:]]
    assert not any("yo‘naltiruvchisiz" in p for p in prompts)  # no routing question to the model
    plan_call = next(x for x in m.provider.calls[asked:] if "rejalashtiruvchisisiz" in x[0].content)
    assert plan_call[-1].content == f"Savol: O‘zbekistonda inflyatsiya: {options[0]}"  # joined (ADR-030)
    assert '"clarify"' not in plan_call[0].content  # never two questions back in a row


def test_other_text_after_a_question_back_goes_to_the_router(env):
    m = Model(plan=CLARIFY)
    c = client(m)
    conv = conversation(c)
    turn(c, conv, "O‘zbekistonda inflyatsiya")
    m.route = '{"tool": "chat"}'
    _, ev = turn(c, conv, "Rahmat, hozircha shart emas")
    assert dict(ev)["route"] == {"tool": "chat", "by": "ai", "note": None}


def test_follow_up_sees_the_previous_question_and_new_data_does_not(env):
    m = Model()
    c = client(m)
    conv = conversation(c)
    turn(c, conv, "O‘zbekistonda inflyatsiyani prognoz qil")
    m.route = '{"tool": "previous"}'
    turn(c, conv, "Endi 5 yilga")
    plans = [x for x in m.provider.calls if "rejalashtiruvchisisiz" in x[0].content]
    assert "inflyatsiyani prognoz qil» → {" in plans[1][-1].content
    m.route = ROUTE
    turn(c, conv, "Inflyatsiya 2010-yildan beri qanday?")
    plans = [x for x in m.provider.calls if "rejalashtiruvchisisiz" in x[0].content]
    assert len(plans) == 3 and "oldingi tahlillar" not in plans[2][-1].content


def test_a_question_about_a_value_is_answered_by_the_program(env):
    """Real model, 2026-12-28: «2024 yilda ... qancha» was told as a forecast with a made-up interval."""
    m = Model()
    c = client(m)
    conv = conversation(c)
    _, ev = turn(c, conv, "2020 yilda inflyatsiya qancha bo‘lgan?")
    d = dict(ev)
    assert d["plan"]["tool"] == "dynamics" and d["plan"]["source"] == "rule"
    run = d["result"]["run"]
    value = next(row[2] for row in run["result"]["tables"][0]["rows"] if row[1] == 2020)
    said = d["done"]["text"]
    assert f"2020-yilda {value:.1f}%" in said and "prognoz" not in said.lower()
    assert d["done"]["check"]["unverified"] == [] and d["done"]["check"]["checked"] > 0
    assert len(m.provider.calls) == 1  # only the routing: no plan and no interpretation by the model
    answer = stored(c, conv)[1]
    assert answer["content"] == said and answer["status"] == "complete" and answer["provider"] is None
    assert answer["analysis_run"]["interpretation"] == said and answer["analysis_run"]["has_chart"] is True
    assert c.get(f"/api/analysis/runs/{run['id']}/chart.svg").status_code == 200

    # The Word report does not call it an AI text.
    r = c.post("/api/reports/docx", json={"title": "Q", "sections": [{"kind": "run", "run_id": run["id"]}]})
    lines = [x.text for x in docx.Document(io.BytesIO(r.content)).paragraphs]
    assert "Natija matni" in lines and not any("AI sharhi" in x for x in lines), lines
    assert any("so‘ralgan yillar: 2020" in x for x in lines) and not any("same_unit" in x for x in lines)

    # A forecast of the same table is still the model's plan.
    m.route = '{"tool": "previous"}'
    _, ev = turn(c, conv, "Endi shuni 3 yilga prognoz qil")
    assert dict(ev)["plan"]["tool"] == "forecast"


def test_a_value_from_the_statistics_agency_is_answered_by_the_program_too(env):
    """SIAT columns carry the agency's own name, not one the program gave them."""
    m = Model('{"tool": "data", "indicators": [{"name": "ish haqi", "synonyms_en": []}]}')
    c = client(m)
    _, ev = turn(c, conversation(c), "2024 yilda ish haqi qancha bolgan")
    d = dict(ev)
    assert d["plan"]["tool"] == "dynamics" and d["plan"]["params"]["periods"] == [2024]
    said = d["done"]["text"].replace("\u00a0", " ")
    assert "2024-yilda 4 404 168 so‘m. Bu 2023-yildagidan (3 799 614 so‘m) 15.9% ko‘p." in said, said
