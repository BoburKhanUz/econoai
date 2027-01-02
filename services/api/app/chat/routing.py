"""Which tool answers a chat message (ADR-028).

Order: what the user attached or chose → supply and demand formulas (solved by the program, ADR-035) → a few
unambiguous phrases (rules, no model call; also practice problems for a class, ADR-041) → the model.
The model only names a tool from the offered list and, for a search, the concepts; it never writes a query,
a source or a number. Anything it returns that is not valid falls back to plain chat, so a weak model can make
the answer less helpful but cannot break it.
Tools that send text to outside services (academic search) are not offered in a confidential conversation.
"""

import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.chat import practice
from app.chat.market import MarketTurn, recognise
from app.chat.prompts import ABOUT_ME
from app.connectors.types import AuthorName
from app.connectors.uzbek import to_latin
from app.datasources.auto import TERMS_SCHEMA_PROMPT, parse_terms
from app.datasources.auto_match import concepts_in
from app.llm.complete import complete
from app.llm.router import NoProviderAvailable
from app.llm.runtime import LLMRuntime
from app.llm.types import LLMError, Message
from app.search import authors
from app.search import query_builder as qb

log = logging.getLogger("econoai.chat")
ROUTE_MAX_TOKENS = 400
CONTEXT_MESSAGES, CONTEXT_CHARS, MAX_TITLES = 4, 300, 10
SEARCH_OFF_NOTE = (
    "Maxfiy suhbatda ilmiy qidiruv o‘chiq: qidiruv so‘zlari tashqi bazalarga yuboriladi. "
    "Qidirish uchun oddiy suhbat oching."
)

# «maqolalar top», «manbalarni qidirib ber», «adabiyotlarni izla»: the object and the verb must both be there.
_SEARCH_OBJECT = r"(?:maqola|adabiyot|manba|tadqiqot|ilmiy\s+ish|publikatsiya|article|paper)\w*"
_SEARCH_VERB = r"(?:top(?:ib|ing|gin|sang|a\s+olasan)?|qidir\w*|izla\w*|find|search)"
_SEARCH_RULE = re.compile(rf"\b{_SEARCH_OBJECT}\b(?:\s+[\w‘’'`-]+){{0,3}}\s+{_SEARCH_VERB}\b", re.IGNORECASE)

# The small model sends «X va Y bog‘liqmi?» now to chat, now to search. Two indicators the program knows and a
# word about their relation is a request to compute, unless theory, literature or a document is asked about.
_RELATION = re.compile(r"bog[‘’'`]?liq|ta[’'‘`]?sir|korrelyats|o[‘’'`]?zaro", re.IGNORECASE)
_NOT_COMPUTE = re.compile(
    r"nazariy|tushuntir|nima degani|nimani anglat|gipotez|mavzu|metod|maqola|adabiyot|manba|tadqiqot|olim|"
    r"ilmiy|o[‘’'`]?rganilgan|hujjat|hisobot|jadval|fayl",
    re.IGNORECASE,
)

# «Kitobda ... nima deyilgan?», «yuklagan faylim»: the user means a document of their own.
_OWN_DOCUMENT = re.compile(
    r"\b(?:kitob|hujjat|fayl|pdf|maqola|qo[‘’'`]?llanma|darslik)\w*(?:da|dagi|ning|im|imni)\b|"
    r"\b(?:hujjat|fayl|pdf)\w*ni\b|"
    r"\byuklagan\w*|\byuklangan\b",
    re.IGNORECASE,
)

# «Kitobda blokcheyn haqida nima deyilgan?» is certain. «Maqolaning tuzilishi» and «soliq hujjatlari» are not.
_IN_MY_BOOK = re.compile(
    r"\b(?:kitob|hujjat|fayl|pdf|qo[‘’'`]?llanma|darslik)(?:lar)?(?:(?:im|imiz)?(?:da|dagi|dan)|im|imiz)\b",
    re.IGNORECASE,
)

