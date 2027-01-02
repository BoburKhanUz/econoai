"""A chat turn in which the AI picks the tool (ADR-028): plain chat, academic search, the user's documents or
official statistics (ADR-029). Supply and demand formulas are solved by the program itself (ADR-035); the
solutions of practice problems are computed by it too (ADR-041).

The tools are the existing ones (`connectors.service.run_search`, `documents.qa`); this module routes, streams
and stores. What an answer cites is stored next to it (`messages.tool_data`), so a reopened conversation shows
the same works and excerpts. Works come only from the real APIs with their provenance (rule 6); the summary
may use only the numbered abstracts and passages of open full texts (ADR-032)
it was given; its [n] markers and numbers are checked in code (rules 10, 11).

Privacy: a question with personal data or a confidential document makes the conversation local-only for good,
and a local-only conversation never sends search words to outside databases.

Data: the program finds and loads the indicators (`datasources.auto`), then the analysis assistant runs
unchanged on that table: the code computes, the model interprets, the numbers are checked. The run is stored.

Events: turn, route, tool_data, start, delta, done | error, saved (always last). A data turn has the analysis
assistant's events (plan, result, start, delta, rewrite, done | error) after tool_data.
"""

import asyncio
import logging
import math
import re
import time
import uuid
from collections.abc import AsyncIterator, Collection
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Literal

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.analysis import assistant
from app.analysis.followup import answered_question
from app.analysis.practice import ProblemError, Solved, conditions
from app.analysis.runs import RunError
from app.chat import market, practice, prompts, routing
from app.chat.analysis_turn import clarify_data, parse_event, prior_analyses
from app.chat.glossary import glossary
from app.chat.service import (
    ChatError,
    answer_to,
    conversation_out,
    earlier,
    get_owned,
    history_for_model,
    last_question,
    make_title,
    store_answer,
)
from app.chat.sse import sse_event
from app.connectors.base import HttpConnector
from app.connectors.fulltext import FullText, FullTextReader, Passage, coverage, passages
from app.connectors.service import MergedWork, SearchResult, run_search, title_key
from app.connectors.types import AuthorName, SearchQuery, SourceName, Work
from app.connectors.uzbek import to_latin
from app.core.config import get_settings
from app.datasets.service import DatasetError
from app.datasources.auto import AutoDataError, load_for_question
from app.db.models import AnalysisRun, ChatMessage, Dataset, Document
from app.db.session import get_sessionmaker
from app.documents import qa
from app.documents.embeddings import EmbeddingError, OllamaEmbedder
from app.documents.service import DocumentError, about, own_first, readable_by
from app.llm.complete import complete
from app.llm.privacy import detect_sensitive
from app.llm.relay import pings_while, relay
from app.llm.router import NoProviderAvailable, RoutePlan, Started, plan_route
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.llm.types import ChatChunk, LLMError, Message
from app.references.support import Support, TooSlow, check_support
from app.search import authors, memory
from app.search import query_builder as qb

log = logging.getLogger("econoai.chat")
ToolName = Literal["chat", "search", "documents", "data"]
SEARCH_LIMIT = 25  # works asked from each source; with 10 the well-known ones were often not among them
LIST_REMEMBERED = 3  # answers
AUTHOR_LIMIT = 50  # works asked from each source by the name of an author: most are of namesakes
SOURCE_NAMES = {  # those with an author field
    "openalex": "OpenAlex",
    "crossref": "Crossref",
    "doaj": "DOAJ",
    "uz_journals": "O‘zbekiston iqtisodiyot jurnallari",
}
MAX_WORKS = 20  # works kept in the answer
LOCAL_WORKS = 4  # places kept for relevant works of Uzbekistan
LOCAL_FIRST = 4  # of them the first ones when the question is about Uzbekistan
LOCAL_FITS = 0.75  # share of the concepts of the question such a work must speak about
LOCAL_ABSTRACT = 200  # characters; the library cards of ZiyoNET say hardly more than the title
LOCAL_SOURCES = {"openalex_uz", "ziyonet", "uz_journals"}
SUMMARY_WORKS = 6  # works whose abstracts the model reads
ABSTRACT_FOR_MODEL, ABSTRACT_STORED = 900, 1500
ABSTRACT_WITH_TEXT = 500  # next to passages of the full text
RECALLED_WORKS = 3  # articles read before whose texts the model gets, next to the newly read ones (ADR-043)
KEPT_WORKS = 4  # articles read before that answer a question which did not ask for articles (ADR-050)
READ_CANDIDATES = 8  # first works among which open PDFs are looked for

SEARCH_PROMPT = (
    """Siz ilmiy qidiruv natijalarini tushuntirasiz. Sizga foydalanuvchi savoli va topilgan
ishlarning raqamlangan ro‘yxati beriladi: sarlavha, annotatsiya, ba’zilarida to‘liq matndan parchalar.

Qoidalar:
1. Faqat berilgan sarlavha, annotatsiya va parchalardan foydalaning; o‘zingizdan fakt, raqam yoki
   muallif qo‘shmang.
2. Har bir da’vodan keyin manba raqamini kvadrat qavsda yozing: [1] yoki [2, 3]. Raqam aynan shu fikr
   yozilgan ishniki bo‘lsin: bir mamlakat haqidagi natijani boshqa mamlakat haqidagi ishga bog‘lamang.
   Natija model hisobi, faraz yoki prognoz bo‘lsa, buni va shartini ayting («o‘tkazmalar 50 foiz kamaysa,
   … oshishi hisoblangan»), bo‘lib o‘tgan voqea qilib yozmang. Muallif boshqa tadqiqotchidan keltirgan
   fikrni «boshqa tadqiqotlarga ko‘ra» deb yozing.
3. Javob to‘liq va aniq bo‘lsin, shu tartibda:
   - savolga 2–3 gapda to‘g‘ridan-to‘g‘ri javob, eng muhim natija bilan;
   - 3–5 ta bo‘lim: har biri qalin sarlavha (**Sarlavha**) va 2–4 gap. Ishlarni birma-bir emas, mavzu
     bo‘yicha birlashtiring. Har bo‘limda parchalardagi aniq narsani ayting: qaysi mamlakat, davr va usul,
     qanday raqam yoki bog‘liqlik topilgan, bu nima sababdan yuz beradi;
   - **Farqlar va cheklovlar**: ishlar nimada bir-biriga to‘g‘ri kelmaydi yoki nimani ko‘rsatmaydi;
   - **Xulosa**: bundan amalda nima kelib chiqadi, 1–2 gap.
   «Samaradorlikni oshiradi» kabi umumiy gapning o‘zi yetmaydi: qanday va qancha ekanini parchadan
   ayting. Parchada raqam bo‘lmasa, raqam yozmang. Bir fikrni ikki marta aytmang.
4. Savolga aloqasi yo‘q ishlarni tilga olmang. Hech biri mos kelmasa, buni ochiq ayting va qidiruvni qanday
   aniqlashtirish mumkinligini taklif qiling.
5. O‘zbek tilida (lotin yozuvida), sodda yozing. «Atamalar» ro‘yxati berilsa, atamalarni aynan
   shunday tarjima qiling. «Empowerment» — «imkoniyatlarini kengaytirish», «healthcare» — «sog‘liqni
   saqlash». Manbalar ro‘yxatini yozmang: uni dastur
   ko‘rsatadi."""
    + prompts.STYLE
)

