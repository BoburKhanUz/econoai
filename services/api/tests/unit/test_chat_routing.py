"""Tool routing in chat: rules, the offered tools, parsing of the model's choice. No model, no database."""

import asyncio
from datetime import UTC, datetime

import pytest

from app.chat.routing import SEARCH_OFF_NOTE, RouteInput, choose, parse_route, route_messages, rule_route
from app.chat.tool_turn import number_works
from app.connectors.service import MergedWork
from app.connectors.types import Provenance, Work
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from tests.fakes import FakeProvider


def inp(question="Savol", **kw):
    return RouteInput(
        question=question, local_only=kw.pop("local_only", False), sensitive=kw.pop("sensitive", False), **kw
    )


def run(r, provider=None):
    providers = {"ollama": provider} if provider else {}
    rt = LLMRuntime(Settings(_env_file=None), providers, ProviderHealthBook(60, 30))
    return asyncio.run(choose(r, rt))


@pytest.mark.parametrize(
    "q",
    [
        "Remittances bo‘yicha 2020 dan keyingi maqolalarni top",
        "Inflyatsiya haqida ilmiy maqola topib ber",
        "Shu mavzuda manbalarni qidirib ber",
        "adabiyotlarni ingliz tilida izlab ber",
        "Менга kerak: tadqiqotlarni top",
    ],
)
def test_clear_search_requests_need_no_model(q):
    r = rule_route(inp(q))
    assert r and (r.tool, r.by) == ("search", "rule")


@pytest.mark.parametrize(
    "q",
    [
        "Kitobda valyuta kursi haqida nima deyilgan?",
        "Hujjatlarimda Hausman testi bormi?",
        "Shu darslikdan misol keltir",
        "Kitobim nima haqida?",
    ],
)
def test_a_question_naming_the_users_book_needs_no_model(q):
    r = rule_route(inp(q, document_titles=["Darslik"]))
    assert r and (r.tool, r.by) == ("documents", "rule")
    assert rule_route(inp(q)) is None or rule_route(inp(q)).tool != "documents"  # nothing to read


@pytest.mark.parametrize("q", ["Ilmiy maqolaning tuzilishi qanday?", "Soliq hujjatlarining turlari qanday?"])
def test_documents_as_a_subject_are_not_the_users_book(q):
    assert rule_route(inp(q, document_titles=["Darslik"])) is None


@pytest.mark.parametrize(
    "q",
    [
        "Maqola tuzilishi qanday bo‘ladi?",
        "Tadqiqot mavzusini qanday toraytiraman?",
        "O‘rtacha qiymatni qanday topaman?",
        "Ilmiy maqolaning kirish qismini yozishga yordam ber",
    ],
)
def test_words_alone_do_not_trigger_the_search_rule(q):
    assert rule_route(inp(q)) is None


def test_attachment_and_user_choice_win():
    assert rule_route(inp("maqola top", attached_documents=True)).by == "attachment"
    r = rule_route(inp("maqola top", forced="chat"))
    assert (r.tool, r.by) == ("chat", "user")


def test_confidential_conversation_never_offers_search():
    r = inp("Inflyatsiya haqida maqola top", local_only=True, document_titles=["Hisobot"])
    assert r.offered() == ["chat", "documents", "data"]
    route = rule_route(r)
    assert route.tool == "chat" and route.note == SEARCH_OFF_NOTE
    assert '"search"' not in route_messages(r)[0].content


@pytest.mark.parametrize(
    "text",
    ["Salom", "salom!", "Салом", "Assalomu alaykum", "Sen kimsan?", "siz kimsiz", "Salom, sen kimsan?"]
    + ["Nima qila olasan?", "Nimalarni qila olasiz?", "Isming nima?", "O‘zingiz haqingizda gapirib bering"],
)
def test_greeting_and_who_are_you_are_answered_by_the_program(text):
    answer = rule_route(inp(text)).answer
    assert "Men EconoAI" in answer and "yordamchisiman." in answer and "yordamchisisiz" not in answer


def test_only_a_greeting_is_greeted_back():
    assert rule_route(inp("Hayrli kun!")).answer.startswith("Assalomu alaykum! Men EconoAI")
    assert rule_route(inp("Sen kimsan?")).answer.startswith("Men EconoAI")


