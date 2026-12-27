"""Chat turn: persist the user message, route privately, stream the answer as SSE, persist the answer.

DB writes inside the stream are short synchronous statements on a session owned by the stream
(the request-scoped session is not used after the response starts).
"""

import asyncio
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat import prompts
from app.chat.sse import SSE_PING, sse_event
from app.db.models import ChatMessage, Conversation
from app.db.session import get_sessionmaker
from app.llm.privacy import detect_sensitive
from app.llm.router import NoProviderAvailable, RoutePlan, Started, plan_route, stream_routed
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, LLMError, LLMProvider, Message

log = logging.getLogger("econoai.chat")
KEEPALIVE_SECONDS = 15.0
HISTORY_WORKS = 8
_END = object()


class ChatError(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail
        super().__init__(detail)


# --- conversations ------------------------------------------------------------------------------


def get_owned(db: Session, user_id: int, conversation_id: uuid.UUID) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user_id:
        raise ChatError(404, "Suhbat topilmadi.")
    return conv


def conversation_out(c: Conversation) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "title": c.title,
        "local_only": c.local_only,
        "local_only_reason": c.local_only_reason,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }


def message_out(m: ChatMessage) -> dict[str, Any]:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "status": m.status,
        "provider": m.provider,
        "model": m.model,
        "locality": m.locality,
        "route_reason": m.route_reason,
        "input_tokens": m.input_tokens,
        "output_tokens": m.output_tokens,
        "latency_ms": m.latency_ms,
        "error_code": m.error_code,
        "privacy_flags": m.privacy_flags,
        "analysis_run_id": m.analysis_run_id,
        "dataset_id": str(m.dataset_id) if m.dataset_id else None,
        "tool": m.tool,
        "tool_data": m.tool_data if m.role == "assistant" else None,
        "created_at": m.created_at,
    }


def messages_out(db: Session, messages: list[ChatMessage]) -> list[dict[str, Any]]:
    """Messages with what a turn shows: the attached dataset or documents (titles) and the computed run."""
    from app.analysis.runs import run_out
    from app.db.models import AnalysisRun, Dataset, Document

    run_ids = {m.analysis_run_id for m in messages if m.analysis_run_id}
    ds_ids = {m.dataset_id for m in messages if m.dataset_id}
    runs = (
        {r.id: r for r in db.scalars(select(AnalysisRun).where(AnalysisRun.id.in_(run_ids)))}
        if run_ids
        else {}
    )
    titles = (
        dict(db.execute(select(Dataset.id, Dataset.title).where(Dataset.id.in_(ds_ids))).all())
        if ds_ids
        else {}
    )
    doc_ids = {uuid.UUID(i) for m in messages for i in attached_document_ids(m)}
    doc_titles = (
        {
            str(i): t
            for i, t in db.execute(select(Document.id, Document.title).where(Document.id.in_(doc_ids)))
        }
        if doc_ids
        else {}
    )
    out = []
    for m in messages:
        row = message_out(m)
        docs = [{"id": i, "title": doc_titles[i]} for i in attached_document_ids(m) if i in doc_titles]
        row["documents"] = docs or None
        run = runs.get(m.analysis_run_id) if m.analysis_run_id else None
        row["analysis_run"] = run_out(run) if run is not None else None
        row["dataset"] = (
            {"id": str(m.dataset_id), "title": titles[m.dataset_id]} if m.dataset_id in titles else None
        )
        out.append(row)
    return out


def attached_document_ids(m: ChatMessage) -> list[str]:
    return list((m.tool_data or {}).get("document_ids") or []) if m.role == "user" else []


def list_messages(db: Session, conversation_id: uuid.UUID) -> list[ChatMessage]:
    return list(
        db.scalars(
            select(ChatMessage).where(ChatMessage.conversation_id == conversation_id).order_by(ChatMessage.id)
        )
    )


def history_for_model(db: Session, conversation_id: uuid.UUID, limit: int) -> list[Message]:
    rows = db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.status == "complete",
            ChatMessage.content != "",
        )
        .order_by(ChatMessage.id.desc())
        .limit(limit)
    ).all()
    return [Message(m.role, _model_text(m)) for m in reversed(rows)]  # type: ignore[arg-type]


def _model_text(m: ChatMessage) -> str:
    """A search answer with its numbered works, so «2-maqola haqida ayt» can be understood later."""
    works = (m.tool_data or {}).get("works") if m.tool == "search" else None
    if not works:
        return m.content
    lines = [
        f"[{w['n']}] {w['work']['title']} ({w['work'].get('year') or 'yil ko‘rsatilmagan'})" for w in works
    ]
    return m.content + "\n\nTopilgan ishlar:\n" + "\n".join(lines[:HISTORY_WORKS])


def make_title(text: str) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    return t if len(t) <= 60 else t[:59].rstrip() + "…"


# --- one chat turn --------------------------------------------------------------------------------


@dataclass
class Turn:
    conversation_id: uuid.UUID
    user_message_id: int
    messages: list[Message]
    plan: RoutePlan
    findings: list[str]
    conversation: dict[str, Any]
    # filled while streaming
    provider: LLMProvider | None = None
    text: list[str] = field(default_factory=list)
    input_tokens: int | None = None
    output_tokens: int | None = None
    saved: bool = False


