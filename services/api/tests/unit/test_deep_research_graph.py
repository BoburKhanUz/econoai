"""Deep research graph with a fake LLM and a fake search function (no network, no database; rule 6)."""

import asyncio
import json
import re
from datetime import UTC, datetime

import pytest

from app.connectors.types import Author, Provenance, Work
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from app.research.deep import prompts as P
from app.research.deep.checks import check_part
from app.research.deep.graph import (
    DeepResearchError,
    Deps,
    Limits,
    clean_text,
    cut_incomplete,
    drop_uncited,
    parse_plan,
    run_deep_research,
)
from tests.fakes import FakeProvider

QUESTION = "Pul o‘tkazmalari O‘zbekistonda uy xo‘jaliklari iste’moli va kambag‘allikka qanday ta’sir qiladi?"
PLAN = {
    "subject": "pul o‘tkazmalari",
    "subject_en": ["remittances"],
    "sub_questions": [
        {
            "question": "Pul o‘tkazmalari iste’molga qanday ta’sir qiladi?",
            "search_text": "remittances consumption",
        },
        {"question": "Pul o‘tkazmalari kambag‘allikni kamaytiradimi?", "search_text": "remittances poverty"},
        {"question": "Markaziy Osiyoda migratsiya qanday?", "search_text": "migration central asia"},
    ],
}


def work(i: int, *, abstract: str | None = "", doi: str | None = None, title: str | None = None) -> Work:
    return Work(
        source_id=f"W{i}",
        title=title or f"Remittances study number {i}",
        authors=[Author(name=f"Ali Karimov{i}")],
        year=2015 + i,
        venue="Journal of Development Economics",
        doi=doi,
        abstract=(
            f"Remittances raised household consumption by {10 + i}.5 percent in {2015 + i}."
            if abstract == ""
            else abstract
        ),
        provenance=Provenance(source="openalex", retrieved_at=datetime(2026, 12, 1, tzinfo=UTC)),
    )


def default_results() -> dict[str, list[Work]]:
    shared = work(2, doi="10.1/shared")
    return {
        # W1, W2 (shared), W3 has no abstract (skipped), W4..W7: capped at 5 with abstracts
        "remittances consumption": [
            work(1),
            shared,
            work(3, abstract=None),
            work(4),
            work(5),
            work(6),
            work(7),
        ],
        # the shared work again (same DOI, other title) -> keeps number [2]; W8 new
        "remittances poverty": [work(99, doi="10.1/shared", title="Shared copy"), work(8)],
        # nothing with an abstract -> no section, a warning
        "remittances migration central asia": [work(9, abstract=None)],
    }


def allowed_of(messages) -> list[int]:
    m = re.search(r"foydalaning: ([\d, ]+)\)", messages[1].content)
    return [int(x) for x in m.group(1).split(",")] if m else []


def good_section(nums: list[int]) -> str:
    first = nums[0]
    return (
        f"Pul o‘tkazmalari uy xo‘jaliklari iste’molini oshirgani manbalarda qayd etilgan [{first}]. "
        f"Masalan, iste’mol {10 + first}.5 foizga oshgan [{first}].\n\n"
        f"Boshqa tadqiqotlar ham shunga o‘xshash natijani ko‘rsatadi [{', '.join(map(str, nums))}]."
    )


def good_synthesis() -> str:
    return "Ushbu hisobot pul o‘tkazmalarining iste’mol va kambag‘allikka ta’sirini ko‘rib chiqadi [1, 2]."


class Script:
    """Programmable fake LLM: plan replies in order, section/synthesis/revise replies by function."""

    def __init__(self, plans=None, section=None, synthesis=None, revise=None):
        self.plans = list(plans or [json.dumps(PLAN)])
        self.section = section or (lambda nums, sub: good_section(nums))
        self.synthesis = synthesis or (lambda kind: good_synthesis())
        self.revise = revise or (lambda messages: good_section(allowed_of(messages) or [1]))
        self.revise_calls = 0

    def __call__(self, messages) -> str:
        system = messages[0].content
        if system == P.PLAN_SYSTEM:
            return self.plans.pop(0) if len(self.plans) > 1 else self.plans[0]
        if messages[-1].role == "user" and messages[-1].content.startswith("Tekshiruv matnda"):
            self.revise_calls += 1
            return self.revise(messages)
        if system == P.SECTION_SYSTEM:
            sub = re.search(r"Bo‘lim savoli: (.*)", messages[1].content).group(1)
            return self.section(allowed_of(messages), sub)
        if system == P.INTRO_SYSTEM:
            return self.synthesis("intro")
        if system == P.CONCLUSION_SYSTEM:
            return self.synthesis("conclusion")
        raise AssertionError("unexpected prompt")


