"""load_for_question on real PostgreSQL (ADR-029). World Bank and SIAT are MockTransports serving recorded
real responses (tests/fixtures/datasources/auto); the language model is a fake. No network is used."""

import json
import re
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select, text

from app.auth.service import create_user
from app.core.config import get_settings
from app.datasets.column_labels import column_labels
from app.datasets.service import load_frame
from app.datasources import imf_service, siat_service
from app.datasources import service as wb_service
from app.datasources.auto import AutoDataError, load_for_question
from app.datasources.imf import ImfClient
from app.datasources.siat import SiatClient
from app.datasources.worldbank import WorldBankClient
from app.db.models import Dataset
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from tests.fakes import FakeProvider

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "datasources" / "auto"
IMF = FIX.parent / "imf"


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Env:
    def __init__(self, session, user_id):
        self.session, self.user_id = session, user_id
        self.urls: list[str] = []
        self.down: set[str] = set()  # hosts answering 503

    def handler(self, r: httpx.Request) -> httpx.Response:
        self.urls.append(str(r.url))
        if r.url.host in self.down:
            return httpx.Response(503)
        if r.url.host == "api.worldbank.org":
            return self.worldbank(r)
        if r.url.host == "data360api.worldbank.org":
            return httpx.Response(200, json={"count": 0, "value": []})
        if r.url.host == "api.imf.org":
            return self.imf(r)
        if r.url.path == "/sdmx/json/":
            return httpx.Response(200, content=(FIX / "siat_catalog.json").read_bytes())
        m = re.search(r"sdmx_data_(\d+)\.json$", r.url.path)
        f = FIX / f"siat_{m.group(1)}.json"
        return httpx.Response(200, content=f.read_bytes()) if f.exists() else httpx.Response(404)

    def imf(self, r: httpx.Request) -> httpx.Response:
        for part in ("indicator", "country"):
            if f"/CL_WEO_{part.upper()}/" in r.url.path:
                return httpx.Response(200, content=(IMF / f"cl_weo_{part}_trimmed.json").read_bytes())
        m = re.search(r"WEO/([A-Z+]+)\.([A-Z0-9_]+)\.A$", r.url.path)
        f = IMF / f"weo_{m.group(2)}_{m.group(1).replace('+', '-')}.xml"
        f = f if f.exists() else IMF / "weo_NOTACODE_UZB.xml"  # what the IMF answers when it has no series
        return httpx.Response(200, content=f.read_bytes())

    def worldbank(self, r: httpx.Request) -> httpx.Response:
        code = r.url.path.rsplit("/", 1)[1]
        f = FIX / f"wb_v2_{code}.json"
        if not f.exists() or ("/country/" in r.url.path and "/country/UZB/" not in r.url.path):
            return httpx.Response(200, json=[{"message": [{"id": "120", "value": "Invalid value"}]}])
        recorded = json.loads(f.read_text())
        if "/country/" not in r.url.path:
            return httpx.Response(200, json=recorded["indicator"])
        y1, y2 = map(int, r.url.params["date"].split(":"))
        header, rows = recorded["data"]
        return httpx.Response(200, json=[header, [x for x in rows if y1 <= int(x["date"]) <= y2]])

    def datasets(self) -> int:
        self.session.expire_all()
        return self.session.scalar(select(func.count()).select_from(Dataset))

    def get(self, dataset_id) -> Dataset:
        self.session.expire_all()
        return self.session.get(Dataset, dataset_id)


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    session.execute(text("TRUNCATE connector_cache"))
    session.commit()
    siat_service.clear_memo()
    imf_service.clear_memo()
    user = create_user(session, "auto@uni.uz", "auto-test-parol-1")
    e = Env(session, user.id)
    options = {"user_agent": "EconoAI/0.1 (test)", "retries": 0, "transport": httpx.MockTransport(e.handler)}
    monkeypatch.setattr(wb_service, "client_from_settings", lambda: WorldBankClient(**options))
    monkeypatch.setattr(siat_service, "client_from_settings", lambda: SiatClient(**options))
    monkeypatch.setattr(imf_service, "client_from_settings", lambda: ImfClient(**options))
    yield e
    siat_service.clear_memo()
    imf_service.clear_memo()


def runtime(*providers) -> LLMRuntime:
    return LLMRuntime(get_settings(), {p.name: p for p in providers}, ProviderHealthBook(30, 30))


