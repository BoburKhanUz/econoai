"""Source selection and official figures of deep research (ADR-040). Works and figures here are invented."""

import asyncio
import json
from datetime import UTC, datetime

import pytest

from app.connectors.types import Provenance, Work
from app.datasources.siat import IndicatorData, Row
from app.research.deep import evidence as ev
from app.research.deep import prompts as P
from app.research.deep.graph import DeepResearchError, Deps, Limits, parse_plan, run_deep_research
from tests.fakes import FakeProvider
from tests.unit.test_deep_research_graph import Script, runtime

AT = datetime(2026, 12, 30, tzinfo=UTC)
NAMES = ["elektron biznes", "e-commerce", "e-business"]
QUESTION = "Hududlarda elektron biznesni rivojlantirish (Andijon viloyati misolida)"


def work(title: str, abstract: str = "An invented abstract.", **kw) -> Work:
    return Work(
        source_id=title,
        title=title,
        abstract=abstract,
        year=2025,
        provenance=Provenance(source="openalex", retrieved_at=AT),
        **kw,
    )


@pytest.mark.parametrize(
    ("title", "abstract", "expected"),
    [
        ("Trends of e-commerce in Uzbekistan", "", True),
        ("Electronic business models", "", True),
        ("Электрон бизнес моделлари", "", True),
        ("Digital divide", "Online shops: electronic commerce grew.", True),
        ("Ecotourism as a factor of regional development", "Tourism in Uzbekistan.", False),
        ("Physical development of pupils", "Pupils of Andijan.", False),
        ("Small business in regions", "Business environment and electronics.", False),
    ],
)
def test_only_works_on_the_subject_fit(title, abstract, expected):
    assert ev.fits(work(title, abstract), NAMES) is expected


def test_the_words_of_a_name_stand_together():
    far = "digital tools for schools. " + "x " * 60 + "economic growth of farms"
    assert not ev.mentions(far, ["digital economy"])
    assert ev.mentions("the digital economy grows", ["digital economy"])
    assert ev.mentions("raqamli iqtisodiyotning o'sishi", ["raqamli iqtisodiyot"])


def test_subject_names_lose_words_about_the_measure():
    assert ev.subject_names(["elektron biznesni rivojlantirish", "e-commerce promotion", "E-commerce"]) == [
        "elektron biznesni",
        "e-commerce",
    ]
    assert ev.subject_names(["regional development"]) == ["regional"]
    assert ev.subject_names(["development"]) == ["development"]  # nothing else is left


def test_a_misnamed_subject_is_corrected():
    english, wrong = ev.known_subject("Pul o'tkazmalari", ["cash transfers", "social assistance"])
    assert english == ["remittances", "migrant remittances"]
    assert (
        ev.with_subject("cash transfer poverty reduction", english, wrong) == "remittances poverty reduction"
    )
    assert ev.known_subject("inson kapitali", ["human capital"]) == (["human capital"], None)


def test_the_subject_is_part_of_every_search():
    assert ev.with_subject("regional factors Uzbekistan", ["e-commerce"]) == (
        "e-commerce regional factors Uzbekistan"
    )
    assert ev.with_subject("electronic commerce barriers", ["e-commerce"]) == "electronic commerce barriers"
    andijan = ev.regions_in(QUESTION)
    assert ev.core_queries(["e-commerce", "e-business"], andijan, True) == [
        "e-commerce Andijan",
        "e-commerce Uzbekistan",
        "e-business Uzbekistan",
    ]
    assert ev.core_queries(["inflation"], [], False) == ["inflation"]


@pytest.mark.parametrize(
    ("text", "codes"),
    [
        ("Andijon viloyati misolida", ["1703"]),
        ("АНДИЖОН ВИЛОЯТИДА", ["1703"]),
        ("the case of the Andizhan region", ["1703"]),
        ("Farg‘ona vodiysida", ["1703", "1714", "1730"]),
        ("Ferghana Valley", ["1703", "1714", "1730"]),
        ("Farg'ona viloyatida", ["1730"]),
        ("Toshkent viloyatida", ["1727"]),
        ("Toshkent shahrida", ["1726"]),
        ("Tashkent city", ["1726"]),
        ("Surkhandarya and Kashkadarya", ["1710", "1722"]),
        ("Qoraqalpog‘iston Respublikasida", ["1735"]),
        ("Alisher Navoiy ijodi", []),
        ("Navoiy viloyatida sanoat", ["1712"]),
        ("O‘zbekistonda inflyatsiya", []),
    ],
)
def test_regions_are_found_in_any_spelling(text, codes):
    assert [r.code for r in ev.regions_in(text)] == codes