@pytest.mark.parametrize(
    "text",
    ["Salom, inflyatsiya haqida tushuntir", "Tadbirkor kim?", "Bank nima qila oladi?", "?!", "Kim u Keyns?"]
    + ["Salomatlik xarajatlari qanday o‘zgargan?"],
)
def test_a_question_after_a_greeting_goes_on(text):
    route = rule_route(inp(text))
    assert route is None or not route.answer


def test_only_chat_offered_means_no_model_call():
    p = FakeProvider("ollama", "local", text='{"tool": "chat"}')
    assert run(inp("Salom", local_only=True, sensitive=True), p).by == "rule" and p.calls == []


def test_the_model_chooses_and_gives_concepts():
    raw = (
        '```json\n{"tool": "search", "concepts": [{"name": "inflyatsiya", "synonyms_en": ["inflation"]}], '
        '"years_from": 2015}\n```'
    )
    r = run(inp("Bu haqda olimlar nima deydi?"), FakeProvider("ollama", "local", text=raw))
    assert (r.tool, r.by) == ("search", "ai")
    assert r.concepts.concepts[0].synonyms_en == ["inflation"] and r.concepts.years_from == 2015


@pytest.mark.parametrize(
    "raw",
    ["", "chat", '{"tool": "delete_all"}', '{"tool": ["search"]}', "[1]", '{"tool": "documents"}', "{x}"],
)
def test_an_invalid_choice_falls_back_to_chat(raw):
    r = run(inp("Savol?"), FakeProvider("ollama", "local", text=raw))
    assert (r.tool, r.by) == ("chat", "fallback")


def test_search_without_usable_concepts_is_still_a_search():
    assert parse_route('{"tool": "search"}', ["chat", "search"]).concepts is None


def test_no_provider_falls_back_to_chat():
    assert run(inp("Savol?")).by == "fallback"
    assert run(inp("Savol?"), FakeProvider("ollama", "local", fail_with="unreachable")).by == "fallback"


def test_data_terms_are_kept_only_when_usable():
    good = (
        '{"tool": "data", "indicators": [{"name": "eksport", "synonyms_en": ["exports"]}], "country": "UZB"}'
    )
    r = parse_route(good, ["chat", "data"])
    assert r.tool == "data" and r.terms["indicators"][0]["name"] == "eksport"
    bad = parse_route('{"tool": "data", "indicators": []}', ["chat", "data"])
    assert bad.tool == "data" and bad.terms is None


def test_previous_table_is_offered_only_after_an_analysis():
    assert "previous" not in inp().offered()
    r = inp("Endi prognoz qil", previous_dataset="Eksport (O‘zbekiston, 2010–2025)")
    assert "Eksport (O‘zbekiston" in route_messages(r)[0].content
    route = run(r, FakeProvider("ollama", "local", text='{"tool": "previous"}'))
    assert (route.tool, route.by, route.reuse_dataset) == ("data", "ai", True)
    with pytest.raises(ValueError):
        parse_route('{"tool": "previous"}', ["chat", "data"])


@pytest.mark.parametrize(
    ("q", "tool"),
    [
        ("Investitsiya YaIMga qanday ta’sir qiladi?", "data"),
        ("Ishsizlik va iqtisodiy o‘sish o‘rtasida bog‘liqlik bormi?", "data"),
        ("Inflyatsiya va ishsizlik bog‘liqligi nazariyasini tushuntir", "chat"),
        ("Inflyatsiya nimaga ta’sir qiladi?", "chat"),
        ("Inflyatsiya va ishsizlik nima?", "chat"),
        ("Inflyatsiya va ishsizlik bog‘liqligini olimlar qanday baholaydi?", "chat"),
        ("Hujjatda inflyatsiya va ishsizlik bog‘liqligi haqida nima deyilgan?", "chat"),
    ],
)
def test_two_known_indicators_and_a_relation_are_computed_without_asking_the_model(q, tool):
    p = FakeProvider("ollama", "local", text='{"tool": "chat"}')
    r = run(inp(q), p)
    assert r.tool == tool and (r.by == "rule") == (tool == "data") and bool(p.calls) == (tool != "data")
    assert run(inp(q, sensitive=True), p).tool == "chat"  # nothing is sent out for personal data


