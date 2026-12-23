"""Evidence-based recommendations (B10) on real PostgreSQL with a fake LLM (rule 6)."""

import pytest

from app.research.recommendations import units
from tests.fakes import FakeProvider
from tests.integration.test_analysis_assistant import client, dataset
from tests.integration.test_analysis_assistant import env as env  # noqa: F401  (fixture)
from tests.integration.test_chat import parse_sse
from tests.integration.test_library_review import WORKS

pytestmark = pytest.mark.integration


def ols_run(c, ds) -> dict:
    r = c.post("/api/analysis/runs", json={"dataset_id": ds, "tool": "ols", "params": {"y": "y", "x": ["x"]}})
    assert r.status_code == 201, r.text
    return r.json()


def coef_x(run) -> float:
    table = next(t for t in run["result"]["tables"] if t["name"] == "coefficients")
    return next(row for row in table["rows"] if row[0] == "x")[1]


def save(c) -> list[str]:
    ids = []
    for w in WORKS[:2]:
        r = c.post("/api/library", json={"work": w})
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    return ids


def recommend(c, **body):
    with c.stream("POST", "/api/research/recommendations", json=body) as r:
        r.read()
        if r.status_code != 200:
            return r.status_code, r.json()
        return 200, parse_sse(r.text)


def test_units_split_list_items():
    text = "## Tavsiyalar\n1. Birinchi chora [R].\n2. Ikkinchi chora.\n\nXulosa xatboshi [1]."
    assert units(text) == [
        "## Tavsiyalar",
        "1. Birinchi chora [R].",
        "2. Ikkinchi chora.",
        "Xulosa xatboshi [1].",
    ]


def test_recommendations_cite_result_and_sources_and_are_checked(env):  # noqa: F811
    c0 = client()
    ds = dataset(c0)
    run = ols_run(c0, ds)
    b = round(coef_x(run), 3)
    text = (
        f"## Asosiy xulosa\nx ning koeffitsiyenti {b} va statistik ahamiyatli [R].\n\n"
        "## Tavsiyalar\n"
        "1. x ni oshirishga qaratilgan choralarni kuchaytirish tavsiya etiladi, "
        "chunki bog‘liqlik ijobiy [R].\n"
        "2. Pul o‘tkazmalari 87 ta mamlakatda iste’mol beqarorligini kamaytirgani sababli "
        "ularni rag‘batlantirish [1].\n"
        "\n## Cheklovlar\nRegressiya sababiyatni isbotlamaydi; "
        "natija bitta ma’lumotlar to‘plamiga asoslangan [R]."
    )
    llm = FakeProvider("ollama", "local", text=text)
    c = client(llm)
    ids = save(c)
    status, events = recommend(c, run_id=run["id"], work_ids=ids, question="x ni qanday oshirish mumkin?")
    assert status == 200, events
    kinds = [k for k, _ in events]
    assert kinds[0] == "meta" and kinds[-1] == "done"
    meta = events[0][1]
    assert meta["run"]["tool"] == "ols" and [s["n"] for s in meta["sources"]] == [1, 2]
    prompt = llm.calls[0][1].content
    assert "[R] — hisoblangan natija" in prompt and "[2] Money supply" in prompt
    check = events[-1][1]["check"]
    assert check["ok"] is True, check
    assert check["uses_result"] and check["cited"] == [1] and check["uncited_sources"] == [2]


def test_uncited_recommendation_and_invented_number_fail(env):  # noqa: F811
    c0 = client()
    ds = dataset(c0)
    run = ols_run(c0, ds)
    text = (
        "## Tavsiyalar\n1. Investitsiyalarni 25 foizga oshirish kerak, "
        "bu iqtisodiy o‘sishni tezlashtiradi [R].\n"
        "2. Soliq yukini kamaytirish va kichik biznesni qo‘llab-quvvatlash dasturlarini kengaytirish lozim.\n"
        "3. Manba bo‘yicha xulosa [5]."
    )
    c = client(FakeProvider("ollama", "local", text=text))
    status, events = recommend(c, run_id=run["id"])
    check = events[-1][1]["check"]
    assert check["ok"] is False
    assert check["invalid_markers"] == ["[5]"]
    assert check["paragraphs_without_citation"][0].startswith("2. Soliq yukini")
    assert "25" in check["numbers"]["unverified"]
    assert events[-1][1]["rewrites"] == 1 and events[-1][1]["text"] == text


