"""A chat turn in which the AI picks the tool (ADR-028): plain chat, academic search or the user's documents.

The tools are the existing ones (`connectors.service.run_search`, `documents.qa`); this module routes, streams
and stores. What an answer cites is stored next to it (`messages.tool_data`), so a reopened conversation shows
the same works and excerpts. Works come only from the real APIs with their provenance (rule 6); the summary
may use only the numbered abstracts it was given; its [n] markers and numbers are checked in code
(rules 10, 11).

Privacy: a question with personal data or a confidential document makes the conversation local-only for good,
and a local-only conversation never sends search words to outside databases.

Events: turn, route, tool_data, start, delta, done | error, saved (always last).
"""

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat import prompts, routing
from app.chat.service import ChatError, conversation_out, get_owned, history_for_model, make_title
from app.chat.sse import sse_event
from app.connectors.base import HttpConnector
from app.connectors.service import MergedWork, run_search
from app.connectors.types import SearchQuery, SourceName
from app.core.config import get_settings
from app.db.models import ChatMessage, Conversation, Document
from app.db.session import get_sessionmaker
from app.documents import qa
from app.documents.embeddings import OllamaEmbedder
from app.documents.service import DocumentError
from app.llm.complete import complete
from app.llm.privacy import detect_sensitive
from app.llm.relay import pings_while, relay
from app.llm.router import NoProviderAvailable, RoutePlan, Started, plan_route
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, LLMError, Message
from app.search import query_builder as qb

log = logging.getLogger("econoai.chat")
ToolName = Literal["chat", "search", "documents"]
SEARCH_LIMIT = 10  # works asked from each source
MAX_WORKS = 20  # works kept in the answer
SUMMARY_WORKS = 6  # works whose abstracts the model reads
ABSTRACT_FOR_MODEL, ABSTRACT_STORED = 900, 1500

SEARCH_PROMPT = """Siz ilmiy qidiruv natijalarini tushuntirasiz. Sizga foydalanuvchi savoli va topilgan
ishlarning raqamlangan ro‘yxati (sarlavha va annotatsiya) beriladi.

Qoidalar:
1. Faqat berilgan sarlavha va annotatsiyalardan foydalaning; o‘zingizdan fakt, raqam yoki muallif qo‘shmang.
2. Har bir da’vodan keyin manba raqamini kvadrat qavsda yozing: [1] yoki [2, 3].
3. Avval savolga 1–2 gapda qisqa javob bering, keyin 2–4 ta bandda ishlar nimani ko‘rsatishini yozing.
4. Savolga aloqasi yo‘q ishlarni tilga olmang. Hech biri mos kelmasa, buni ochiq ayting va qidiruvni qanday
   aniqlashtirish mumkinligini taklif qiling.
5. O‘zbek tilida (lotin yozuvida), sodda va qisqa yozing. Manbalar ro‘yxatini yozmang: uni dastur
   ko‘rsatadi."""