def terms(*names, **more):
    return {"indicators": [{"name": n, "synonyms_en": []} for n in names], **more}


async def load(e: Env, question: str, t=None, rt=None, **kw):
    kw = {"local_only": False, "sensitive": False, "today_year": 2026, **kw}
    return await load_for_question(rt or runtime(), e.user_id, question, terms=t, **kw)


async def test_inflation_question_end_to_end(env):
    reply = '{"indicators": [{"name": "inflyatsiya", "synonyms_en": ["inflation"]}], "country": "UZB"}'
    local = FakeProvider("ollama", "local", text=f"```json\n{reply}\n```")
    question = "O‘zbekistonda inflyatsiya oxirgi 15 yilda qanday o‘zgargan?"
    r = await load(env, question, rt=runtime(local))
    assert question in local.calls[0][-1].content
    assert r.title == "Inflyatsiya (iste’mol narxlari) (O‘zbekiston, 2011–2025)" and r.notes == []
    assert r.indicators == [
        {
            "source": "worldbank",
            "id": "FP.CPI.TOTL.ZG",
            "name": "Inflyatsiya (iste’mol narxlari) — Inflation, consumer prices (annual %)",
            "unit": "yillik, foiz",
            "url": "https://data.worldbank.org/indicator/FP.CPI.TOTL.ZG",
        }
    ]
    ds = env.get(r.dataset_id)
    assert ds.user_id == env.user_id and ds.source == "worldbank" and ds.confidential is False
    frame = load_frame(ds)
    assert list(frame.columns) == ["Yil", "inflyatsiya"] and list(frame["Yil"]) == list(range(2011, 2026))
    recorded = json.loads((FIX / "wb_v2_FP.CPI.TOTL.ZG.json").read_text())["data"][1]
    assert dict(zip(frame["Yil"], frame["inflyatsiya"], strict=True)) == pytest.approx(
        {int(x["date"]): x["value"] for x in recorded if int(x["date"]) >= 2011}
    )
    prov = ds.provenance
    assert prov["source"] == "worldbank" and prov["is_sample"] is False and prov["license"] == "CC BY 4.0"
    assert prov["years"] == [2011, 2025] and prov["retrieved_at"] and prov["request_urls"]
    assert ds.report[0] == "15 ta qator, 2 ta ustun olindi." and "CC BY 4.0" in ds.report[1]
    assert column_labels(ds) == {"inflyatsiya": "Inflyatsiya (iste’mol narxlari), yillik, foiz"}
    meta = ds.provenance["indicator_meta"]["FP.CPI.TOTL.ZG"]
    assert meta["name"] == "Inflation, consumer prices (annual %)"  # the source's own name is kept
    assert not any("inflyatsiya" in u.lower() for u in env.urls)  # only codes leave the server


async def test_two_indicators_from_one_source_are_joined_by_year_and_reused(env):
    t = terms("investitsiya", "YaIM", country="UZB")
    r = await load(env, "Investitsiya va YaIM o‘rtasida bog‘liqlik bormi?", t)
    ds = env.get(r.dataset_id)
    frame = load_frame(ds)
    assert list(frame.columns) == ["Yil", "investitsiya", "yaim"]
    assert list(frame["Yil"]) == list(range(2010, 2026)) and frame.notna().all().all()
    assert [i["id"] for i in r.indicators] == ["NE.GDI.FTOT.CD", "NY.GDP.MKTP.CD"]
    assert any("joriy narxlarda" in n for n in r.notes)
    assert not any("siat" in u for u in env.urls)

    again = await load(env, "Investitsiya YaIMga qanday ta’sir qiladi?", t)
    assert again.dataset_id == r.dataset_id and env.datasets() == 1
    other = await load(env, "Investitsiya va YaIM 2015–2020 yillarda", t)
    assert other.dataset_id != r.dataset_id and env.datasets() == 2


async def test_datasets_are_not_shared_between_users(env):
    mine = await load(env, "inflyatsiya", terms("inflyatsiya"))
    env.user_id = create_user(env.session, "boshqa@uni.uz", "auto-test-parol-2").id
    theirs = await load(env, "inflyatsiya", terms("inflyatsiya"))
    assert theirs.dataset_id != mine.dataset_id and env.get(theirs.dataset_id).user_id == env.user_id