# The articles read before, for a question that did not ask for articles (ADR-050): the same answer, but what
# the model knows itself may complete it under a heading of its own, as with the user's documents.
_ONLY_WORKS = """o‘zingizdan fakt, raqam yoki
   muallif qo‘shmang."""
_WORKS_AND_MORE = f"""{_ONLY_WORKS}
   Istisno: eng oxirida «**{qa.EXTRA_HEADING}**» sarlavhasi va 2–4 gap — ishlarda yo‘q, lekin mavzuni
   tushunishga yordam beradigan izoh yoki sodda misol. Bu qismda manba raqami, statistika, sana va muallif
   nomi bo‘lmasin."""
_NO_FIT = """Hech biri mos kelmasa, buni ochiq ayting va qidiruvni qanday
   aniqlashtirish mumkinligini taklif qiling."""
_NO_FIT_MEMORY = """Ishlarning hech birida savolning o‘ziga
   javob bo‘lmasa, faqat «Saqlangan maqolalarda bu savolga javob topilmadi» deb yozing va to‘xtang."""
MEMORY_PROMPT = SEARCH_PROMPT.replace(_ONLY_WORKS, _WORKS_AND_MORE).replace(_NO_FIT, _NO_FIT_MEMORY)

NO_WORKS = (
    "Ilmiy bazalarda bu so‘rov bo‘yicha ish topilmadi. "
    "Savolni qisqaroq yoki boshqa atamalar bilan yozib ko‘ring."
)
NOT_SEARCHED = "{names} ga ulanmaganman, shuning uchun ishlarni ochiq ilmiy bazalardan qidirdim."
NOTE_FOR_MODEL = (
    "Eslatma: ishlar {names} dan emas, ochiq bazalardan topilgan. Bu foydalanuvchiga aytildi, takrorlamang: "
    "faqat mavzu bo‘yicha yozing.\n\n"
)
BOOKS_SILENT = "Hujjatlaringizda bu savolga javob topilmadi."
ARTICLES_SILENT = "Saqlangan maqolalarda bu savolga javob topilmadi."
# How close in meaning the nearest part of a document is to a question the document is about, and to one it
# may only touch (ADR-049: measured on real questions).
ABOUT = 0.61
TOUCHES = 0.555
SOURCES_DOWN = "Ilmiy bazalar hozir javob bermadi. Birozdan keyin qayta urinib ko‘ring."


@dataclass
class ToolTurn:
    conversation_id: uuid.UUID
    user_message_id: int
    user_id: int
    question: str
    conversation: dict[str, Any]
    route_input: routing.RouteInput
    messages: list[Message]  # plain chat: system prompt and the history with this question
    findings: list[str]
    document_ids: list[uuid.UUID]  # documents the answer may read
    hidden_ids: list[uuid.UUID] = field(default_factory=list)  # confidential ones it may not open by itself
    previous_dataset_id: uuid.UUID | None = None  # the table of the last analysis in this conversation
    prior: list[assistant.PriorTurn] = field(default_factory=list)  # for follow-ups about that table
    replace: bool = False  # the question was asked before: the new answer takes the place of the old one
    keep_old: bool = False  # ...and the old answer is a finished one: only a real answer may replace it
    # filled while streaming
    tool: str = "chat"
    data: dict[str, Any] | None = None
    text: list[str] = field(default_factory=list)
    provider: dict[str, Any] | None = None
    route_reason: str | None = None
    tokens: dict[str, int | None] = field(
        default_factory=lambda: {"input_tokens": None, "output_tokens": None}
    )
    error_code: str | None = None
    run_id: int | None = None
    done_sent: bool = False  # the analysis assistant sends its own `done`
    saved: bool = False
    message_id: int | None = None
    started: float = field(default_factory=time.monotonic)

    @property
    def local_only(self) -> bool:
        return self.route_input.local_only

    @property
    def sensitive(self) -> bool:
        return self.route_input.sensitive

    def latency_ms(self) -> int:
        return int((time.monotonic() - self.started) * 1000)


def prepare(
    db: Session,
    runtime: LLMRuntime,
    user_id: int,
    conversation_id: uuid.UUID,
    content: str,
    document_ids: list[uuid.UUID] | None = None,
    tool: ToolName | None = None,
    replace: bool = False,
) -> ToolTurn:
    settings = runtime.settings
    content = content.strip()
    if not content:
        raise ChatError(422, "Xabar bo‘sh bo‘lmasligi kerak.")
    if len(content) > settings.chat_max_message_chars:
        raise ChatError(422, f"Xabar juda uzun (ko‘pi bilan {settings.chat_max_message_chars} belgi).")
    conv = get_owned(db, user_id, conversation_id)
    asked = last_question(db, conv.id, content, document_ids=set(document_ids or ())) if replace else None
    before = asked.id if asked else None
    old = answer_to(db, asked.id, conv.id) if asked else None
    ready = list(
        db.scalars(
            select(Document)
            .where(readable_by(user_id), Document.status == "ready")
            .order_by(*own_first(user_id))
        )
    )
    attached: list[Document] = []
    if document_ids:
        wanted = set(document_ids)
        attached = [d for d in ready if d.id in wanted]
        if len(attached) != len(wanted):
            raise ChatError(404, "Ba’zi hujjatlar topilmadi yoki hali tayyor emas.")
    findings = detect_sensitive(content)
    local_only = conv.local_only or bool(findings) or any(d.confidential for d in attached)
    if tool == "search" and local_only:
        raise ChatError(422 if findings else 409, routing.SEARCH_OFF_NOTE)
    # Not attached: the AI may read the user's documents, but a confidential one only if the user attached it
    # or the conversation is local-only already (reading it would make the conversation local-only silently).
    readable = attached or [d for d in ready if local_only or not d.confidential]
    hidden = [] if attached else [d for d in ready if d not in readable]
    if tool == "documents" and not readable:
        raise ChatError(409, routing.hidden_note([d.title for d in hidden]) if hidden else qa.NO_DOCS)
    if local_only and not conv.local_only:
        conv.local_only, conv.local_only_reason = True, "sensitive_data"
    if not conv.title:
        conv.title = make_title(content)
    conv.updated_at = datetime.now(UTC)
    history = history_for_model(db, conv.id, settings.chat_history_messages, before)
    previous = _previous_dataset(db, conv.id, before)
    prior = prior_analyses(db, conv.id, before)
    msg = asked or ChatMessage(
        conversation_id=conv.id,
        role="user",
        content=content,
        privacy_flags=[f.kind for f in findings],
        tool_data={"document_ids": [str(d.id) for d in attached]} if attached else None,
    )
    db.add(msg)
    db.commit()
    return ToolTurn(
        conversation_id=conv.id,
        user_message_id=msg.id,
        user_id=user_id,
        question=content,
        conversation=conversation_out(conv),
        route_input=routing.RouteInput(
            question=content,
            local_only=conv.local_only,
            sensitive=bool(findings),
            forced=tool,
            attached_documents=bool(attached),
            document_titles=[d.title for d in readable],
            hidden_titles=[d.title for d in hidden],
            history=history,
            previous_dataset=previous.title if previous else None,
            previous_market=_previous_data(db, conv.id, msg.id, "market"),
            previous_practice=_previous_data(db, conv.id, msg.id, "practice"),
            previous_search=_previous_data(db, conv.id, msg.id, "search"),
            answers_clarification=_answers_clarification(db, conv.id, content, prior, previous, before),
        ),
        messages=[Message("system", prompts.SYSTEM_PROMPT), *history, Message("user", content)],
        findings=[f.label_uz for f in findings],
        document_ids=[d.id for d in readable],
        hidden_ids=[d.id for d in hidden],
        previous_dataset_id=previous.id if previous else None,
        prior=prior,
        replace=replace,
        keep_old=old is not None and old.status == "complete",
    )