def runtime(*providers) -> LLMRuntime:
    return LLMRuntime(
        settings=Settings(_env_file=None),
        providers={p.name: p for p in providers},
        book=ProviderHealthBook(60, 30),
    )


def make_search(results: dict[str, list[Work]], calls: list[str] | None = None):
    async def search(text: str) -> list[Work]:
        if calls is not None:
            calls.append(text)
        return results.get(text, [])

    return search


def run(script: Script, results=None, limits: Limits | None = None, progress=None, calls=None):
    llm = FakeProvider("ollama", "local", respond=script)
    deps = Deps(
        runtime=runtime(llm),
        search=make_search(results or default_results(), calls),
        limits=limits or Limits(),
    )
    return asyncio.run(run_deep_research(QUESTION, deps, progress)), llm


# ---------------------------------------------------------------- plan parsing


def test_parse_plan_accepts_fences_dedupes_and_truncates():
    raw = (
        "Mana reja:\n```json\n"
        + json.dumps(
            {
                "sub_questions": [
                    {"question": "Birinchi kichik savol", "search_text": "remittances (consumption)"},
                    {"question": "Takror kichik savol", "search_text": "Remittances consumption"},
                    {"question": "Ikkinchi kichik savol", "search_text": "poverty"},
                    {"question": "Uchinchi kichik savol", "search_text": "migration"},
                    {"question": "To‘rtinchi kichik savol", "search_text": "wages"},
                    {"question": "Beshinchi kichik savol", "search_text": "inflation"},
                ]
            }
        )
        + "\n```"
    )
    subs = parse_plan(raw, Limits()).sub_questions
    assert [s.search_text for s in subs] == ["remittances consumption", "poverty", "migration", "wages"]


@pytest.mark.parametrize(
    "raw",
    [
        "reja yo‘q",
        '{"sub_questions": [}',
        '{"sub_questions": [{"question": "Faqat bitta savol", "search_text": "one"}]}',
        '{"items": []}',
        '{"sub_questions": [{"question": "Birinchi savol", "search_text": "()"}, '
        '{"question": "Ikkinchi savol", "search_text": "x y"}]}',
    ],
)
def test_parse_plan_rejects_bad_output(raw):
    with pytest.raises(ValueError):
        parse_plan(raw, Limits())


# ---------------------------------------------------------------- full graph