def test_the_place_comes_first_and_experience_elsewhere_keeps_a_place():
    here = [work(f"E-commerce in Uzbekistan {i}") for i in range(6)]
    andijan = work("E-commerce barriers", "Survey of firms in Andijan region of Uzbekistan.")
    abroad = work("E-commerce policy in Malaysia")
    chosen = ev.choose(
        [abroad, *here, andijan],
        names=NAMES,
        search_text="e-commerce barriers",
        regions=ev.regions_in(QUESTION),
        national=True,
        used=lambda w: 0,
        limit=5,
    )
    assert chosen[0] is andijan and abroad in chosen and len(chosen) == 5
    assert ev.place_label(andijan, ev.regions_in(QUESTION)) == "Andijon viloyati"
    assert ev.place_label(here[0], ev.regions_in(QUESTION)) == "O‘zbekiston"
    assert ev.place_label(abroad, ev.regions_in(QUESTION)) is None
    other = work("Elektron tijorat salohiyati", "Qashqadaryo viloyati misolida.")  # the country is not named
    assert ev.place_label(other, ev.regions_in(QUESTION)) == "O‘zbekiston, Qashqadaryo viloyati"


def test_works_already_used_give_way():
    a, b = work("E-commerce one"), work("E-commerce two")
    kw = dict(names=NAMES, search_text="e-commerce", regions=[], national=False, limit=1)
    assert ev.choose([a, b], used=lambda w: 0, **kw) == [a]
    assert ev.choose([a, b], used=lambda w: int(w is a), **kw) == [b]


# --- official figures


def indicator(i: int, name: str, unit: str, values: dict[str, dict[str, float]]) -> IndicatorData:
    rows = [Row(c, c, y, v) for y, per in values.items() for c, v in per.items()]
    return IndicatorData(
        id=i,
        frequency="A",
        territorial=True,
        rows=rows,
        meta={"name": name, "unit": unit},
        request_url="",
        retrieved_at=AT,
        skipped_columns=[],
        other_periods=0,
        district_rows=0,
        non_numeric=[],
    )


def test_rank_for_a_rate_and_share_for_a_volume():
    andijan = ev.regions_in(QUESTION)
    years = {
        "2020": {"1700": 20.0, "1703": 10.0},
        "2025": {"1700": 40.0, "1703": 30.0, "1706": 50.0, "1708": 20.0},
        "2026": {"1700": 41.0},  # not published for the region yet
    }
    rate = ev.figure_row(indicator(1, "Ulanganlar ulushi (yillik)", "foizda", years), andijan)
    assert (rate["name"], rate["year"], rate["of"]) == ("Ulanganlar ulushi", "2025", 3)
    assert rate["regions"] == [
        {"region": "Andijon viloyati", "value": 30.0, "before": 10.0, "rank": 2, "share": None}
    ]
    volume = ev.figure_row(indicator(2, "Xizmatlar hajmi", "mlrd. so‘m", years), andijan)
    assert volume["regions"][0]["share"] == 75.0 and volume["regions"][0]["rank"] is None
    national = ev.figure_row(indicator(3, "Savdo hajmi", "mlrd. so‘m", {"2025": {"1700": 31551.9}}), andijan)
    assert national["national_only"] and national["regions"][0]["value"] is None

    table = ev.figures_table([rate, volume, national], ["Andijon viloyati"])
    assert table["header"] == ["Ko‘rsatkich", "Yil", "Andijon viloyati", "O‘zbekiston"]
    assert table["rows"][0]["cells"] == [
        "Ulanganlar ulushi, foizda",
        "2025",
        "30 (3 hudud ichida 2-o‘rin); 2020-yilda 10",
        "40; 2020-yilda 20",
    ]
    assert "respublikaning 75 foizi" in table["rows"][1]["cells"][2]
    assert table["rows"][2]["cells"][2:] == ["—", "31\u00a0551,9"]
    notes = ev.figures_notes([rate, volume, national])
    assert "«Savdo hajmi»" in notes[0] and "faqat respublika" in notes[0]


def test_a_unit_already_in_the_name_is_not_repeated():
    andijan = ev.regions_in(QUESTION)
    years = {"2025": {"1700": 40.0, "1703": 30.0}}
    rows = [
        ev.figure_row(
            indicator(1, "Abonentlar, 100 ta aholiga nisbatan", "100 ta aholiga nisbatan", years), andijan
        ),
        ev.figure_row(indicator(2, "Savdo hajmi", "mlrd. so`m", years), andijan),
    ]
    names = [r["cells"][0] for r in ev.figures_table(rows, ["Andijon viloyati"])["rows"]]
    assert names == ["Abonentlar, 100 ta aholiga nisbatan", "Savdo hajmi, mlrd. so‘m"]