def _previous_dataset(db: Session, conversation_id: uuid.UUID, before: int | None = None) -> Dataset | None:
    """The dataset of the conversation's last analysis (or of the AI's question back about one), for
    questions like «endi prognoz qil»."""
    last = db.scalars(
        select(ChatMessage)
        .where(
            earlier(before),
            ChatMessage.conversation_id == conversation_id,
            or_(ChatMessage.analysis_run_id.is_not(None), ChatMessage.tool_data["kind"].astext == "clarify"),
        )
        .order_by(ChatMessage.id.desc())
        .limit(1)
    ).first()
    if last is None:
        return None
    if last.analysis_run_id is None:
        return db.get(Dataset, uuid.UUID(last.tool_data["dataset_id"]))
    run = db.get(AnalysisRun, last.analysis_run_id)
    return db.get(Dataset, run.dataset_id) if run else None


def _previous_data(db: Session, conversation_id: uuid.UUID, before: int, tool: str) -> dict[str, Any] | None:
    """The stored data of the last answer of the conversation when `tool` gave it. A plain answer in between
    does not count after a search: two questions in a row may be about the same list."""
    answers = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.role == "assistant",
            ChatMessage.id < before,
        )
        .order_by(ChatMessage.id.desc())
        .limit(LIST_REMEMBERED if tool == "search" else 1)
    ).all()
    last = next((a for a in answers if a.tool), None)
    return last.tool_data if last is not None and last.tool == tool else None


def _answers_clarification(
    db: Session,
    conversation_id: uuid.UUID,
    content: str,
    prior: list[assistant.PriorTurn],
    ds: Dataset | None,
    before: int | None = None,
) -> bool:
    """The last answer was a question back and this message is one of its options or names a column. Anything
    else is a new question, which the router sees as usual."""
    last = db.scalars(
        select(ChatMessage)
        .where(
            earlier(before),
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.role == "assistant",
        )
        .order_by(ChatMessage.id.desc())
        .limit(1)
    ).first()
    if ds is None or last is None or (last.tool_data or {}).get("kind") != "clarify":
        return False
    return content in last.tool_data["options"] or len(answered_question(content, prior, ds)[1]) < len(prior)


def _save(turn: ToolTurn, status: str) -> None:
    if turn.saved:
        return
    turn.saved = True
    prov = turn.provider or {}
    with get_sessionmaker()() as db:
        turn.message_id = store_answer(
            db,
            turn.conversation_id,
            replaces_answer_to=turn.user_message_id if turn.replace else None,
            content="".join(turn.text),
            status=status,
            provider=prov.get("provider"),
            model=prov.get("model"),
            locality=prov.get("locality"),
            route_reason=turn.route_reason,
            latency_ms=turn.latency_ms(),
            error_code=turn.error_code,
            tool=turn.tool if turn.tool != "chat" else None,
            tool_data=turn.data,
            analysis_run_id=turn.run_id,
            **turn.tokens,
        )


def _fail(turn: ToolTurn, code: str, message: str) -> str:
    turn.error_code = code
    return sse_event("error", {"code": code, "message": message})


async def _generate(
    turn: ToolTurn, runtime: LLMRuntime, plan: RoutePlan, messages: list[Message]
) -> AsyncIterator[str]:
    """start and delta events of one model answer; on failure an error event and `turn.error_code`."""
    turn.route_reason = plan.reason
    async for item in relay(plan, messages, runtime):
        if isinstance(item, str):  # keep-alive ping
            yield item
        elif isinstance(item, Started):
            turn.provider = {
                "provider": item.provider.name,
                "model": item.provider.model,
                "locality": item.provider.locality,
            }
            skipped = [{"provider": e.provider, "kind": e.kind} for e in item.skipped]
            yield sse_event("start", {**turn.provider, "skipped": skipped})
        elif isinstance(item, ChatChunk):
            for key in turn.tokens:
                if getattr(item, key) is not None:
                    turn.tokens[key] = getattr(item, key)
            if item.text:
                turn.text.append(item.text)
                yield sse_event("delta", {"text": item.text})
        elif isinstance(item, NoProviderAvailable):
            code, message = prompts.no_provider_message(
                item.plan.local_only, [(e.provider, e.kind) for e in item.errors]
            )
            log.warning("chat tool turn: %s (%s)", code, item)
            yield _fail(turn, code, message)
            return  # relay() does not end by itself after an exception
        elif isinstance(item, LLMError):
            log.warning("chat tool turn: stream interrupted: %s", item)
            yield _fail(turn, "stream_interrupted", prompts.interrupted_message(item.provider, item.kind))
            return
        else:
            raise item


def _plan(turn: ToolTurn, runtime: LLMRuntime) -> RoutePlan:
    return plan_route(
        runtime.providers,
        runtime.settings,
        runtime.book,
        conversation_local_only=turn.local_only,
        sensitive_detected=turn.sensitive,
    )


# --- academic search ------------------------------------------------------------------------------


SHORT_QUESTION = 4  # words
_REFERS = re.compile(r"\b(shu|bu|ular|ushbu|yuqoridagi)\w*\b", re.IGNORECASE)


def concept_question(question: str, history: list[Message]) -> str:
    """The question for the concept prompt. The previous one is added only when this one points back to it
    («shu haqda maqolalar top»): next to a complete question it brings foreign terms and numbers."""
    asked = [m.content for m in history if m.role == "user"][-1:]
    if asked and (len(question.split()) <= SHORT_QUESTION or _REFERS.search(question)):
        return f"{question} (oldingi savol: {asked[0][:300]})"
    return question