def test_happy_path_dedupes_numbers_and_checks():
    progress: list[dict] = []
    calls: list[str] = []
    script = Script()
    result, llm = run(script, progress=progress.append, calls=calls)

    assert calls == ["remittances consumption", "remittances poverty", "remittances migration central asia"]
    assert [s["question"] for s in result["sub_questions"]] == [q["question"] for q in PLAN["sub_questions"]]
    # global numbering, works without abstracts skipped, cap of 5 per sub-question, DOI dedupe
    ids = [(s["n"], s["work"]["source_id"], s["sub_questions"]) for s in result["sources"]]
    assert ids == [
        (1, "W1", [0]),
        (2, "W2", [0, 1]),
        (3, "W4", [0]),
        (4, "W5", [0]),
        (5, "W6", [0]),
        (6, "W8", [1]),
    ]
    assert result["sources"][0]["work"]["provenance"]["source"] == "openalex"
    assert result["searches"][0]["used"] == [1, 2, 3, 4, 5]
    assert result["searches"][1] == {
        **PLAN["sub_questions"][1],
        "found": 2,
        "with_abstract": 2,
        "relevant": 2,
        "new": 1,
        "used": [2, 6],
    }
    assert result["searches"][2]["used"] == []
    assert len(result["warnings"]) == 1 and "Markaziy Osiyoda" in result["warnings"][0]

    kinds = [(p["kind"], p["heading"]) for p in result["parts"]]
    assert kinds == [
        ("intro", "Kirish"),
        ("section", PLAN["sub_questions"][0]["question"]),
        ("section", PLAN["sub_questions"][1]["question"]),
        ("conclusion", "Xulosa"),
    ]
    assert result["parts"][2]["sources"] == [2, 6]
    assert all(p["check"]["ok"] for p in result["parts"]), [p["check"] for p in result["parts"]]
    assert result["check"]["ok"] is True and result["check"]["revision_rounds"] == 0
    assert result["check"]["unverified_numbers"] == [] and result["check"]["uncited_sources"] == []
    assert result["text"].startswith("## Kirish\n\n")
    assert result["llm"] == [{"provider": "ollama", "model": "ollama-model", "locality": "local"}]
    # the section prompt only carries that sub-question's sources
    second = [c for c in llm.calls if c[0].content == P.SECTION_SYSTEM][1][1].content
    assert "[2] Remittances study number 2" in second and "[6] Remittances study number 8" in second
    assert "[1] " not in second
    assert script.revise_calls == 0

    assert [p["node"] for p in progress] == ["plan", "search", "write", "synthesize", "check", "assemble"]
    assert progress[0]["next"] == "search" and progress[0]["sub_questions"][0].startswith("Pul")
    assert progress[1]["sources"] == 6 and progress[4]["next"] == "assemble" and progress[-1]["next"] is None


def test_plan_is_repaired_once():
    script = Script(plans=["Kechirasiz, reja: birinchi, ikkinchi.", json.dumps(PLAN)])
    result, llm = run(script)
    plan_calls = [c for c in llm.calls if c[0].content == P.PLAN_SYSTEM]
    assert len(plan_calls) == 2
    repair = plan_calls[1]
    assert repair[-2].role == "assistant" and "JSON obyekti yo‘q" in repair[-1].content
    assert result["check"]["ok"] is True


def test_plan_failing_twice_stops_with_uzbek_error():
    with pytest.raises(DeepResearchError) as e:
        run(Script(plans=["birinchi xato", '{"sub_questions": []}', json.dumps(PLAN)]))
    assert e.value.code == "plan_failed" and "kichik savollarga" in e.value.message


def test_revise_fixes_a_failing_section():
    first_drafts: list[str] = []

    def section(nums, sub):
        text = f"Manbalarda iste’mol 47.3 foizga oshgani aytilgan [{nums[0]}]. Yana bir da’vo [9]."
        first_drafts.append(text)
        return text

    script = Script(section=section)
    result, llm = run(script)
    sections = [p for p in result["parts"] if p["kind"] == "section"]
    assert script.revise_calls == 2  # both sections failed once and were fixed
    assert all(p["revisions"] == 1 and p["check"]["ok"] for p in sections)
    assert result["check"]["ok"] is True and result["check"]["revision_rounds"] == 1
    # the revise prompt lists the concrete problems found by the checker
    revise_prompt = [c for c in llm.calls if c[-1].content.startswith("Tekshiruv matnda")][0][-1].content
    assert "[9]" in revise_prompt and "47.3" in revise_prompt
    assert all("47.3" not in p["text"] for p in sections)


def test_failing_check_stays_flagged_after_two_revisions():
    progress: list[dict] = []
    bad = (
        "Pul o‘tkazmalari iste’molni 47.3 foizga oshirgan, bu esa manbalarda yozilmagan raqam bo‘lib "
        "tekshiruvdan o‘tmasligi kerak bo‘lgan uzun xatboshi hisoblanadi va manbaga ishora qilmaydi."
    )
    script = Script(section=lambda nums, sub: bad, revise=lambda m: bad)
    result, _ = run(script, progress=progress.append)
    sections = [p for p in result["parts"] if p["kind"] == "section"]
    assert script.revise_calls == 2 * len(sections)  # two rounds, never more
    assert all(p["revisions"] == 2 and not p["check"]["ok"] for p in sections)
    assert sections[0]["check"]["no_citations"] is True
    assert sections[0]["check"]["numbers"]["unverified"] == ["47.3"]
    check = result["check"]
    assert check["ok"] is False and check["revision_rounds"] == 2
    assert check["failed_parts"] == [p["heading"] for p in sections]
    assert check["unverified_numbers"] == ["47.3"]
    assert [p["node"] for p in progress] == [
        "plan",
        "search",
        "write",
        "synthesize",
        "check",
        "revise",
        "check",
        "revise",
        "check",
        "assemble",
    ]