async def test_siat_is_used_for_every_indicator_when_one_exists_only_there(env):
    r = await load(env, "Ish haqi va YaIM", terms("ish haqi", "YaIM"))
    ds = env.get(r.dataset_id)
    assert [i["source"] for i in r.indicators] == ["siat", "siat"] and ds.source == "siat"
    assert [i["id"] for i in r.indicators] == ["500", "1920"]
    assert r.indicators[0]["url"] == "https://siat.stat.uz/data/500/" and r.indicators[0]["unit"] == "so‘m"
    frame = load_frame(ds)
    assert list(frame.columns) == ["Yil", "ish_haqi", "yaim"]
    assert frame.loc[frame["Yil"] == 2025, ["ish_haqi", "yaim"]].values.tolist() == [[5179326.0, 2126818.6]]
    prov = ds.provenance
    assert prov["source"] == "siat" and prov["via"] == "siat_api" and prov["license"] == "CC BY 4.0"
    assert prov["publisher"] == "O‘zbekiston Respublikasi Statistika agentligi" and prov["is_sample"] is False
    assert prov["level"] == "republic" and "sources" not in prov
    assert set(column_labels(ds)) == {"ish_haqi", "yaim"}
    assert any("birga mavjud yillar soni atigi 9 ta" in n for n in r.notes)  # wages start in 2017


async def test_mixed_sources_are_joined_and_both_are_attributed(env):
    r = await load(env, "Ish haqi inflyatsiyadan tez o‘sganmi?", terms("inflyatsiya", "ish haqi"))
    assert [i["source"] for i in r.indicators] == ["worldbank", "siat"]
    assert any("ikki manbadan" in n for n in r.notes)
    ds = env.get(r.dataset_id)
    frame = load_frame(ds)
    assert list(frame.columns) == ["Yil", "inflyatsiya", "ish_haqi"]
    # 2011–2025 inflation, wages from 2017: nothing is filled in
    assert list(frame["Yil"]) == list(range(2011, 2026)) and frame["ish_haqi"].isna().sum() == 6
    assert {c["name"]: c["missing"] for c in ds.columns} == {"Yil": 0, "inflyatsiya": 0, "ish_haqi": 6}
    prov = ds.provenance
    assert "World Bank" in prov["publisher"] and "Statistika agentligi" in prov["publisher"]
    assert set(prov["sources"]) == {"siat", "worldbank"} and prov["is_sample"] is False
    assert prov["sources"]["worldbank"]["indicators"]["FP.CPI.TOTL.ZG"]
    assert sum("Manba:" in line for line in ds.report) == 2
    assert set(column_labels(ds)) == {"inflyatsiya", "ish_haqi"}


async def test_other_indicator_is_found_in_the_siat_catalogue(env):
    r = await load(env, "Andijonda qurilish hajmi", terms("qurilish ishlari hajmi"))
    assert [(i["source"], i["id"]) for i in r.indicators] == [("siat", "2402")]
    assert list(load_frame(env.get(r.dataset_id)).columns) == ["Yil", "qurilish_ishlari_hajmi"]
    assert any("respublika" in n for n in r.notes)  # a region was asked, national data was loaded


async def test_indicator_without_a_national_series_is_not_used(env):
    name = "Iqtisodiy faoliyat turlari bo‘yicha o‘rtacha oylik nominal hisoblangan ish haqi"
    with pytest.raises(AutoDataError) as e:
        await load(env, name, terms(name))
    assert e.value.code == "no_match" and "SIAT 464" in e.value.detail


async def test_no_match_names_the_closest_and_loads_nothing(env):
    with pytest.raises(AutoDataError) as e:
        await load(env, "Paxta eksporti va YaIM", terms("paxta eksporti", "YaIM"))
    assert (e.value.code, e.value.status) == ("no_match", 404)
    assert "paxta eksporti" in e.value.detail and "Yaqin nomlar:" in e.value.detail
    assert env.datasets() == 0 and not any("sdmx_data" in u for u in env.urls)


async def test_country_without_the_indicator(env):
    with pytest.raises(AutoDataError) as e:
        await load(env, "Qozog‘istonda ish haqi", terms("ish haqi", country="KAZ"))
    assert e.value.code == "no_match" and "faqat O‘zbekiston" in e.value.detail
    with pytest.raises(AutoDataError) as e:
        await load(env, "Qozog‘istonda qurilish", terms("qurilish ishlari", country="KAZ"))
    assert e.value.code == "no_match" and env.urls == []