async def _concepts(turn: ToolTurn, runtime: LLMRuntime) -> qb.ConceptSet | None:
    question = concept_question(turn.question, turn.route_input.history)
    try:
        answer = await complete(
            runtime,
            [Message("system", qb.SYSTEM), Message("user", qb.user_prompt(question))],
            local_only=turn.local_only,
            sensitive_detected=turn.sensitive,
            max_output_tokens=600,
        )
        return qb.parse_concepts(answer.text)
    except (NoProviderAvailable, LLMError, ValueError) as e:
        log.info("chat search: no concepts (%s); searching with the question itself", e)
        return None


def search_query(question: str, concepts: qb.ConceptSet | None) -> SearchQuery:
    text, year = "", None
    if concepts is not None:
        built = qb.build_queries(concepts)
        text, year = built.search_text, built.years_from
    if len(text) < 2:
        text = qb.clean_term(qb.without_databases(question) or question)
    terms = qb.local_terms(concepts) if concepts is not None else []
    return SearchQuery(text=text[:300], year_from=year, limit=SEARCH_LIMIT, terms_uz=terms)


async def find_for_topic(topic: str, connectors: dict[SourceName, HttpConnector]) -> SearchResult:
    """The search of a chat turn without a conversation; only the relevant works, best first."""
    settings = get_settings()
    known = None
    try:
        messages = [Message("system", qb.SYSTEM), Message("user", qb.user_prompt(topic))]
        answer = await complete(
            get_llm_runtime(), messages, local_only=True, sensitive_detected=False, max_output_tokens=600
        )
        known = qb.parse_concepts(answer.text)
    except (NoProviderAvailable, LLMError, ValueError) as e:
        log.info("topic search: no concepts (%s); searching with the topic itself", e)
    q = search_query(topic, known)
    result = await run_search(
        q,
        connectors,
        session_factory=get_sessionmaker(),
        ttl_hours=settings.search_cache_ttl_hours,
        overall_timeout=settings.search_timeout_seconds + 5,
    )
    names = concept_names(q, known)
    result.works = rank_works(relevant_works(result.works, names) if known else result.works, names)
    return result


def concept_names(q: SearchQuery, concepts: qb.ConceptSet | None) -> list[list[str]]:
    """Names of each concept of the question, Uzbek and English."""
    if concepts is None:
        return [[w] for w in q.text.split() if len(w) > 3]
    return [[c.name, *c.synonyms_en] for c in qb.subjects(concepts)]


def rank_works(works: list[MergedWork], names: list[list[str]], year: int | None = None) -> list[MergedWork]:
    """The databases rank differently and some hardly at all, so the program orders the works by how many
    concepts of the question the title and the abstract mention, then by citations a year: a tenfold count is
    worth a fifth of a concept, so a famous work on something else stays below. Works without a count (World
    Bank, ZiyoNET, HAL) are taken as cited twice a year. Equal works keep the databases' order."""
    now = year or date.today().year

    def score(m: MergedWork) -> float:
        title = to_latin(m.work.title)
        said = coverage(title, names) + coverage(f"{title} {to_latin(m.work.abstract or '')}", names)
        count = m.most_cited_by
        yearly = 2.0 if count is None else count / max(1, now + 1 - (m.work.year or 2000))
        return round(said, 1) + 0.2 * math.log10(1 + yearly)

    return sorted(works, key=lambda m: -score(m))


def relevant_works(works: list[MergedWork], names: list[list[str]]) -> list[MergedWork]:
    """Without the works that share only the country with the question («Walnut Populations in Asia» for
    e-commerce in Uzbekistan) or only a part of its subject. All of them when the names fit nothing."""
    subjects = [n for n in names if not qb.is_place(n)] or names

    def fits(m: MergedWork) -> bool:
        return coverage(to_latin(f"{m.work.title} {m.work.abstract or ''}"), subjects) >= 1

    return [m for m in works if fits(m)] or works


def local(m: MergedWork) -> bool:
    return not LOCAL_SOURCES.isdisjoint(m.sources)


_OURS = re.compile(
    r"\b(?:o['‘’ʻ`]?zbekiston|uzbekistan|(?:respublika|mamlakat|yurt)imiz|toshkent|samarqand|buxoro|andijon"
    r"|farg['‘’ʻ`]?ona|namangan|xorazm|surxondaryo|qashqadaryo|jizzax|sirdaryo|navoiy\s+viloyat|qoraqalpog)",
    re.IGNORECASE,
)


def about_uzbekistan(question: str) -> bool:
    return bool(_OURS.search(to_latin(question)))


def best_local(ranked: list[MergedWork], names: list[list[str]]) -> list[MergedWork]:
    """For a question about Uzbekistan. Citations are not counted for the journals of the country: its works
    came after those about Tanzania and Kosovo, and the model, which reads the first SUMMARY_WORKS, wrote that
    nothing is known about Uzbekistan (2027-01-01). The best local works on the whole subject go first and
    keep their places; the other places it reads stay for foreign ones."""
    subjects = [n for n in names if not qb.is_place(n)] or names

    def fits(m: MergedWork) -> bool:
        abstract = m.work.abstract or ""
        said = coverage(to_latin(f"{m.work.title} {abstract}"), subjects)
        return local(m) and len(abstract) >= LOCAL_ABSTRACT and said >= LOCAL_FITS * len(subjects)

    return [m for m in ranked if fits(m)][:LOCAL_FIRST]


def shown_works(ranked: list[MergedWork]) -> list[MergedWork]:
    """The first MAX_WORKS; the best local ones take the last places when citations left them out."""
    top, rest = ranked[:MAX_WORKS], ranked[MAX_WORKS:]
    late = [m for m in rest if local(m)][: max(0, LOCAL_WORKS - sum(map(local, top)))]
    for _ in late:
        top.remove(next(t for t in reversed(top) if not local(t)))
    return top + late


def with_recalled(
    found: list[MergedWork], recalled: list[memory.Recalled]
) -> tuple[list[MergedWork], dict[str, dict[str, Any]]]:
    """The works of the search and the articles read before, each once, with the texts of the latter by
    source_id. Articles the databases did not give now take the last places, not those of local works."""
    works, texts = list(found), {}
    for r in recalled:
        same = next(
            (
                m
                for m in works
                if (m.work.doi and m.work.doi == r.work.work.doi)
                or title_key(m.work) == title_key(r.work.work)
            ),
            None,
        )
        if same is None:
            if len(works) >= MAX_WORKS:
                far = (m for m in reversed(works) if m.work.source_id not in texts)
                works.remove(next((m for m in far if LOCAL_SOURCES.isdisjoint(m.sources)), works[-1]))
            works.append(same := r.work)
        texts[same.work.source_id] = r.fulltext
    return works, texts