def test_worse_revision_is_dropped():
    def section(nums, sub):
        return f"Iste’mol oshgan [{nums[0]}]. Raqam 47.3 manbada yo‘q [{nums[0]}]."

    worse = "Hech qanday manbasiz va 11.1, 22.2, 33.3 kabi o‘ylab topilgan raqamlar bilan yozilgan matn."
    result, _ = run(Script(section=section, revise=lambda m: worse))
    for p in (p for p in result["parts"] if p["kind"] == "section"):
        assert "47.3" in p["text"] and p["revisions"] == 2 and not p["check"]["ok"]


@pytest.mark.parametrize(
    "raw",
    [
        "Kirish\n\nMatn [1].",
        "## Kirish\nMatn [1].",
        "**Kirish**\n\nMatn [1].",
        "Turli Sektorlardagi Investitsiyalarning Ta’siri\n\nMatn [1].",
        "*\nKirish\nMatn [1].\n\n---",
    ],
)
def test_clean_text_drops_repeated_title_and_stray_markers(raw):
    assert clean_text(raw, "Kirish") == "Matn [1]."


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("Matn [1].\n\n\\*1. Izoh [2].", "Matn [1].\n\n1. Izoh [2]."),
        ("Bu *muhim* omil [1].", "Bu muhim omil [1]."),
        ("Bu **muhim** omil [1].", "Bu **muhim** omil [1]."),
        ("Ro‘yxat [1]:\n* birinchi\n* ikkinchi", "Ro‘yxat [1]:\n- birinchi\n- ikkinchi"),
        ("Narx 2*3 va 4 * 5 [1].", "Narx 2*3 va 4 * 5 [1]."),
        ("Belgi \\_x\\_ va \\# [1].", "Belgi _x_ va # [1]."),
    ],
)
def test_clean_text_removes_markdown_residue(raw, want):
    assert clean_text(raw, "Kirish") == want


def test_clean_text_matches_heading_across_apostrophe_variants():
    heading = "Investitsiyalarning umumiy taʼsiri qanday baholanadi?"
    raw = "Investitsiyalarning umumiy ta’siri qanday baholanadi?\nMatn [1]."
    assert clean_text(raw, heading) == "Matn [1]."


def test_clean_text_keeps_real_first_paragraphs():
    for raw in (
        "Iste’mol oshgan [1].\nIkkinchi gap [2].",
        "Quyidagi omillar muhim:\n- investitsiya [1]",
        "Bitta qatorli matn",
    ):
        assert clean_text(raw, "Kirish") == raw


def test_cut_incomplete_drops_an_unfinished_last_sentence():
    assert (
        cut_incomplete("Birinchi gap [1]. Ikkinchi gap tugadi [2].")
        == "Birinchi gap [1]. Ikkinchi gap tugadi [2]."
    )
    assert cut_incomplete("Birinchi gap [1]. Ochiq savol sifatida, invest") == "Birinchi gap [1]."
    assert cut_incomplete("Nuqtasiz matn") == "Nuqtasiz matn"


CUT = "Ushbu hisobot pul o‘tkazmalarining ta’sirini ko‘rib chiqadi [1, 2]. Ochiq savol sifatida, invest"


def test_truncated_part_is_revised_with_a_concrete_problem():
    # FakeProvider reports len(text) output tokens, so a reply of >= 60 characters hits the limit
    limits = Limits(synthesis_tokens=len(CUT))
    script = Script(
        synthesis=lambda kind: CUT if kind == "conclusion" else "Qisqa kirish [1].",
        revise=lambda m: "Qisqa xulosa [2].",
    )
    result, llm = run(script, limits=limits)
    conclusion = result["parts"][-1]
    assert conclusion["revisions"] == 1 and conclusion["check"]["ok"] is True
    assert conclusion["text"] == "Qisqa xulosa [2]."
    assert result["check"]["ok"] is True
    assert len(result["warnings"]) == 1 and "Markaziy Osiyoda" in result["warnings"][0]
    revise_prompt = [c for c in llm.calls if c[-1].content.startswith("Tekshiruv matnda")][0][-1].content
    assert "uzilib qoldi" in revise_prompt