def test_the_indicators_follow_the_subject():
    ids = ev.indicators_for(QUESTION, "elektron biznes")
    assert ids[:2] == [2833, 1269] and ids[-1] == 660 and len(ids) == ev.MAX_INDICATORS
    assert ev.indicators_for("Raqamli muhitda turizm", "turizm")[0] == 1223
    assert ev.indicators_for("Xorazmda madaniyat", "madaniyat") == [660]


def test_a_source_that_does_not_answer_gives_no_table(monkeypatch):
    async def down(client, i, deadline):
        raise ev.DatasetError(503, "SIAT javob bermadi")

    monkeypatch.setattr(ev.siat_service, "fetch_indicator", down)
    assert asyncio.run(ev.regional_figures(QUESTION, "elektron biznes", ev.regions_in(QUESTION))) is None


# --- the graph

PLAN = {
    "subject": "Elektron biznes",
    "subject_en": ["e-business"],
    "sub_questions": [
        {"question": "Qanday to‘siqlar bor?", "search_text": "regional development factors Uzbekistan"},
        {"question": "Qanday choralar samara beradi?", "search_text": ["e-business policy", "support"]},
    ],
}


def run(results: list[Work], core: list[Work], figures=None, plan=PLAN):
    calls: list[tuple] = []

    async def search(text):
        calls.append(("search", text))
        return results

    async def core_search(text, terms_uz):
        calls.append(("core", text, terms_uz))
        return core

    script = Script(
        plans=[json.dumps(plan)],
        section=lambda nums, sub: f"Manbada shunday deyilgan [{nums[0]}].",
        synthesis=lambda kind: "Manbada shunday deyilgan [1].",
    )
    llm = FakeProvider("ollama", "local", respond=script)
    deps = Deps(runtime=runtime(llm), search=search, core=core_search, figures=figures, limits=Limits())
    return asyncio.run(run_deep_research(QUESTION, deps)), calls, llm


def test_works_beside_the_subject_never_reach_the_report():
    tourism = work("Ecotourism as a factor of regional development in Uzbekistan")
    pupils = work("Physical development of pupils", "Pupils of Andijan.")
    good = work("Development of e-commerce in Uzbekistan")
    result, calls, llm = run([tourism, pupils, good], [work("Elektron biznes va tijorat")])
    titles = [s["work"]["title"] for s in result["sources"]]
    assert sorted(titles) == ["Development of e-commerce in Uzbekistan", "Elektron biznes va tijorat"]
    first = result["searches"][0]
    assert first["search_text"] == "e-commerce regional development factors Uzbekistan"
    assert (first["found"], first["relevant"]) == (3, 1)
    assert ("core", "e-commerce Andijan", ["Elektron biznes"]) in calls
    assert ("search", "e-business policy") in calls  # a list of queries: the first one
    # the reader and the writer are told what the evidence is about
    assert "Andijon viloyati bo‘yicha alohida ilmiy manba topilmadi" in result["warnings"][0]
    section = next(c for c in llm.calls if c[0].content == P.SECTION_SYSTEM)[1].content
    assert "Hudud: O‘zbekiston" in section and f"Hudud: {P.OTHER_PLACE}" in section


def test_nothing_on_the_subject_is_an_error_not_a_filled_report():
    with pytest.raises(DeepResearchError) as e:
        run([work("Ecotourism in Uzbekistan")], [])
    assert e.value.code == "no_sources" and "mos" in e.value.message


def test_figures_are_part_of_the_result_but_not_of_the_prompts():
    async def figures(question, subject, regions):
        assert subject == "Elektron biznes" and [r.code for r in regions] == ["1703"]
        return {"regions": ["Andijon viloyati"], "table": {"header": [], "rows": []}, "marker": "78,9"}

    source = work("E-commerce of firms", "Firms of Andijan sell online: e-commerce.")
    result, _, llm = run([source], [], figures)
    assert result["statistics"]["marker"] == "78,9"
    assert result["warnings"] == ["Andijon viloyati haqida faqat 1 ta ilmiy manba topildi: [1]."]
    assert not any("78,9" in m.content for call in llm.calls for m in call)


def test_a_plan_without_a_subject_still_works_and_says_so():
    result, calls, _ = run([work("Anything")], [], plan={"sub_questions": PLAN["sub_questions"]})
    assert P.NOT_FILTERED in result["warnings"] and not any(c[0] == "core" for c in calls)


def test_a_misshapen_subject_does_not_break_the_plan():
    raw = json.dumps({**PLAN, "subject": None, "subject_en": "e-business"})
    plan = parse_plan(raw, Limits())
    assert plan.subject == "" and plan.subject_en == ["e-business"] and len(plan.sub_questions) == 2