def test_previous_question_joins_the_search_only_when_the_new_one_points_back():
    from app.chat.tool_turn import concept_question
    from app.llm.types import Message

    history = [Message("user", "YaIMni 3 yilga prognoz qil"), Message("assistant", "…")]
    full = "Investitsiya va iqtisodiy o‘sish bog‘liqligi bo‘yicha ilmiy maqolalarni top"
    assert concept_question(full, history) == full
    for q in ("Shu mavzu bo‘yicha oxirgi yillardagi maqolalarni top", "Ilmiy maqolalar top"):
        assert "3 yilga" in concept_question(q, history) and concept_question(q, []) == q


def test_a_read_work_is_always_among_the_summarized_ones():
    """Real model, 2026-12-27: the only full text belonged to the ninth work, so the answer never saw it."""

    def merged(i: int) -> MergedWork:
        provenance = Provenance(source="openalex", retrieved_at=datetime.now(UTC))
        w = Work(source_id=str(i), title=f"Work {i}", abstract="Growth.", provenance=provenance)
        return MergedWork(work=w, sources=["openalex"])

    works = [merged(i) for i in range(1, 11)]
    order = [w["work"]["source_id"] for w in number_works(works, {"9": {"n": 1}, "2": {"n": 1}})]
    assert order == ["1", "2", "3", "4", "5", "9", "6", "7", "8", "10"]
    assert [w["work"]["source_id"] for w in number_works(works)] == [str(i) for i in range(1, 11)]
    every = {str(i): {"n": 1} for i in range(1, 11)}
    assert len(number_works(works, every)) == 10


# --- after a search (ADR-038) ---------------------------------------------------------------------

LIST = {
    "query": {"search_text": "x", "years_from": None},
    "works": [{"work": {"year": y}} for y in (2026, 2024, 2024, None)],
}


@pytest.mark.parametrize(
    "q",
    [
        "nechinchi yilgachasi chiqyabdi",
        "nechinchi yilgachalarni topyabdi bu",
        "bu maqolalar qaysi yillarda chiqqan?",
    ],
)
def test_the_years_of_the_found_works_are_counted_by_the_program(q):
    r = rule_route(inp(q, previous_search=LIST))
    assert r and (r.tool, r.by) == ("chat", "rule")
    assert "4 ta ish: 2024–2026-yillar" in r.answer and "- 2024-yil: 2 ta" in r.answer
    assert "yili ko‘rsatilmagan: 1 ta" in r.answer and "yil chegarasi yo‘q" in r.answer
    assert rule_route(inp(q)) is None  # without a list before it the question is an ordinary one


def test_an_empty_list_has_no_years():
    r = rule_route(inp("nechinchi yilgachasi chiqyabdi", previous_search={"works": []}))
    assert r.tool == "chat" and "hech qanday ish topilmadi" in r.answer


def test_other_questions_after_a_search_go_to_the_router():
    assert rule_route(inp("JSST qaysi yilda tuzilgan?", previous_search=LIST)) is None
    assert rule_route(inp("Qaysi yilda inflyatsiya eng yuqori bo‘lgan?", previous_search=LIST)) is None
    assert (
        "ro‘yxat haqidagi savolga"
        in route_messages(inp("Birinchisini kim yozgan?", previous_search=LIST))[0].content
    )
    assert rule_route(inp("2020-yildan keyingi maqolalarni top", previous_search=LIST)).tool == "search"


def test_a_name_goes_to_the_author_search():
    r = rule_route(inp("Nazarboyeva dilnoza shuni maoqlalarini top"))
    assert (r.tool, r.by, r.author.full) == ("search", "rule", "Dilnoza Nazarboyeva")
    assert rule_route(inp("Nazarboyeva Dilnoza", forced="search")).author.full == "Dilnoza Nazarboyeva"
    r = rule_route(inp("Nazarboyeva Dilnoza maqolalarini top", local_only=True))
    assert r.tool == "chat" and r.note == SEARCH_OFF_NOTE