def _read_later(works: list[MergedWork], read: dict[str, dict[str, Any]]) -> None:
    """The open texts this answer did not wait for are read in the background, for the next questions."""
    rest = [m.work for m in works if m.work.source_id not in read]
    try:
        with get_sessionmaker()() as db:
            memory.read_later(db, rest)
    except SQLAlchemyError:
        log.warning("articles not queued for reading", exc_info=True)


async def read_works(
    works: list[MergedWork], names: list[list[str]], reader: FullTextReader, most: int
) -> dict[str, dict[str, Any]]:
    """Passages of the open full text, by source_id, for the first works that have one (ADR-032). The answer
    does not wait for slow sites once enough texts are read."""
    out: dict[str, dict[str, Any]] = {}

    async def read(w: Work) -> tuple[Work, FullText | None, list[Passage]]:
        t = await reader.read(w)
        return w, t, await asyncio.to_thread(passages, t.pages, names) if t else []

    wanted = [m.work for m in works[:READ_CANDIDATES] if reader.readable(m.work)] if most > 0 else []
    tasks = [asyncio.ensure_future(read(w)) for w in wanted]
    try:
        for done in asyncio.as_completed(tasks):
            w, t, found = await done
            if t is None or not found:  # a text that never mentions the question is not worth its place
                continue
            out[w.source_id] = memory.fulltext_row(t, found)
            if len(out) >= most:
                break
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    return out


def number_works(
    works: list[MergedWork], read: dict[str, dict[str, Any]] | None = None, keep: Collection[str] = ()
) -> list[dict[str, Any]]:
    """Numbered works for the answer; those the model can read (passages or an abstract) come first. The works
    of `keep` do not give their places to read ones."""
    read = read or {}

    def unread(m: MergedWork) -> bool:
        return m.work.source_id not in read and not (m.work.abstract or "").strip()

    ordered = sorted(works, key=unread)
    # A read work must be among the summarized ones, or it was read for nothing: it takes the place of the
    # last summarized work that was not read.
    top, rest = ordered[:SUMMARY_WORKS], ordered[SUMMARY_WORKS:]
    late = [m for m in rest if m.work.source_id in read]
    free = [m for m in top if m.work.source_id not in read and m.work.source_id not in keep]
    spare = free[-len(late) :] if late else []
    late = late[: len(spare)]
    ordered = [m for m in top if m not in spare] + late + spare + [m for m in rest if m not in late]
    out = []
    for n, m in enumerate(ordered[:MAX_WORKS], 1):
        row = m.model_dump(mode="json")
        if m.work.source_id in read:
            row["fulltext"] = read[m.work.source_id]
        abstract = row["work"].get("abstract")
        if abstract and len(abstract) > ABSTRACT_STORED:
            row["work"]["abstract"] = abstract[:ABSTRACT_STORED].rstrip() + "…"
        out.append({"n": n, **row})
    return out


def _work_line(row: dict[str, Any]) -> str:
    w = row["work"]
    abstract = (w.get("abstract") or "").strip()
    text = row.get("fulltext")
    room = ABSTRACT_WITH_TEXT if text else ABSTRACT_FOR_MODEL
    if len(abstract) > room:
        abstract = abstract[:room].rsplit(" ", 1)[0] + " …"
    line = f"[{row['n']}] {w['title']} ({w.get('year') or 'yil yo‘q'})\nAnnotatsiya: {abstract or '(yo‘q)'}"
    for p in text["passages"] if text else []:
        line += f"\nTo‘liq matndan ({p['page']}-bet): {p['text']}"
    return line


def author_query(author: AuthorName) -> SearchQuery:
    return SearchQuery(
        text=author.full,
        limit=AUTHOR_LIMIT,
        author_surnames=(authors.spellings(author.surname, 10) + authors.cyrillic(author.surname))[:12],
        author_firsts=(authors.spellings(author.first, 3) + authors.cyrillic(author.first))
        if author.first
        else [],
    )


async def _author_works(
    turn: ToolTurn, connectors: dict[SourceName, HttpConnector], author: AuthorName
) -> AsyncIterator[str]:
    """Works of one person (ADR-038). The program reads the lists of authors and writes the answer. Leaves
    `turn.data` empty when the words may be a subject and there is no such author."""
    settings = get_settings()
    asked = {n: c for n, c in connectors.items() if c.searches_authors}
    task = asyncio.ensure_future(
        run_search(
            author_query(author),
            asked,
            session_factory=get_sessionmaker(),
            ttl_hours=settings.search_cache_ttl_hours,
            overall_timeout=settings.search_timeout_seconds + 5,
        )
    )
    try:
        async for ping in pings_while(task):
            yield ping
        result = task.result()
    finally:
        task.cancel()
    found = authors.works_of(author, result.works)
    if not found.works and not author.sure:
        return
    working = [s for s in result.sources if s.status == "ok"]
    if not found.works and turn.keep_old:  # an empty search is no reason to lose the works found before
        turn.data = {}
        yield _fail(turn, "nothing_found", NO_WORKS if working else SOURCES_DOWN)
        return
    works = [{"n": n, **m.model_dump(mode="json")} for n, m in enumerate(found.works[:MAX_WORKS], 1)]
    for row in works:
        if len(row["work"].get("abstract") or "") > ABSTRACT_STORED:
            row["work"]["abstract"] = row["work"]["abstract"][:ABSTRACT_STORED].rstrip() + "…"
    turn.data = {
        "kind": "search",
        "query": {"search_text": author.full, "years_from": None},
        "author": author.full,
        "works": works,
        "summarized": 0,
        "read": 0,
        "sources": [
            {"source": s.source, "status": s.status, "detail": s.detail, "stale": s.stale}
            for s in result.sources
        ],
        "check": None,
    }
    yield sse_event("tool_data", {"data": turn.data})
    failed = [s for s in result.sources if s.status not in ("ok", "not_configured")]
    down = ", ".join(SOURCE_NAMES.get(s.source, s.source) for s in failed)
    names = ", ".join(SOURCE_NAMES.get(s.source, s.source) for s in working)
    turn.text.append(authors.answer(author, found, len(works), names, down) if working else SOURCES_DOWN)
    yield sse_event("delta", {"text": turn.text[-1]})