# The whole message, not its beginning: «Salom, inflyatsiya haqida ayt» is a question.
_HELLO = (
    r"(?:as+alomu?\s+alaykum|va\s+alaykum\s+as+alom|salom(?:lar)?|[hx]ayrli\s+(?:kun|tong|kech)|hello|hi|privet)"
    r"(?:\s+(?:econoai|hammaga|sizga|senga))?"
)
_WHO = (
    r"(?:o'zing(?:iz)?\s+)?(?:sen|siz)?\s*(?:o'zi\s+)?(?:kim(?:san|siz)|nima\s+(?:san|siz)|"
    r"nima(?:lar)?(?:ni)?\s+qila\s+ola(?:san|siz)|isming(?:iz)?\s+nima)"
    r"|o'zing(?:iz)?(?:ni)?\s+(?:haqingda|haqingizda|tanishtir(?:ing)?)(?:\s+(?:ayt|gapir|ma'lumot)\w*(?:\s+ber\w*)?)?"
)
_GREETING = re.compile(rf"(?P<hello>{_HELLO})?\s*(?P<who>{_WHO})?")

NOTHING_LISTED = "Oldingi qidiruvda hech qanday ish topilmadi, shuning uchun yillarini ham aytib bo‘lmaydi."
YEARS_QUESTION = 8  # words
_WHICH_YEARS = re.compile(
    r"\bnech[ai]nchi\s+yil(?:gacha|lar|dan)\w*"
    r"|(?=.*\b(?:maqola|ish|manba|ro'yxat|top|chiq|nashr|ular)\w*).*\b(?:nech[ai]nchi|qaysi)\s+yil"
)

DESCRIPTIONS = {
    "chat": "tushuntirish, maslahat, matn yozish, oldingi javob haqida savol; boshqa vosita kerak bo‘lmasa",
    "search": "ilmiy maqola, adabiyot yoki «tadqiqotlar nima deydi» so‘ralganda (ilmiy bazalarda qidiruv)",
    "documents": "foydalanuvchi yuklagan hujjatlarda nima yozilgani so‘ralganda",
    "data": "iqtisodiy ko‘rsatkichlar bo‘yicha hisob-kitob so‘ralganda: qanday o‘zgargan, bir-biriga qanday "
    "ta’sir qiladi, prognoz (rasmiy statistika yuklab olinadi, foydalanuvchi fayli kerak emas)",
    "previous": "oldingi javobdagi jadval bilan yana hisoblash so‘ralganda (masalan, endi prognoz qil)",
}
EXAMPLES = {
    "chat": ("Fixed effects modeli nima?", '{"tool": "chat"}'),
    "search": (
        "Pul o‘tkazmalari va kambag‘allik bo‘yicha qanday tadqiqotlar bor?",
        '{"tool": "search", "concepts": [{"name": "pul o‘tkazmalari", "synonyms_en": ["remittances"]}, '
        '{"name": "kambag‘allik", "synonyms_en": ["poverty"]}], "years_from": null}',
    ),
    "documents": ("Yuklagan hisobotimda qanday xulosa qilingan?", '{"tool": "documents"}'),
    "data": (
        "2010 yildan beri eksport pul o‘tkazmalariga bog‘liq bo‘lganmi?",
        '{"tool": "data", "indicators": [{"name": "eksport", "synonyms_en": ["exports"]}, '
        '{"name": "pul o‘tkazmalari", "synonyms_en": ["remittances"]}], '
        '"country": "UZB", "year_from": 2010, "year_to": null}',
    ),
    "previous": ("Endi shuni keyingi 5 yilga prognoz qil", '{"tool": "previous"}'),
}


@dataclass
class Route:
    tool: str
    by: str  # attachment | user | rule | ai | fallback | books (the program looked into the documents)
    note: str | None = None
    concepts: qb.ConceptSet | None = None
    terms: dict[str, Any] | None = None  # data: indicators, country, years as the model named them
    answer: str | None = None  # a fixed answer by the program: no model is asked
    reuse_dataset: bool = False  # data: continue with the table of the previous analysis
    author: AuthorName | None = None  # search: works of this person, not works on a subject (ADR-038)
    market: MarketTurn | None = None  # supply and demand formulas read from the message (ADR-035)
    exercises: practice.PracticeTurn | None = None  # problems for a class (ADR-041)


@dataclass
class RouteInput:
    question: str
    local_only: bool
    sensitive: bool
    forced: str | None = None
    attached_documents: bool = False
    document_titles: list[str] = field(default_factory=list)  # documents the AI may choose to read
    hidden_titles: list[str] = field(default_factory=list)  # confidential ones it may not open by itself
    history: list[Message] = field(default_factory=list)
    previous_dataset: str | None = None  # title of the table the last analysis in this conversation used
    previous_market: dict[str, Any] | None = None  # stored data of the last answer when it was a market one
    previous_practice: dict[str, Any] | None = None  # stored data of the last answer when it was problems
    previous_search: dict[str, Any] | None = None  # stored data of the last answer when it was a search
    answers_clarification: bool = False  # the AI asked back about that table and this is the answer

    @property
    def external_allowed(self) -> bool:
        return not (self.local_only or self.sensitive)

    def offered(self) -> list[str]:
        tools = ["chat"]
        if self.external_allowed:
            tools.append("search")
        if self.document_titles:
            tools.append("documents")
        # Only indicator codes go to the statistics services, never the question (ADR-029), so official data
        # works in a confidential conversation too; not when the question itself holds personal data.
        if not self.sensitive:
            tools.append("data")
        if self.previous_dataset:
            tools.append("previous")
        return tools