def test_part_that_stays_truncated_is_cut_and_flagged():
    limits = Limits(synthesis_tokens=len(CUT))
    script = Script(
        synthesis=lambda kind: CUT if kind == "conclusion" else "Qisqa kirish [1].", revise=lambda m: CUT
    )
    result, _ = run(script, limits=limits)
    conclusion = result["parts"][-1]
    assert conclusion["text"] == "Ushbu hisobot pul o‘tkazmalarining ta’sirini ko‘rib chiqadi [1, 2]."
    assert conclusion["check"]["truncated"] is True and conclusion["check"]["ok"] is False
    assert result["check"]["ok"] is False and result["check"]["failed_parts"] == ["Xulosa"]
    assert any("«Xulosa» qismi" in w and "uzilib qoldi" in w for w in result["warnings"])


def test_marker_to_another_sub_questions_source_is_invalid():
    check = check_part("Iste’mol oshgan [1]. Kambag‘allik kamaygan [6].", [2, 6], 6, ["2017"])
    assert check["invalid_markers"] == ["[1]"] and check["ok"] is False
    assert check["cited"] == [6] and check["uncited_sources"] == [2]


def test_no_sources_at_all_is_an_error():
    with pytest.raises(DeepResearchError) as e:
        run(Script(), results={"remittances consumption": [work(1, abstract=None)]})
    assert e.value.code == "no_sources"


def test_no_provider_is_an_uzbek_error():
    llm = FakeProvider("ollama", "local", fail_with="unavailable")
    deps = Deps(runtime=runtime(llm), search=make_search(default_results()))
    with pytest.raises(DeepResearchError) as e:
        asyncio.run(run_deep_research(QUESTION, deps))
    assert e.value.code == "no_provider" and "Til modeli" in e.value.message


def test_langsmith_tracing_is_forced_off(monkeypatch):
    from langsmith.utils import tracing_is_enabled

    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    seen: list[bool] = []
    search = make_search(default_results())

    async def spying_search(text):
        seen.append(tracing_is_enabled())
        return await search(text)

    llm = FakeProvider("ollama", "local", respond=Script())
    asyncio.run(run_deep_research(QUESTION, Deps(runtime=runtime(llm), search=spying_search)))
    assert seen and not any(seen)


def test_intro_prompt_asks_for_a_short_intro_without_repeating_sections():
    # The real local model wrote an intro as long as a section; keep the limit stated in the prompt.
    assert "150 so‘z" in P.INTRO_SYSTEM and "takrorlamang" in P.INTRO_SYSTEM


def test_intro_prompt_keeps_the_structure_sentence_inside_a_cited_paragraph():
    # Real local model (docs/audit/2026-12-22-deep-intro.md): the intro's only failure was a separate
    # paragraph "Ushbu tadqiqot … ko‘rib chiqadi." without a [n]. The check stays; the prompt places it.
    assert "alohida xatboshi qilmang" in P.INTRO_SYSTEM
    # ...and it is not a claim: with the first rule alone the model cited it in 9 of 11 sentences.
    assert "manba raqami qo‘ymang" in P.INTRO_SYSTEM
    assert "Noto‘g‘ri" in P.INTRO_SYSTEM and "To‘g‘ri" in P.INTRO_SYSTEM
    assert "ikkinchisi —" not in P.INTRO_SYSTEM  # the old prompt asked for that separate paragraph


def test_clean_text_turns_footnote_lines_into_plain_sentences():
    raw = "Matn [1].\n\n¹ Birinchi izoh [4].\n² Ikkinchi izoh [16]."
    assert clean_text(raw, "Xulosa") == "Matn [1].\n\nBirinchi izoh [4].\nIkkinchi izoh [16]."


def test_clean_text_keeps_superscripts_inside_sentences():
    raw = "Maydon 5 km² ga teng, p = 3.5×10⁻²⁴ [1]."
    assert clean_text(raw, "Xulosa") == raw