async def _search(
    turn: ToolTurn,
    runtime: LLMRuntime,
    connectors: dict[SourceName, HttpConnector],
    concepts: qb.ConceptSet | None,
    reader: FullTextReader | None,
    author: AuthorName | None = None,
    embedder: OllamaEmbedder | None = None,
) -> AsyncIterator[str]:
    settings = get_settings()
    if author is not None:
        async for event in _author_works(turn, connectors, author):
            yield event
        if turn.data is not None:
            return

    async def find() -> tuple[SearchQuery, qb.ConceptSet | None, Any]:
        known = concepts or await _concepts(turn, runtime)
        q = search_query(turn.question, known)
        return (
            q,
            known,
            await run_search(
                q,
                connectors,
                session_factory=get_sessionmaker(),
                ttl_hours=settings.search_cache_ttl_hours,
                overall_timeout=settings.search_timeout_seconds + 5,
            ),
        )

    task = asyncio.ensure_future(find())
    try:
        async for ping in pings_while(task):
            yield ping
        query, known, result = task.result()
    finally:
        task.cancel()
    names = concept_names(query, known)
    # Without concepts there are only the Uzbek words of the question, which say nothing about foreign works.
    ranked = rank_works(relevant_works(result.works, names) if known else result.works, names)
    ours: list[MergedWork] = []
    if known and about_uzbekistan(concept_question(turn.question, turn.route_input.history)):
        ours = best_local(ranked, names)
        ranked = ours + [m for m in ranked if m not in ours]
    keep = {m.work.source_id for m in ours}
    found = shown_works(ranked)
    kept = reader.memory if reader is not None else None
    recalled = await memory.recall(kept, names, RECALLED_WORKS, query.year_from)
    found, texts = with_recalled(found, recalled)
    works = number_works(found, texts, keep)
    turn.data = {
        "kind": "search",
        "query": {"search_text": query.text, "years_from": query.year_from},
        "works": works,
        "summarized": 0,
        "read": None,  # works whose full text was read; None while reading
        "sources": [
            {"source": s.source, "status": s.status, "detail": s.detail, "stale": s.stale}
            for s in result.sources
        ],
        "check": None,
    }
    unread = [m for m in found if m.work.source_id not in texts]
    if reader is not None:  # the texts of our works before those of faster foreign sites
        unread = [m for m in unread if m.work.source_id in keep and reader.readable(m.work)] or unread
    if reader is not None and any(reader.readable(m.work) for m in unread[:READ_CANDIDATES]):
        yield sse_event("tool_data", {"data": turn.data})  # the works are shown while their texts are read
        reading = asyncio.ensure_future(read_works(unread, names, reader, settings.fulltext_max_works))
        try:
            async for ping in pings_while(reading):
                yield ping
            texts |= reading.result()
            works = number_works(found, texts, keep)
        finally:
            reading.cancel()
    summarized = min(len(works), SUMMARY_WORKS)
    turn.data |= {
        "works": works,
        "summarized": summarized,
        "read": sum("fulltext" in w for w in works),
        "recalled": sum("remembered" in w.get("fulltext", {}) for w in works),
    }
    if kept is not None:
        await asyncio.to_thread(_read_later, found, texts)
    yield sse_event("tool_data", {"data": turn.data})
    missing = qb.databases_not_searched(turn.question)
    if missing:  # said by the program: the model must not claim that the works come from there
        turn.text.append(NOT_SEARCHED.format(names=", ".join(missing)) + "\n\n")
        yield sse_event("delta", {"text": turn.text[-1]})
    if not works:
        ok = any(s.status == "ok" for s in result.sources)
        if turn.keep_old:  # an empty search is no reason to lose the works found before
            yield _fail(turn, "nothing_found", NO_WORKS if ok else SOURCES_DOWN)
            return
        turn.text.append(NO_WORKS if ok else SOURCES_DOWN)
        yield sse_event("delta", {"text": turn.text[-1]})
        return
    note = NOTE_FOR_MODEL.format(names=", ".join(missing)) if missing else ""
    async for event in _explain(turn, runtime, embedder, SEARCH_PROMPT, note):
        yield event


async def _explain(
    turn: ToolTurn, runtime: LLMRuntime, embedder: OllamaEmbedder | None, prompt: str, note: str = ""
) -> AsyncIterator[str]:
    """The answer from the works of `turn.data`, and its check."""
    assert turn.data is not None
    works, summarized = turn.data["works"], turn.data["summarized"]
    lines = [_work_line(w) for w in works[:summarized]]
    terms = glossary(lines)
    messages = [
        Message("system", prompt),
        Message(
            "user",
            f"Savol: {turn.question}\n\n"
            + note
            + "Topilgan ishlar:\n\n"
            + "\n\n".join(lines)
            + (f"\n\nAtamalar: {terms}." if terms else ""),
        ),
    ]
    async for event in _generate(turn, runtime, _plan(turn, runtime), messages):
        yield event
    if turn.error_code is not None:
        return
    turn.text[:] = [plain_markers("".join(turn.text))]
    support = None
    if embedder is not None:
        checking = asyncio.ensure_future(
            asyncio.to_thread(_supported, "".join(turn.text), works[:summarized], embedder)
        )
        async for ping in pings_while(checking):
            yield ping
        if (done := checking.result()) is not None:
            text, support = done
            turn.text[:] = [text]  # markers moved to the right work; the page takes the text from `done`
    turn.data["check"] = qa.answer_check("".join(turn.text), summarized, [turn.question, *lines]) | {
        "support": support.as_dict() if support else None
    }


async def _from_memory(
    turn: ToolTurn,
    runtime: LLMRuntime,
    embedder: OllamaEmbedder | None,
    kept: memory.ArticleMemory,
    keys: list[str],
) -> AsyncIterator[str]:
    """An answer from articles the program has read (ADR-050); nothing is asked from the databases."""

    def show(opened: list[memory.Recalled], reading: bool) -> str:
        texts = {r.work.work.source_id: r.fulltext for r in opened if r.fulltext["passages"]}
        works = number_works([r.work for r in opened], texts)
        turn.data = {
            "kind": "search",
            "memory": True,
            "query": {"search_text": "", "years_from": None},
            "works": works,
            "summarized": len(works),
            "read": None if reading else len(texts),
            "recalled": len(texts),
            "sources": [],
            "check": None,
        }
        return sse_event("tool_data", {"data": turn.data})

    async def read_them() -> list[memory.Recalled]:
        known = await _concepts(turn, runtime)
        names = concept_names(search_query(turn.question, known), known)
        words = concept_names(search_query(turn.question, None), None)
        return await asyncio.to_thread(kept.open, keys, names, words)

    yield show(await asyncio.to_thread(kept.open, keys), reading=True)
    opening = asyncio.ensure_future(read_them())
    try:
        async for ping in pings_while(opening):
            yield ping
        yield show(opening.result(), reading=False)
    finally:
        opening.cancel()
    async for event in _explain(turn, runtime, embedder, MEMORY_PROMPT):
        yield event


_WITH_PAGE = re.compile(r"\[(\d{1,3}),\s*\d{1,4}(?:\s*[–-]\s*\d{1,4})?\s*-\s*bet\]")


def plain_markers(answer: str) -> str:
    """«[3, 54-bet]» → «[3]»: with a page the marker is not a link and its claim is not checked."""
    return _WITH_PAGE.sub(r"[\1]", answer)