async def test_source_down_is_unavailable_then_stale_copy_is_used(env):
    env.down = {"api.worldbank.org", "data360api.worldbank.org"}
    with pytest.raises(AutoDataError) as e:
        await load(env, "inflyatsiya", terms("inflyatsiya"))
    assert (e.value.code, e.value.status) == ("unavailable", 502) and "World Bank" in e.value.detail

    env.down = set()
    first = await load(env, "inflyatsiya", terms("inflyatsiya"))
    env.session.execute(text("UPDATE connector_cache SET expires_at = now() - interval '1 hour'"))
    env.session.commit()
    env.down = {"api.worldbank.org", "data360api.worldbank.org"}
    stale = await load(env, "inflyatsiya", terms("inflyatsiya"))
    assert any(n.startswith("Diqqat:") for n in stale.notes)
    assert stale.dataset_id == first.dataset_id  # the same values: not duplicated


async def test_other_official_source_is_used_when_the_preferred_one_is_down(env):
    env.down = {"api.worldbank.org", "data360api.worldbank.org"}
    r = await load(env, "YaIM", terms("YaIM"))
    assert r.indicators[0]["source"] == "siat"
    assert any(n.startswith("Boshqa rasmiy manbadan olindi. Sababi: World Bank") for n in r.notes)


async def test_siat_catalogue_down_is_unavailable(env):
    env.down = {"api.siat.stat.uz"}
    with pytest.raises(AutoDataError) as e:
        await load(env, "qurilish", terms("qurilish ishlari hajmi"))
    assert e.value.code == "unavailable" and "SIAT" in e.value.detail


async def test_sensitive_question_calls_nothing(env):
    local = FakeProvider("ollama", "local")
    with pytest.raises(AutoDataError) as e:
        await load(env, "inflyatsiya", terms("inflyatsiya"), rt=runtime(local), sensitive=True)
    assert e.value.code == "unavailable" and "yuborilmadi" in e.value.detail
    assert env.urls == [] and local.calls == []


async def test_llm_failures(env):
    with pytest.raises(AutoDataError) as e:
        await load(env, "inflyatsiya")
    assert e.value.code == "no_provider"
    with pytest.raises(AutoDataError) as e:
        await load(env, "inflyatsiya", rt=runtime(FakeProvider("ollama", "local", text="Bilmayman")))
    assert e.value.code == "bad_plan"
    assert env.urls == []


async def test_local_only_never_asks_a_cloud_model(env):
    cloud = FakeProvider("anthropic", "cloud", text=json.dumps(terms("inflyatsiya")))
    with pytest.raises(AutoDataError) as e:
        await load(env, "inflyatsiya", rt=runtime(cloud), local_only=True)
    assert e.value.code == "no_provider" and cloud.calls == []
    assert (await load(env, "inflyatsiya", rt=runtime(cloud))).indicators


async def test_invalid_terms_from_the_caller_fall_back_to_the_model(env):
    local = FakeProvider("ollama", "local", text=json.dumps(terms("inflyatsiya")))
    r = await load(env, "inflyatsiya", {"indicators": []}, rt=runtime(local))
    assert len(local.calls) == 1 and r.indicators[0]["id"] == "FP.CPI.TOTL.ZG"


async def test_years_invented_by_the_model_are_ignored(env):
    r = await load(env, "Inflyatsiya qanday?", terms("inflyatsiya", year_from=2019, year_to=2021))
    assert r.title.endswith("2011–2025)")  # the series itself starts in 2011


# Replies of the real local model (gemma4:e4b, 2026-12-27) that left out or reworded an indicator.
async def test_indicator_left_out_by_the_model_is_added_from_the_question(env):
    reply = """{"indicators": [{"name": "Investitsiya", "synonyms_en": ["Investment"]}], "country": "UZB"}"""
    r = await load(env, "Investitsiya YaIMga qanday ta’sir qiladi?", json.loads(reply))
    assert [i["id"] for i in r.indicators] == ["NE.GDI.FTOT.CD", "NY.GDP.MKTP.CD"]
    assert "Savolda tilga olingani uchun qo‘shildi: «Yalpi ichki mahsulot (YaIM)»." in r.notes