def route_messages(r: RouteInput) -> list[Message]:
    tools = r.offered()
    lines = [
        "Siz yo‘naltiruvchisiz: foydalanuvchi xabariga qaysi vosita javob berishini tanlaysiz.",
        "Savolga javob bermang, faqat JSON qaytaring.",
        "Vositalar:",
        *(f'- "{t}": {DESCRIPTIONS[t]}' for t in tools),
    ]
    if "documents" in tools:
        titles = "; ".join(f"«{t[:80]}»" for t in r.document_titles[:MAX_TITLES])
        lines.append(f"Yuklangan hujjatlar: {titles}")
    if "search" in tools:
        lines.append(
            '"search" bo‘lsa, "concepts" ga qidiriladigan 1–4 tushunchani inglizcha sinonimi bilan yozing.'
        )
    if r.previous_search:
        n = len(r.previous_search.get("works") or [])
        lines.append(
            f"Oldingi javobda {n} ta ilmiy ish ro‘yxati berilgan. Shu "
            'ro‘yxat haqidagi savolga (qaysi biri, kim yozgan, nechta, farqi nima) "chat" ni tanlang.'
        )
    if "data" in tools:
        lines.append(f'"data" bo‘lsa, shu maydonlarni ham qo‘shing. {TERMS_SCHEMA_PROMPT}')
    if "previous" in tools:
        lines.append(f"Oldingi tahlil jadvali: «{(r.previous_dataset or '')[:160]}»")
    lines.append("Misollar:")
    lines += [f"Xabar: {EXAMPLES[t][0]}\n{EXAMPLES[t][1]}" for t in tools]
    parts = []
    context = r.history[-CONTEXT_MESSAGES:]
    if context:
        parts.append("Oldingi suhbat (qisqa):")
        parts += [
            f"{'Foydalanuvchi' if m.role == 'user' else 'Yordamchi'}: {m.content[:CONTEXT_CHARS]}"
            for m in context
        ]
    parts.append(f"Xabar: {r.question}")
    return [Message("system", "\n".join(lines)), Message("user", "\n".join(parts))]


def parse_route(raw: str, offered: list[str]) -> Route:
    """The model's choice; ValueError when there is no offered tool in it."""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in the routing answer")
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError as e:
        raise ValueError("invalid routing JSON") from e
    tool = data.get("tool") if isinstance(data, dict) else None
    if tool not in offered:
        raise ValueError(f"tool not offered: {tool!r}")
    concepts = None
    if tool == "search":
        try:
            concepts = qb.parse_concepts(json.dumps(data))
        except ValueError:
            concepts = None  # asked for separately
    if tool == "previous":
        return Route("data", "ai", reuse_dataset=True)
    terms = None
    if tool == "data":
        try:
            parse_terms(data)
            terms = data
        except ValueError:
            terms = None  # asked for separately
    return Route(tool, "ai", concepts=concepts, terms=terms)


def maybe_in_note(titles: list[str]) -> str:
    names = ", ".join(f"«{t[:80]}»" for t in titles[:3])
    return (
        f"Bu mavzu {names} da ham uchrashi mumkin. Undan javob kerak bo‘lsa, savolga «kitobda» deb qo‘shing."
    )


def hidden_match_note(titles: list[str]) -> str:
    names = ", ".join(f"«{t[:80]}»" for t in titles[:3])
    return (
        f"Bu mavzu maxfiy deb belgilangan hujjatingizda bor: {names}. Maxfiy hujjatni AI o‘zi ochmaydi: "
        "undan javob olish uchun hujjatni savolga biriktiring."
    )