def _supported(
    answer: str, works: list[dict[str, Any]], embedder: OllamaEmbedder
) -> tuple[str, Support] | None:
    """The answer with its markers compared with the works by meaning; None when that could not be done: the
    answer is not held back for it, and the page does not say it was checked."""
    sources = {
        w["n"]: [
            w["work"]["title"],
            w["work"].get("abstract") or "",
            *(p["text"] for p in (w.get("fulltext") or {}).get("passages", [])),
        ]
        for w in works
    }
    limit = embedder.query_timeout
    try:
        return check_support(answer, sources, lambda t: embedder.embed(t, timeout=limit), limit)
    except (EmbeddingError, TooSlow) as e:
        log.warning("chat search: claims not compared with the works: %s", type(e).__name__)
        return None


# --- the user's documents -------------------------------------------------------------------------


async def _documents(
    turn: ToolTurn, runtime: LLMRuntime, embedder: OllamaEmbedder | None, knowledge: bool = False
) -> AsyncIterator[str]:
    def retrieve() -> tuple[qa.Ask, list[dict[str, str]]]:
        with get_sessionmaker()() as db:
            ask = qa.prepare_ask(
                db,
                runtime,
                turn.user_id,
                turn.question,
                turn.document_ids,
                get_settings().docs_retrieval_k,
                embedder,
                knowledge,
            )
            rows = db.execute(select(Document.id, Document.title).where(Document.id.in_(turn.document_ids)))
            return ask, [{"id": str(i), "title": t} for i, t in rows]

    task = asyncio.ensure_future(asyncio.to_thread(retrieve))
    async for ping in pings_while(task):
        yield ping
    try:
        ask, documents = task.result()
    except DocumentError as e:
        yield _fail(turn, "documents_unavailable", e.detail)
        return
    hidden = turn.route_input.hidden_titles
    turn.data = {
        "kind": "documents",
        "documents": documents,
        "sources": ask.sources,
        "retrieval": ask.retrieval,
        "notes": ask.notes + ([routing.hidden_note(hidden)] if hidden else []),
        "check": None,
        "no_sources": not ask.sources,
    }
    yield sse_event("tool_data", {"data": turn.data})
    if not ask.sources:
        turn.text.append(qa.NO_MATCH)
        yield sse_event("delta", {"text": qa.NO_MATCH})
        return
    async for event in _generate(turn, runtime, _plan(turn, runtime), ask.messages):
        yield event
    if turn.error_code is None:
        turn.data["check"] = qa.answer_check("".join(turn.text), len(ask.sources), ask.contexts)


def books_about(turn: ToolTurn, embedder: OllamaEmbedder | None) -> tuple[list[uuid.UUID], str | None]:
    """Documents that speak of what was asked. When there is none, a note on the ones that may touch it and on
    confidential ones, which are never opened without being attached (ADR-049).
    The question is compared by the local embedding model, so nothing leaves this computer."""
    wanted = [*turn.document_ids, *turn.hidden_ids]
    if embedder is None or not wanted:
        return [], None
    with get_sessionmaker()() as db:
        docs = list(db.scalars(select(Document).where(Document.id.in_(wanted), Document.status == "ready")))
        try:
            near = about(db, docs, turn.question, embedder)
        except EmbeddingError as e:
            log.warning("chat: the documents were not looked into: %s", e)
            return [], None
        docs.sort(key=lambda d: -near.get(d.id, 0))
        fits = [d for d in docs if near.get(d.id, 0) >= ABOUT]
        if books := [d.id for d in fits if d.id in turn.document_ids]:
            # Under the answer only a confidential document on the same subject is named.
            turn.route_input.hidden_titles = [d.title for d in fits if d.id in turn.hidden_ids]
            return books, None
        if fits:
            return [], routing.hidden_match_note([d.title for d in fits])
        touch = [d.title for d in docs if near.get(d.id, 0) >= TOUCHES and d.id in turn.document_ids]
        return [], routing.maybe_in_note(touch) if touch else None


async def _if_answered(
    turn: ToolTurn, runtime: LLMRuntime, answer: AsyncIterator[str], by: str, silent: str
) -> AsyncIterator[str]:
    """An answer from the documents or the kept articles to a question that did not ask for them. Its words
    are held back until it is clear that it is an answer: when they only touch the subject, general knowledge
    answers and says so."""
    held: list[str] = []
    answers = False
    async for event in answer:
        if answers or not event.startswith("event: delta"):
            yield event
            continue
        held.append(event)
        text = "".join(turn.text)
        if len(text) > qa.NOT_FOUND_CHARS or qa.MARKER.search(text):
            answers = True
            for e in held:
                yield e
    if answers:
        return
    if turn.error_code is not None or not qa.is_not_found("".join(turn.text)):
        for e in held:
            yield e
        return
    turn.tool, turn.data = "chat", None
    turn.text.clear()
    yield sse_event("route", {"tool": "chat", "by": by, "note": silent})
    async for event in _generate(turn, runtime, _plan(turn, runtime), turn.messages):
        yield event


# --- official data --------------------------------------------------------------------------------


async def _data(turn: ToolTurn, runtime: LLMRuntime, route: routing.Route) -> AsyncIterator[str]:
    if route.reuse_dataset and turn.previous_dataset_id is not None:
        dataset_id = turn.previous_dataset_id
        title, indicators, notes = turn.route_input.previous_dataset or "", [], []
    else:
        task = asyncio.ensure_future(
            load_for_question(
                runtime,
                turn.user_id,
                turn.question,
                local_only=turn.local_only,
                sensitive=turn.sensitive,
                terms=route.terms,
            )
        )
        try:
            async for ping in pings_while(task):
                yield ping
            found = task.result()
        except AutoDataError as e:
            yield _fail(turn, e.code, e.detail)
            return
        finally:
            task.cancel()
        dataset_id, title, indicators, notes = found.dataset_id, found.title, found.indicators, found.notes
    turn.data = {
        "kind": "data",
        "dataset": {"id": str(dataset_id), "title": title},
        "indicators": indicators,
        "notes": notes,
    }
    yield sse_event("tool_data", {"data": turn.data})

    def prepare_analysis() -> assistant.Prepared:
        with get_sessionmaker()() as db:
            return assistant.prepare(db, turn.user_id, dataset_id, turn.question, None, None)

    try:
        prepared = await asyncio.to_thread(prepare_analysis)
    except (DatasetError, RunError) as e:
        yield _fail(turn, "dataset_unavailable", e.detail)
        return
    prepared.local_only = prepared.local_only or turn.local_only
    prepared.allow_clarify = True
    if route.reuse_dataset:  # a question about new data stands alone
        prepared.context = turn.prior
    async for chunk in assistant.stream_ask(prepared, runtime):
        kind, data = parse_event(chunk)
        if kind == "result":
            turn.run_id = data["run"]["id"]
        elif kind == "clarify":
            turn.data = clarify_data(data, dataset_id)
        elif kind == "start":
            turn.provider = {k: data.get(k) for k in ("provider", "model", "locality")}
        elif kind == "rewrite":
            turn.text.clear()  # the rewritten answer streams again from the start
        elif kind == "delta":
            turn.text.append(data.get("text", ""))
        elif kind == "done":
            turn.text, turn.done_sent = [data.get("text", "")], True
        elif kind == "error":
            turn.error_code = data.get("code") or "internal"
        yield chunk
        if kind in ("done", "error"):
            return