async def test_growth_of_wages_uses_the_level_and_says_so(env):
    reply = """{"indicators": [{"name": "O'rtacha ish haqi o'sishi", "synonyms_en": ["Average wage growth"]},
      {"name": "Inflatsiya", "synonyms_en": ["Inflation rate"]}],
      "country": "UZB", "year_from": null, "year_to": null}"""
    r = await load(env, "O‘rtacha ish haqi inflyatsiyadan tezroq o‘sganmi?", json.loads(reply))
    assert [i["id"] for i in r.indicators] == ["500", "FP.CPI.TOTL.ZG"]
    assert any("tayyor o‘sish ko‘rsatkichi yo‘q" in n for n in r.notes)


async def test_one_ratio_for_two_named_indicators_is_split(env):
    """Reply of the real local model to this question (2026-12-27): one ratio instead of two indicators."""
    ratio = terms("investitsiyaning YaIMdagi ulushi")
    r = await load(env, "O‘zbekistonda investitsiya YaIMga qanday ta’sir qiladi?", ratio)
    assert [i["id"] for i in r.indicators] == ["NE.GDI.FTOT.CD", "NY.GDP.MKTP.CD"]
    assert any("alohida olindi" in n for n in r.notes)


async def test_government_debt_comes_from_the_imf_without_its_projections(env):
    r = await load(env, "Davlat qarzi YaIMga nisbatan necha foiz?", terms("davlat qarzi YaIMga nisbati"))
    ds = env.get(r.dataset_id)
    assert [(i["source"], i["id"]) for i in r.indicators] == [("imf", "GGXWDG_NGDP")] and ds.source == "imf"
    frame = load_frame(ds)
    assert list(frame.columns) == ["Yil", "davlat_qarzi"] and frame["Yil"].max() <= 2025
    assert ds.provenance["include_projections"] is False and "imf.org" in ds.provenance["url"]
    assert column_labels(ds)["davlat_qarzi"].endswith("YaIMga nisbatan foiz")


async def test_debt_and_growth_are_one_source_debt_and_gdp_level_two(env):
    r = await load(env, "Davlat qarzi iqtisodiy o‘sishga ta’siri", terms("davlat qarzi", "iqtisodiy o‘sish"))
    assert {i["source"] for i in r.indicators} == {"imf"} and r.notes == []
    r = await load(env, "Davlat qarzi va investitsiya", terms("davlat qarzi", "investitsiya"))
    ds = env.get(r.dataset_id)
    assert [i["source"] for i in r.indicators] == ["imf", "worldbank"] and set(ds.provenance["sources"]) == {
        "imf",
        "worldbank",
    }
    assert "World Bank" in ds.provenance["publisher"] and "Monetary Fund" in ds.provenance["publisher"]
    assert any("World Bank va XVF" in n for n in r.notes)
    with pytest.raises(AutoDataError, match="SIAT ko‘rsatkichi bilan") as e:
        await load(env, "Davlat qarzi va ish haqi", terms("davlat qarzi", "ish haqi"))
    assert "««" not in e.value.detail


async def test_two_countries_are_put_side_by_side(env):
    """Real model, 2026-12-28: only Kazakhstan was loaded when both were asked for."""
    q = "Davlat qarzini solishtir: Qozog‘iston va O‘zbekiston"
    r = await load(env, q, terms("davlat qarzi", country="KAZ"))
    ds = env.get(r.dataset_id)
    frame = load_frame(ds)
    assert list(frame.columns) == ["Yil", "davlat_qarzi_kaz", "davlat_qarzi_uzb"]
    alone = load_frame(env.get((await load(env, "davlat qarzi", terms("davlat qarzi"))).dataset_id))
    both = frame.dropna().merge(alone, on="Yil")
    assert len(both) > 10 and (both["davlat_qarzi_uzb"] == both["davlat_qarzi"]).all()
    assert (both["davlat_qarzi_kaz"] != both["davlat_qarzi"]).any()
    assert "Qozog‘iston, O‘zbekiston" in r.title and any(n.startswith("Solishtirildi") for n in r.notes)
    assert "Qozog‘iston" in column_labels(ds)["davlat_qarzi_kaz"]
    # no common source for wages of two countries: said, not replaced
    with pytest.raises(AutoDataError):
        await load(env, "Ish haqini Qozog‘iston bilan solishtir", terms("ish haqi"))
