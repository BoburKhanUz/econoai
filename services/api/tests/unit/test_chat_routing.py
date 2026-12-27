"""Tool routing in chat: rules, the offered tools, parsing of the model's choice. No model, no database."""

import asyncio

import pytest

from app.chat.routing import SEARCH_OFF_NOTE, RouteInput, choose, parse_route, route_messages, rule_route
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from tests.fakes import FakeProvider


def inp(question="Savol", **kw):
    return RouteInput(question=question, local_only=kw.pop("local_only", False), sensitive=False, **kw)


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
    assert r.offered() == ["chat", "documents"]
    route = rule_route(r)
    assert route.tool == "chat" and route.note == SEARCH_OFF_NOTE
    assert '"search"' not in route_messages(r)[0].content


def test_only_chat_offered_means_no_model_call():
    p = FakeProvider("ollama", "local", text='{"tool": "chat"}')
    assert run(inp("Salom", local_only=True), p).by == "rule" and p.calls == []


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