@pytest.mark.parametrize("label", ["**Xulosa:** ", "**Xulosa**: ", "**XULOSA:**"])
def test_clean_text_drops_inline_label_that_repeats_the_heading(label):
    raw = f"Birinchi xatboshi [1].\n\n{label}Investitsiyalar muhim [2]."
    assert clean_text(raw, "Xulosa") == "Birinchi xatboshi [1].\n\nInvestitsiyalar muhim [2]."


def test_clean_text_keeps_other_inline_labels():
    raw = "Birinchi xatboshi [1].\n\n**Muhim:** Investitsiyalar muhim [2]."
    assert clean_text(raw, "Xulosa") == raw


def test_invented_author_year_citation_fails_the_part_and_is_fed_back_to_revise():
    """A section citing «(Smith, 2014)» — a work that is not among its sources — is not reported as verified;
    the revise prompt names the invented citation and a clean revision replaces the text."""
    seen: list[str] = []

    def section(nums, sub):
        return good_section(nums).replace("qayd etilgan", "qayd etilgan (Smith, 2014)", 1)

    def revise(messages):
        seen.append(messages[-1].content)
        return good_section(allowed_of(messages) or [1])

    result, _ = run(Script(section=section, revise=revise))
    assert seen and all("(Smith, 2014)" in s for s in seen)
    assert result["check"]["ok"] is True
    assert all("Smith" not in p["text"] for p in result["parts"])


def test_author_year_citation_of_a_given_source_is_accepted():
    from app.research.deep.checks import to_sources

    w1 = work(1).model_copy(update={"authors": [Author(name="Ali Karimov")]})
    w2 = work(2).model_copy(
        update={"authors": [Author(name="Bobur Rahimov"), Author(name="Dilnoza Aliyeva")]}
    )
    srcs = to_sources(
        [
            {"n": 1, "work": w1.model_dump(mode="json"), "sub_questions": [0]},
            {"n": 2, "work": w2.model_dump(mode="json"), "sub_questions": [0]},
        ]
    )
    text = "Karimov (2016) iste’mol oshganini ko‘rsatadi [1]. Boshqa ish (Rahimov va Aliyeva, 2017) [2]."
    assert check_part(text, [1, 2], 2, ["2016 2017"], srcs)["invalid_markers"] == []
    wrong = check_part("Iste’mol oshgan (Rahimov, 2017) [1].", [1], 2, ["2017"], srcs)  # 2 not given here
    assert wrong["invalid_markers"] == ["(Rahimov, 2017)"] and wrong["ok"] is False
    year = check_part("Karimov (2011) ko‘rsatadi [1].", [1], 2, ["2011"], srcs)  # right author, other year
    assert year["invalid_markers"] == ["Karimov (2011)"]


def test_citation_only_lines_are_dropped_and_do_not_count():
    # Real-model output (2026-12-22, run f6ee588d): a part ended with a bare "[1]…[5]" list, so source [5],
    # which the prose never used, looked cited.
    raw = "Investitsiya o‘sishni tezlashtiradi [1]. FDI oqib kirgan [4].\n\n[1]\n[2]\n[4]\n[5]"
    check = check_part(raw, [1, 2, 4, 5], 5, [])
    assert check["cited"] == [1, 4] and check["uncited_sources"] == [2, 5]
    assert check["citation_only_lines"] == ["[1]", "[2]", "[4]", "[5]"]
    assert clean_text(raw, "Kirish") == "Investitsiya o‘sishni tezlashtiradi [1]. FDI oqib kirgan [4]."
    mid = "Birinchi xatboshi [1].\n\n[2]\n[3]\n\nIkkinchi xatboshi [2]."
    assert clean_text(mid, "Kirish") == "Birinchi xatboshi [1].\n\nIkkinchi xatboshi [2]."


# ---------------------------------------------------------------- uncited paragraphs after the last revision

UNCITED = (
    "O‘zbekiston hududlarida investitsiyalarni jalb qilishdagi geografik farqlar va ularning o‘sishga "
    "ta’siri haqida bevosita ma’lumot beruvchi manba mavjud emas, shuning uchun umumiy "
    "tendensiyalar ko‘riladi."
)