async def _market(turn: ToolTurn, solved: market.MarketTurn) -> AsyncIterator[str]:
    """Supply and demand: read, solved and written by the program; no model is asked."""
    text, turn.data = market.solve(solved, turn.question)
    yield sse_event("tool_data", {"data": turn.data})
    turn.text.append(text)
    yield sse_event("delta", {"text": text})


async def _practice(turn: ToolTurn, runtime: LLMRuntime, asked: practice.PracticeTurn) -> AsyncIterator[str]:
    """Problems for a class (ADR-041): made by the program for the topics it knows, otherwise written by the
    model one by one; every solution is computed. The solutions come after all the conditions."""

    def say(text: str) -> str:
        turn.text.append(text)
        return sse_event("delta", {"text": text})

    solved: list[Solved] = []
    if asked.topic:
        solved = practice.bank_problems(asked)
        yield say(practice.heading(asked, len(solved)))
        yield say("\n\n".join(conditions(s, i) for i, s in enumerate(solved, 1)) + "\n\n")
    else:
        for n in range(1, asked.count + 1):
            writing = asyncio.ensure_future(_write_problem(turn, runtime, asked, n, solved))
            try:
                async for ping in pings_while(writing):
                    yield ping
                problem = writing.result()
            except NoProviderAvailable as e:
                code, message = prompts.no_provider_message(
                    e.plan.local_only, [(x.provider, x.kind) for x in e.errors]
                )
                yield _fail(turn, code, message)
                break
            except LLMError as e:
                yield _fail(turn, "stream_interrupted", prompts.interrupted_message(e.provider, e.kind))
                break
            finally:
                writing.cancel()
            if problem is None:
                continue
            solved.append(problem)
            if len(solved) == 1:
                yield say(practice.heading(asked, 1))
            yield say(conditions(problem, len(solved)) + "\n\n")
    turn.data = practice.data(asked, solved)
    yield sse_event("tool_data", {"data": turn.data})
    if solved:
        yield say(practice.solutions(solved))
    if len(solved) < asked.count and turn.error_code is None:
        yield say(("\n\n" if solved else "") + practice.missing(asked.count, len(solved)))


async def _write_problem(
    turn: ToolTurn, runtime: LLMRuntime, asked: practice.PracticeTurn, n: int, solved: list[Solved]
) -> Solved | None:
    titles = [s.problem.title for s in solved] + asked.used
    wrong: tuple[str, str] | None = None
    for _ in range(practice.TRIES):
        answer = await complete(
            runtime,
            practice.messages(asked, n, titles, wrong),
            local_only=turn.local_only,
            sensitive_detected=turn.sensitive,
            max_output_tokens=practice.MAX_TOKENS,
        )
        turn.provider = {"provider": answer.provider, "model": answer.model, "locality": answer.locality}
        turn.route_reason = answer.route_reason
        for key in turn.tokens:
            turn.tokens[key] = (turn.tokens[key] or 0) + (getattr(answer, key) or 0)
        try:
            return practice.read(answer.text, solved)
        except ProblemError as e:
            log.info("practice problem %d refused: %s", n, e)
            wrong = (answer.text[:4000], str(e))
    return None


async def _fixed(turn: ToolTurn, answer: str) -> AsyncIterator[str]:
    turn.text.append(answer)
    yield sse_event("delta", {"text": answer})


# --- the stream -----------------------------------------------------------------------------------


async def stream(
    turn: ToolTurn,
    runtime: LLMRuntime,
    connectors: dict[SourceName, HttpConnector],
    embedder: OllamaEmbedder | None,
    reader: FullTextReader | None = None,
) -> AsyncIterator[str]:
    yield sse_event(
        "turn",
        {
            "user_message_id": turn.user_message_id,
            "conversation": turn.conversation,
            "privacy_findings": turn.findings,
        },
    )
    routing_task = asyncio.ensure_future(routing.choose(turn.route_input, runtime))
    try:
        async for ping in pings_while(routing_task):
            yield ping
        route = routing_task.result()
        articles: list[str] = []
        if route.tool == "chat" and route.by in ("ai", "fallback"):
            looking = asyncio.ensure_future(asyncio.to_thread(books_about, turn, embedder))
            async for ping in pings_while(looking):
                yield ping
            books, note = looking.result()
            if books:
                turn.document_ids = books
                route = routing.Route("documents", "books")
            else:
                route.note = note
                kept = reader.memory if reader is not None else None
                remembering = asyncio.ensure_future(
                    asyncio.to_thread(memory.about, kept, turn.question, embedder, ABOUT, KEPT_WORKS)
                )
                async for ping in pings_while(remembering):
                    yield ping
                if articles := remembering.result():
                    route = routing.Route("search", "articles", note=note)
        turn.tool = route.tool
        yield sse_event("route", {"tool": route.tool, "by": route.by, "note": route.note})
        if route.answer:
            steps = _fixed(turn, route.answer)
        elif route.market is not None:
            steps = _market(turn, route.market)
        elif route.exercises is not None:
            steps = _practice(turn, runtime, route.exercises)
        elif articles:
            found = _from_memory(turn, runtime, embedder, reader.memory, articles)
            steps = _if_answered(turn, runtime, found, "articles", ARTICLES_SILENT)
        elif route.tool == "search":
            steps = _search(turn, runtime, connectors, route.concepts, reader, route.author, embedder)
        elif route.by == "books":
            found = _documents(turn, runtime, embedder, knowledge=True)
            steps = _if_answered(turn, runtime, found, "books", BOOKS_SILENT)
        elif route.tool == "documents":
            steps = _documents(turn, runtime, embedder)
        elif route.tool == "data":
            steps = _data(turn, runtime, route)
        else:
            steps = _generate(turn, runtime, _plan(turn, runtime), turn.messages)
        async for event in steps:
            yield event
        if turn.error_code is None:
            _save(turn, "complete")
            if not turn.done_sent:
                yield sse_event(
                    "done",
                    {
                        "text": "".join(turn.text),
                        "check": (turn.data or {}).get("check"),
                        "latency_ms": turn.latency_ms(),
                        **turn.tokens,
                    },
                )
        else:
            _save(turn, "partial" if turn.text or turn.run_id else "error")
    except Exception:
        log.exception("chat tool turn: unexpected error")
        yield _fail(turn, "internal", "Ichki xatolik yuz berdi.")
        _save(turn, "partial" if turn.text or turn.run_id else "error")
    finally:
        routing_task.cancel()
        if not turn.saved:  # the client went away mid-answer: keep what was generated
            turn.error_code = turn.error_code or "client_disconnected"
            _save(turn, "partial")
    yield sse_event("saved", {"message_id": turn.message_id, "run_id": turn.run_id})