def prepare_turn(
    db: Session, runtime: LLMRuntime, user_id: int, conversation_id: uuid.UUID, content: str
) -> Turn:
    settings = runtime.settings
    content = content.strip()
    if not content:
        raise ChatError(422, "Xabar bo‘sh bo‘lmasligi kerak.")
    if len(content) > settings.chat_max_message_chars:
        raise ChatError(422, f"Xabar juda uzun (ko‘pi bilan {settings.chat_max_message_chars} belgi).")
    conv = get_owned(db, user_id, conversation_id)
    findings = detect_sensitive(content)
    if findings and not conv.local_only:
        # Sticky: the history now holds sensitive data, so the whole conversation stays local.
        conv.local_only, conv.local_only_reason = True, "sensitive_data"
    if not conv.title:
        conv.title = make_title(content)
    conv.updated_at = datetime.now(UTC)
    msg = ChatMessage(
        conversation_id=conv.id, role="user", content=content, privacy_flags=[f.kind for f in findings]
    )
    db.add(msg)
    db.commit()
    plan = plan_route(
        runtime.providers,
        settings,
        runtime.book,
        conversation_local_only=conv.local_only,
        sensitive_detected=bool(findings),
    )
    history = history_for_model(db, conv.id, settings.chat_history_messages)
    return Turn(
        conversation_id=conv.id,
        user_message_id=msg.id,
        messages=[Message("system", prompts.SYSTEM_PROMPT), *history],
        plan=plan,
        findings=[f.label_uz for f in findings],
        conversation=conversation_out(conv),
    )


def _save_assistant(turn: Turn, status: str, error_code: str | None, latency_ms: int | None) -> int | None:
    if turn.saved:
        return None
    turn.saved = True
    p = turn.provider
    with get_sessionmaker()() as db:
        m = ChatMessage(
            conversation_id=turn.conversation_id,
            role="assistant",
            content="".join(turn.text),
            status=status,
            provider=p.name if p else None,
            model=p.model if p else None,
            locality=p.locality if p else None,
            route_reason=turn.plan.reason,
            input_tokens=turn.input_tokens,
            output_tokens=turn.output_tokens,
            latency_ms=latency_ms,
            error_code=error_code,
        )
        db.add(m)
        conv = db.get(Conversation, turn.conversation_id)
        if conv is not None:
            conv.updated_at = datetime.now(UTC)
        db.commit()
        return m.id


async def stream_turn(turn: Turn, runtime: LLMRuntime) -> AsyncIterator[str]:
    started_at = time.monotonic()
    yield sse_event(
        "meta",
        {
            "user_message_id": turn.user_message_id,
            "conversation": turn.conversation,
            "route_reason": turn.plan.reason,
            "local_only": turn.plan.local_only,
            "privacy_findings": turn.findings,
        },
    )
    queue: asyncio.Queue[Any] = asyncio.Queue()

    async def produce() -> None:
        try:
            async for item in stream_routed(turn.plan, turn.messages, runtime.params(), runtime.book):
                queue.put_nowait(item)
        except Exception as e:  # noqa: BLE001 - forwarded to the consumer, which reports it
            queue.put_nowait(e)
            return
        queue.put_nowait(_END)

    task = asyncio.create_task(produce())
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=KEEPALIVE_SECONDS)
            except TimeoutError:
                yield SSE_PING  # keeps proxies from closing the connection while a local model loads
                continue
            if item is _END:
                break
            if isinstance(item, Started):
                turn.provider = item.provider
                yield sse_event(
                    "start",
                    {
                        "provider": item.provider.name,
                        "model": item.provider.model,
                        "locality": item.provider.locality,
                        "skipped": [{"provider": e.provider, "kind": e.kind} for e in item.skipped],
                    },
                )
            elif isinstance(item, ChatChunk):
                if item.input_tokens is not None:
                    turn.input_tokens = item.input_tokens
                if item.output_tokens is not None:
                    turn.output_tokens = item.output_tokens
                if item.text:
                    turn.text.append(item.text)
                    yield sse_event("delta", {"text": item.text})
            elif isinstance(item, NoProviderAvailable):
                code, message = prompts.no_provider_message(
                    item.plan.local_only, [(e.provider, e.kind) for e in item.errors]
                )
                log.warning("chat: %s (%s)", code, item)
                mid = _save_assistant(turn, "error", code, None)
                yield sse_event("error", {"code": code, "message": message, "message_id": mid})
                return
            elif isinstance(item, LLMError):
                log.warning("chat: stream interrupted: %s", item)
                latency = int((time.monotonic() - started_at) * 1000)
                mid = _save_assistant(turn, "partial", "stream_interrupted", latency)
                yield sse_event(
                    "error",
                    {
                        "code": "stream_interrupted",
                        "message": prompts.interrupted_message(item.provider, item.kind),
                        "message_id": mid,
                    },
                )
                return
            else:
                log.exception("chat: unexpected error", exc_info=item)
                mid = _save_assistant(turn, "error", "internal", None)
                yield sse_event(
                    "error", {"code": "internal", "message": "Ichki xatolik yuz berdi.", "message_id": mid}
                )
                return
        latency = int((time.monotonic() - started_at) * 1000)
        mid = _save_assistant(turn, "complete", None, latency)
        yield sse_event(
            "done",
            {
                "message_id": mid,
                "input_tokens": turn.input_tokens,
                "output_tokens": turn.output_tokens,
                "latency_ms": latency,
            },
        )
    finally:
        task.cancel()
        if not turn.saved:  # client went away mid-answer: keep what was generated
            _save_assistant(
                turn, "partial", "client_disconnected", int((time.monotonic() - started_at) * 1000)
            )
