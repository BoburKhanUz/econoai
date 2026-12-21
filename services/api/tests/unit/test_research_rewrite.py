"""One automatic rewrite of a failing AI text (N-3). Fake providers only (rule 6); the check itself is the
unchanged literature-review check, so a rewrite can only win by passing the same criterion."""

import asyncio

from app.llm.types import Message
from app.references.review import check_review
from app.research import recommendations, topics
from app.research.rewrite import Checked, problem_count, problems, strip_preamble, write_checked
from tests.fakes import FakeProvider
from tests.unit.test_research_llm_errors import collect, runtime

GOOD = "Pul taklifi o‘sishi inflyatsiyaga uzoq muddatda ta’sir qiladi va bu ishlarda tasdiqlangan [1]."
ROADMAP = (
    "Ushbu tahlil sohadagi dolzarb muammolar, ularning sabablari va istiqbolli tadqiqot mavzularini "
    "batafsil ko‘rib chiqadi hamda keyingi ishlar uchun yo‘nalishlarni belgilaydi."
)
BAD = f"{ROADMAP}\n\n{GOOD}"
REWRITE_MARK = "Dastur tekshiruvi"


def check(text: str) -> dict:
    return check_review(text, 1, [])


def scripted(first: str, second: str, **kw) -> FakeProvider:
    """First call returns the draft, the rewrite request (it carries the problems) returns `second`."""
    return FakeProvider(
        "ollama",
        "local",
        respond=lambda messages: second if REWRITE_MARK in messages[-1].content else first,
        **kw,
    )


def run(provider, n_sources: int = 1, result_marker: bool = False) -> tuple[list[dict], Checked]:
    out = Checked()
    gen = write_checked(
        runtime(provider),
        [Message("system", "s"), Message("user", "u")],
        check,
        out,
        n_sources=n_sources,
        result_marker=result_marker,
        sensitive=False,
        what="Mavzular",
    )
    return asyncio.run(collect(gen)), out


def test_the_roadmap_sentence_is_still_flagged_by_the_unchanged_check():
    c = check(BAD)
    assert c["ok"] is False and c["paragraphs_without_citation"] == [ROADMAP[:80] + "…"]


def test_a_passing_draft_is_not_rewritten():
    llm = scripted(GOOD, "unused")
    events, out = run(llm)
    assert [e["event"] for e in events if e["event"] != "start"] == ["delta"] * len(GOOD)
    assert len(llm.calls) == 1
    assert out.ok and out.text == GOOD and out.check["ok"] is True
    assert out.done_fields() == {
        "text": GOOD,
        "check": out.check,
        "first_check": None,
        "rewrites": 0,
        "rewrite_kept": None,
        "rewrite_error": None,
    }


def test_a_failing_draft_is_rewritten_once_with_the_concrete_problems():
    llm = scripted(BAD, GOOD)
    events, out = run(llm)
    kinds = [e["event"] for e in events]
    rewrite_at = kinds.index("rewrite")
    assert "".join(e["text"] for e in events[:rewrite_at] if e["event"] == "delta") == BAD
    assert "".join(e["text"] for e in events[rewrite_at:] if e["event"] == "delta") == GOOD
    assert events[rewrite_at]["problems"] == problems(check(BAD), 1)
    assert len(llm.calls) == 2  # exactly one rewrite request
    second = llm.calls[1]
    assert second[:2] == llm.calls[0] and second[2] == Message("assistant", BAD)
    assert ROADMAP[:80] in second[3].content and "Faqat yangi matnni qaytaring" in second[3].content
    assert out.text == GOOD and out.check["ok"] is True
    assert out.first_check["ok"] is False and out.rewrites == 1 and out.rewrite_kept is True


def test_a_rewrite_that_still_fails_is_shown_as_failing():
    still_bad = f"{ROADMAP} Qo‘shimcha gap.\n\n{GOOD}"
    events, out = run(scripted(BAD, still_bad))
    assert out.rewrites == 1 and out.rewrite_kept is True  # not worse: kept, but the check still fails
    assert out.text == still_bad and out.check["ok"] is False


def test_a_worse_rewrite_is_dropped_and_the_draft_stays():
    worse = f"{ROADMAP}\n\n{ROADMAP} Yana.\n\nRaqam 777 ham bor."
    events, out = run(scripted(BAD, worse))
    assert problem_count(check(worse)) > problem_count(check(BAD))
    assert out.rewrite_kept is False and out.text == BAD and out.check == check(BAD)
    assert out.first_check == check(BAD)


def test_a_failed_rewrite_request_keeps_the_draft_without_an_error_event():
    class BreaksOnRewrite(FakeProvider):
        async def stream_chat(self, messages, params):
            if REWRITE_MARK in messages[-1].content:
                self.fail_after = 5
            async for chunk in super().stream_chat(messages, params):
                yield chunk

    events, out = run(BreaksOnRewrite("ollama", "local", text=BAD))
    assert "error" not in [e["event"] for e in events]
    assert out.ok and out.text == BAD and out.check["ok"] is False
    assert out.rewrite_kept is False and "uzilib qoldi" in out.rewrite_error


def test_a_failed_draft_is_reported_and_not_rewritten():
    llm = FakeProvider("ollama", "local", text=BAD, fail_after=3)
    events, out = run(llm)
    assert events[-1]["event"] == "error" and events[-1]["code"] == "stream_interrupted"
    assert not out.ok and len(llm.calls) == 1


def test_problems_name_the_evidence_kind_and_the_allowed_numbers():
    c = {
        "no_citations": True,
        "invalid_markers": ["[9]"],
        "paragraphs_without_citation": ["Xatboshi…"],
        "numbers": {"unverified": ["777"]},
    }
    topic = problems(c, 3)
    assert topic[0] == "Matnda birorta ham manbaga ishora yo‘q."
    assert "Faqat shu raqamlardan foydalaning: 1, 2, 3." in topic[1]
    assert "manba raqamini qo‘shing" in topic[2] and "777" in topic[3]
    rec = problems(c, 0, result_marker=True)
    assert "[R]" in rec[0] and "Manbalar berilmagan" in rec[1]
    assert "[R] — hisob natijasi" in rec[2] and "hisob natijasida ham, manbalarda ham" in rec[3]


def test_prompts_carry_the_structure_sentence_example():
    for system in (topics.SYSTEM, recommendations.SYSTEM):
        assert "tuzilishni tavsiflovchi gap" in system and "Noto‘g‘ri" in system


def test_the_preamble_seen_on_the_real_model_is_dropped_from_the_rewrite():
    seen = "Mana, barcha qoidalarga rioya qilingan qayta yozilgan matn:"
    body = "**Dolzarb Muammolar**\n\nMatn [1]."
    assert strip_preamble(f"{seen}\n\n{body}") == body
    assert strip_preamble(f"**{seen}**\nMatn [1].") == "Matn [1]."
    # an ordinary first line, a heading or a long sentence ending in a colon stays
    for text in (
        "Dolzarb muammolar quyidagilar:\n- birinchi [1]",
        "## 1. Mavzu\nMatn [1].",
        "Qayta yozilgan " + "uzun " * 40 + "gap:\nMatn [1].",
        seen,
    ):
        assert strip_preamble(text) == text


def test_the_rewrite_preamble_is_not_shown_and_not_checked():
    events, out = run(scripted(BAD, f"Mana, qayta yozilgan matn:\n\n{GOOD}"))
    assert out.text == GOOD and out.check["ok"] is True and out.rewrite_kept is True