def test_failing_recommendations_are_rewritten_once_with_r_marker_hints(env):  # noqa: F811
    c0 = client()
    ds = dataset(c0)
    run = ols_run(c0, ds)
    draft = (
        "## Asosiy xulosa\nQuyida hisob natijalari asosida hududlarda investitsiyalar bo‘yicha amaliy "
        "tavsiyalar va ularning cheklovlari batafsil ko‘rib chiqiladi.\n\n"
        "## Tavsiyalar\n1. x ni oshirishga qaratilgan choralarni kuchaytirish tavsiya etiladi [R]."
    )
    fixed = "## Tavsiyalar\n1. x ni oshirishga qaratilgan choralarni kuchaytirish tavsiya etiladi [R]."
    llm = FakeProvider(
        "ollama", "local", respond=lambda m: fixed if "Dastur tekshiruvi" in m[-1].content else draft
    )
    status, events = recommend(client(llm), run_id=run["id"])
    assert status == 200, events
    kinds = [k for k, _ in events]
    assert kinds.count("rewrite") == 1 and kinds[-1] == "done"
    problems = dict(events)["rewrite"]["problems"]
    assert any("[R] — hisob natijasi" in p and "Quyida hisob natijalari" in p for p in problems)
    done = events[-1][1]
    assert done["first_check"]["ok"] is False and done["check"]["ok"] is True
    assert done["text"] == fixed and done["rewrite_kept"] is True and done["run_id"] == run["id"]
    assert len(llm.calls) == 2


def test_confidential_dataset_stays_local(env):  # noqa: F811
    cloud = FakeProvider("anthropic", "cloud", text="javob [R]")
    c = client(cloud)
    ds = dataset(c, confidential=True)
    run = ols_run(c, ds)
    status, events = recommend(c, run_id=run["id"])
    assert status == 200 and events[0][1]["local_only"] is True
    assert events[-1][0] == "error" and "maxfiy" in events[-1][1]["message"]
    assert cloud.calls == []


def test_foreign_run_and_works_are_404(env):  # noqa: F811
    c1 = client()
    run = ols_run(c1, dataset(c1))
    ids = save(c1)
    c2 = client(FakeProvider("ollama", "local"), email="s2@uni.uz")
    assert recommend(c2, run_id=run["id"])[0] == 404
    run2 = ols_run(c2, dataset(c2))
    assert recommend(c2, run_id=run2["id"], work_ids=ids)[0] == 404


def test_recommendation_contradicting_coefficient_significance_is_rewritten(env):  # noqa: F811
    """N-5: a sentence that calls a significant coefficient insignificant fails the check and is sent back."""
    c0 = client()
    ds = dataset(c0)
    run = ols_run(c0, ds)
    coef = next(t for t in run["result"]["tables"] if t["name"] == "coefficients")
    assert next(row for row in coef["rows"] if row[0] == "x")[4] < 0.05
    draft = "## Tavsiyalar\n1. x koeffitsiyenti ahamiyatsiz, x ga e’tibor qaratish shart emas [R]."
    fixed = "## Tavsiyalar\n1. x koeffitsiyenti 5% darajada ahamiyatli, x ni qo‘llab-quvvatlash kerak [R]."
    llm = FakeProvider(
        "ollama", "local", respond=lambda m: fixed if "Dastur tekshiruvi" in m[-1].content else draft
    )
    status, events = recommend(client(llm), run_id=run["id"])
    assert status == 200, events
    problems = dict(events)["rewrite"]["problems"]
    assert any("hisob natijasiga zid" in p and "«x»" in p and "ahamiyatsiz" in p for p in problems)
    done = events[-1][1]
    assert done["first_check"]["claims"]["contradictions"][0]["subject"] == "x"
    assert done["check"]["ok"] is True and done["check"]["claims"]["contradictions"] == []
    assert done["text"] == fixed and done["rewrite_kept"] is True


def test_bare_marker_lines_do_not_count_as_citations(env):  # noqa: F811
    c0 = client()
    ds = dataset(c0)
    run = ols_run(c0, ds)
    text = (
        "## Tavsiyalar\n1. x ni oshirishga qaratilgan choralarni kuchaytirish tavsiya etiladi, "
        "chunki bog‘liqlik ijobiy [R].\n"
        "2. Pul o‘tkazmalari 87 ta mamlakatda iste’mol beqarorligini kamaytirgani sababli "
        "ularni rag‘batlantirish [1].\n\n[1]\n[2]\n[R]"
    )
    c = client(FakeProvider("ollama", "local", text=text))
    ids = save(c)
    status, events = recommend(c, run_id=run["id"], work_ids=ids, question="x ni qanday oshirish mumkin?")
    assert status == 200, events
    check = events[-1][1]["check"]
    assert check["cited"] == [1] and check["uncited_sources"] == [2], check
    assert check["citation_only_lines"] == ["[1]", "[2]", "[R]"]