NO_WORKS = (
    "Ilmiy bazalarda bu so‘rov bo‘yicha ish topilmadi. "
    "Savolni qisqaroq yoki boshqa atamalar bilan yozib ko‘ring."
)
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
) -> ToolTurn:
    settings = runtime.settings
    content = content.strip()
    if not content:
        raise ChatError(422, "Xabar bo‘sh bo‘lmasligi kerak.")
    if len(content) > settings.chat_max_message_chars:
        raise ChatError(422, f"Xabar juda uzun (ko‘pi bilan {settings.chat_max_message_chars} belgi).")
    conv = get_owned(db, user_id, conversation_id)
    ready = list(
        db.scalars(
            select(Document)
            .where(Document.user_id == user_id, Document.status == "ready")
            .order_by(Document.created_at.desc())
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
    if tool == "documents" and not readable:
        raise ChatError(409, qa.NO_DOCS)
    if local_only and not conv.local_only:
        conv.local_only, conv.local_only_reason = True, "sensitive_data"
    if not conv.title:
        conv.title = make_title(content)
    conv.updated_at = datetime.now(UTC)
    history = history_for_model(db, conv.id, settings.chat_history_messages)
    msg = ChatMessage(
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
            history=history,
        ),
        messages=[Message("system", prompts.SYSTEM_PROMPT), *history, Message("user", content)],
        findings=[f.label_uz for f in findings],
        document_ids=[d.id for d in readable],
    )


def _save(turn: ToolTurn, status: str) -> None:
    if turn.saved:
        return
    turn.saved = True
    prov = turn.provider or {}
    with get_sessionmaker()() as db:
        conv = db.get(Conversation, turn.conversation_id)
        if conv is None:  # deleted while the answer was streaming
            return
        m = ChatMessage(
            conversation_id=turn.conversation_id,
            role="assistant",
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
            **turn.tokens,
        )
        db.add(m)
        conv.updated_at = datetime.now(UTC)
        db.commit()
        turn.message_id = m.id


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


async def _concepts(turn: ToolTurn, runtime: LLMRuntime) -> qb.ConceptSet | None:
    asked = [m.content for m in turn.route_input.history if m.role == "user"][-1:]
    question = f"{turn.question} (oldingi savol: {asked[0][:300]})" if asked else turn.question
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
        text = qb.clean_term(question)
    return SearchQuery(text=text[:300], year_from=year, limit=SEARCH_LIMIT)


def number_works(works: list[MergedWork]) -> list[dict[str, Any]]:
    """Numbered works for the answer; those with an abstract come first: only they can be summarized."""
    ordered = sorted(works, key=lambda m: not (m.work.abstract or "").strip())[:MAX_WORKS]
    out = []
    for n, m in enumerate(ordered, 1):
        row = m.model_dump(mode="json")
        abstract = row["work"].get("abstract")
        if abstract and len(abstract) > ABSTRACT_STORED:
            row["work"]["abstract"] = abstract[:ABSTRACT_STORED].rstrip() + "…"
        out.append({"n": n, **row})
    return out


def _work_line(row: dict[str, Any]) -> str:
    w = row["work"]
    abstract = (w.get("abstract") or "").strip()
    if len(abstract) > ABSTRACT_FOR_MODEL:
        abstract = abstract[:ABSTRACT_FOR_MODEL].rsplit(" ", 1)[0] + " …"
    return f"[{row['n']}] {w['title']} ({w.get('year') or 'yil yo‘q'})\nAnnotatsiya: {abstract or '(yo‘q)'}"


async def _search(
    turn: ToolTurn,
    runtime: LLMRuntime,
    connectors: dict[SourceName, HttpConnector],
    concepts: qb.ConceptSet | None,
) -> AsyncIterator[str]:
    async def find() -> tuple[SearchQuery, Any]:
        settings = get_settings()
        q = search_query(turn.question, concepts or await _concepts(turn, runtime))
        return q, await run_search(
            q,
            connectors,
            session_factory=get_sessionmaker(),
            ttl_hours=settings.search_cache_ttl_hours,
            overall_timeout=settings.search_timeout_seconds + 5,
        )

    task = asyncio.ensure_future(find())
    try:
        async for ping in pings_while(task):
            yield ping
        query, result = task.result()
    finally:
        task.cancel()
    works = number_works(result.works)
    summarized = min(len(works), SUMMARY_WORKS)
    turn.data = {
        "kind": "search",
        "query": {"search_text": query.text, "years_from": query.year_from},
        "works": works,
        "summarized": summarized,
        "sources": [
            {"source": s.source, "status": s.status, "detail": s.detail, "stale": s.stale}
            for s in result.sources
        ],
        "check": None,
    }
    yield sse_event("tool_data", {"data": turn.data})
    if not works:
        ok = any(s.status == "ok" for s in result.sources)
        turn.text.append(NO_WORKS if ok else SOURCES_DOWN)
        yield sse_event("delta", {"text": turn.text[-1]})
        return
    lines = [_work_line(w) for w in works[:summarized]]
    messages = [
        Message("system", SEARCH_PROMPT),
        Message("user", f"Savol: {turn.question}\n\nTopilgan ishlar:\n\n" + "\n\n".join(lines)),
    ]
    async for event in _generate(turn, runtime, _plan(turn, runtime), messages):
        yield event
    if turn.error_code is None:
        turn.data["check"] = qa.answer_check("".join(turn.text), summarized, [turn.question, *lines])


# --- the user's documents -------------------------------------------------------------------------


async def _documents(
    turn: ToolTurn, runtime: LLMRuntime, embedder: OllamaEmbedder | None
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
    turn.data = {
        "kind": "documents",
        "documents": documents,
        "sources": ask.sources,
        "retrieval": ask.retrieval,
        "notes": ask.notes,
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


# --- the stream -----------------------------------------------------------------------------------


async def stream(
    turn: ToolTurn,
    runtime: LLMRuntime,
    connectors: dict[SourceName, HttpConnector],
    embedder: OllamaEmbedder | None,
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
        turn.tool = route.tool
        yield sse_event("route", {"tool": route.tool, "by": route.by, "note": route.note})
        if route.tool == "search":
            steps = _search(turn, runtime, connectors, route.concepts)
        elif route.tool == "documents":
            steps = _documents(turn, runtime, embedder)
        else:
            steps = _generate(turn, runtime, _plan(turn, runtime), turn.messages)
        async for event in steps:
            yield event
        if turn.error_code is None:
            _save(turn, "complete")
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
            _save(turn, "partial" if turn.text else "error")
    except Exception:
        log.exception("chat tool turn: unexpected error")
        yield _fail(turn, "internal", "Ichki xatolik yuz berdi.")
        _save(turn, "partial" if turn.text else "error")
    finally:
        routing_task.cancel()
        if not turn.saved:  # the client went away mid-answer: keep what was generated
            turn.error_code = turn.error_code or "client_disconnected"
            _save(turn, "partial")
    yield sse_event("saved", {"message_id": turn.message_id, "run_id": None})