def hidden_note(titles: list[str]) -> str:
    names = ", ".join(f"«{t[:80]}»" for t in titles[:3]) + (" va boshqalar" if len(titles) > 3 else "")
    return (
        f"Maxfiy deb belgilangan hujjatni ({names}) AI o‘zi ochmaydi. Shu hujjat bo‘yicha javob olish uchun "
        "uni savolga biriktiring: javobni faqat lokal model tayyorlaydi va suhbat maxfiy bo‘ladi."
    )


def rule_route(r: RouteInput) -> Route | None:
    if r.attached_documents:
        return Route("documents", "attachment")
    if r.forced in (None, "chat") and (hello := _greeting(r.question)):
        return Route("chat", "rule", answer=hello)
    if r.answers_clarification and r.forced in (None, "data"):
        return Route("data", "rule", reuse_dataset=True)
    note = None
    if r.forced in (None, "chat"):  # computed by the program at once, no model needed
        solved, note = recognise(r.question, r.previous_market)
        if solved:
            return Route("market", "rule", market=solved)
        if exercises := practice.recognise(r.question, r.previous_practice):
            return Route("practice", "rule", exercises=exercises)
    person = authors.find_author(r.question) if r.forced in (None, "search") else None
    if r.forced or note:
        return Route(r.forced or "chat", "user" if r.forced else "rule", note=note, author=person)
    if r.previous_search and (years := _years_of_found(r.question, r.previous_search)):
        return Route("chat", "rule", answer=years)
    if person or _SEARCH_RULE.search(r.question):
        if r.external_allowed:
            return Route("search", "rule", author=person)
        return Route("chat", "rule", note=SEARCH_OFF_NOTE)
    if r.hidden_titles and not r.document_titles and _OWN_DOCUMENT.search(r.question):
        return Route("chat", "rule", answer=hidden_note(r.hidden_titles))
    if _asks_to_compute(r):
        return Route("data", "rule")
    if r.document_titles and _IN_MY_BOOK.search(r.question):
        return Route("documents", "rule")
    if r.offered() == ["chat"]:
        return Route("chat", "rule")
    return None


def _greeting(question: str) -> str | None:
    text = " ".join(re.sub(r"[^\w\s']", " ", to_latin(question)).split())
    found = _GREETING.fullmatch(text) if text else None
    if found is None:
        return None
    return ABOUT_ME.format(hello="Assalomu alaykum! " if found["hello"] else "")


def _years_of_found(question: str, data: dict[str, Any]) -> str | None:
    """«Nechanchi yilgacha chiqyabdi?» after a search is about the list that was just shown. The model sent it
    to a new search, which brought works on «one year after a stroke» (2026-12-29)."""
    text = to_latin(question)
    if len(text.split()) > YEARS_QUESTION or not _WHICH_YEARS.search(text) or concepts_in(question):
        return None
    works = data.get("works") or []
    if not works:
        return NOTHING_LISTED
    years = Counter(y for w in works if (y := w["work"].get("year")))
    if not years:
        return None
    lines = [f"- {y}-yil: {n} ta" for y, n in sorted(years.items(), reverse=True)]
    unknown = len(works) - years.total()
    if unknown:
        lines.append(f"- yili ko‘rsatilmagan: {unknown} ta")
    since = (data.get("query") or {}).get("years_from")
    limit = f"Qidiruv {since}-yildan boshlab qilingan." if since else "Qidiruvda yil chegarasi yo‘q edi."
    return (
        f"Yuqorida ko‘rsatilgan {len(works)} ta ish: {authors.years_text(list(years))}.\n\n"
        + "\n".join(lines)
        + f"\n\n{limit} Boshqa davr kerak bo‘lsa, savolda yozing: "
        "masalan, «2020-yildan keyingi maqolalarni top»."
    )


def _asks_to_compute(r: RouteInput) -> bool:
    q = r.question
    return (
        "data" in r.offered()
        and bool(_RELATION.search(q))
        and not _NOT_COMPUTE.search(q)
        and len(concepts_in(q)) >= 2
    )


async def choose(r: RouteInput, runtime: LLMRuntime) -> Route:
    route = rule_route(r)
    if route is not None:
        return route
    try:
        answer = await complete(
            runtime,
            route_messages(r),
            local_only=r.local_only,
            sensitive_detected=r.sensitive,
            max_output_tokens=ROUTE_MAX_TOKENS,
            temperature=0.0,
        )
        return parse_route(answer.text, r.offered())
    except ValueError as e:
        log.info("chat routing: %s; answering as plain chat", e)
    except (NoProviderAvailable, LLMError) as e:
        log.warning("chat routing: no model answered (%s)", e)
    return Route("chat", "fallback")