def test_drop_uncited_removes_only_long_units_without_a_marker():
    text = (
        f"{UNCITED}\n\n"
        "Iste’mol oshgan [1].\n\n"
        "## Qisqa sarlavha\n"
        f"- {UNCITED}\n"
        "- Kambag‘allik kamaygan [2].\n\n"
        "Qisqa gap manbasiz."
    )
    new, removed = drop_uncited(text)
    assert UNCITED not in new
    assert (
        new
        == "Iste’mol oshgan [1].\n\n## Qisqa sarlavha\n- Kambag‘allik kamaygan [2].\n\nQisqa gap manbasiz."
    )
    assert [r.lstrip("- ")[:23] for r in removed] == ["O‘zbekiston hududlarida"] * 2
    # a paragraph wrapped over several lines is one unit, as in `citation_units`
    words = UNCITED.split(" ")
    wrapped = (
        "Iste’mol oshgan [1]\nva bu manbada yozilgan.\n\n" + " ".join(words[:6]) + "\n" + " ".join(words[6:])
    )
    assert drop_uncited(wrapped) == ("Iste’mol oshgan [1]\nva bu manbada yozilgan.", [UNCITED[:80] + "…"])


def test_paragraph_still_uncited_after_revisions_is_removed_and_reported():
    def section(nums, sub):
        return f"{UNCITED}\n\n{good_section(nums)}"

    script = Script(section=section, revise=lambda m: section(allowed_of(m) or [1], ""))
    result, _ = run(script)
    sections = [p for p in result["parts"] if p["kind"] == "section"]
    assert script.revise_calls == 2 * len(sections)  # the model was asked twice to fix it first
    for p in sections:
        assert UNCITED not in p["text"] and p["text"].startswith("Pul o‘tkazmalari")
        assert p["removed_paragraphs"] == [UNCITED[:80] + "…"]
        assert p["check"]["ok"] and p["check"]["paragraphs_without_citation"] == []
    assert result["check"]["ok"] is True and result["check"]["failed_parts"] == []
    assert UNCITED not in result["text"]
    removed_warnings = [w for w in result["warnings"] if "olib tashlandi" in w]
    assert removed_warnings == [
        f"«{p['heading']}» qismidan manbaga bog‘lanmagan 1 ta xatboshi olib tashlandi: "
        "qayta yozishdan keyin ham ularda iqtibos yo‘q edi."
        for p in sections
    ]
    for p in (p for p in result["parts"] if p["kind"] != "section"):
        assert p["removed_paragraphs"] == []


def test_part_failing_for_another_reason_keeps_failing_after_the_removal():
    def section(nums, sub):
        return f"{UNCITED}\n\nIste’mol 47.3 foizga oshgan [{nums[0]}]."

    result, _ = run(Script(section=section, revise=lambda m: section(allowed_of(m) or [1], "")))
    for p in (p for p in result["parts"] if p["kind"] == "section"):
        assert UNCITED not in p["text"] and p["removed_paragraphs"]
        assert not p["check"]["ok"] and p["check"]["numbers"]["unverified"] == ["47.3"]
    assert result["check"]["ok"] is False


def test_part_that_would_lose_every_citation_is_kept_and_flagged():
    result, _ = run(Script(section=lambda nums, sub: UNCITED, revise=lambda m: UNCITED))
    for p in (p for p in result["parts"] if p["kind"] == "section"):
        assert p["text"] == UNCITED and p["removed_paragraphs"] == [] and not p["check"]["ok"]
    assert not any("olib tashlandi" in w for w in result["warnings"])


def test_the_example_of_the_introduction_has_no_topic_to_copy():
    """The real model copied «investitsiyalarning o‘sishga … ta’sirini» into a report on e-commerce."""
    assert "investitsiya" not in P.INTRO_SYSTEM


def test_a_latex_footnote_mark_is_removed_but_a_power_stays():
    assert clean_text("Yondashuv zarur [10]. $^{1}$") == "Yondashuv zarur [10]."
    assert clean_text("Model sifati R$^2$ = 0,95 [1].") == "Model sifati R$^2$ = 0,95 [1]."
    assert clean_text("Model sifati $R^{2}$ = 0,95 [1].") == "Model sifati $R^{2}$ = 0,95 [1]."
