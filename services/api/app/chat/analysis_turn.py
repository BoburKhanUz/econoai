"""Analysis turn inside a chat conversation (chat-first UI).

The user attaches one of their datasets to a message. The analysis assistant runs unchanged
(`app.analysis.assistant.stream_ask`: the LLM picks a tool, the code computes, the LLM interprets, the numbers
are checked — rules 10 and 11); this module only persists the turn in the conversation:
- the user message keeps the question and the dataset id;
- the assistant message keeps the final (checked) interpretation and the run id, so the table and the chart
  come from the stored run, never from the model's text.

Privacy: a local-only conversation keeps the analysis local, and a confidential dataset or a question with
personal data makes the conversation local-only for good (its history now holds that data).
"""

import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import assistant
from app.analysis.runs import RunError
from app.chat.service import (
    ChatError,
    conversation_out,
    earlier,
    get_owned,
    last_question,
    make_title,
    store_answer,
)
from app.chat.sse import sse_event
from app.datasets.service import DatasetError
from app.db.models import ChatMessage
from app.db.session import get_sessionmaker
from app.llm.privacy import detect_sensitive
from app.llm.runtime import LLMRuntime

log = logging.getLogger("econoai.chat")


@dataclass
class AnalysisTurn:
    conversation_id: uuid.UUID
    user_message_id: int
    prepared: assistant.Prepared
    conversation: dict[str, Any]
    # filled while streaming
    run_id: int | None = None
    replace: bool = False  # the question was asked before: the new answer takes the place of the old one
    clarify: dict[str, Any] | None = None  # the assistant asked back: stored as tool_data (ADR-030)
    text: list[str] = field(default_factory=list)
    final: str | None = None
    error_code: str | None = None
    provider: dict[str, Any] | None = None
    saved: bool = False


def prepare(
    db: Session,
    user_id: int,
    conversation_id: uuid.UUID,
    dataset_id: uuid.UUID,
    question: str,
    tool: str | None = None,
    params: dict[str, Any] | None = None,
    replace: bool = False,
) -> AnalysisTurn:
    question = question.strip()
    if not question:
        raise ChatError(422, "Savolni yozing.")
    conv = get_owned(db, user_id, conversation_id)
    asked = last_question(db, conv.id, question, dataset_id=dataset_id) if replace else None
    prior = prior_analyses(db, conv.id, before=asked.id if asked else None)
    try:
        p = assistant.prepare(db, user_id, dataset_id, question, tool, params)
    except (DatasetError, RunError) as e:
        raise ChatError(e.status, e.detail) from e
    p.context, p.allow_clarify = prior, True
    if conv.local_only:
        p.local_only = True
    elif p.local_only:
        conv.local_only, conv.local_only_reason = True, "sensitive_data"
    if not conv.title:
        conv.title = make_title(question)
    conv.updated_at = datetime.now(UTC)
    msg = asked or ChatMessage(
        conversation_id=conv.id,
        role="user",
        content=question,
        dataset_id=p.dataset_id,
        privacy_flags=[f.kind for f in detect_sensitive(question)],
    )
    db.add(msg)
    db.commit()
    return AnalysisTurn(
        conversation_id=conv.id,
        user_message_id=msg.id,
        prepared=p,
        conversation=conversation_out(conv),
        replace=replace,
    )


def prior_analyses(
    db: Session, conversation_id: uuid.UUID, before: int | None = None
) -> list[assistant.PriorTurn]:
    rows = db.scalars(
        select(ChatMessage)
        .where(earlier(before), ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.id)
    )
    return assistant.prior_turns(db, rows.all())


def clarify_data(event: dict[str, Any], dataset_id: uuid.UUID) -> dict[str, Any]:
    """`tool_data` of a clarifying question; the dataset is the one the answer will be about."""
    return {
        "kind": "clarify",
        "question": event["question"],
        "options": event["options"],
        "dataset_id": str(dataset_id),
    }


def parse_event(chunk: str) -> tuple[str | None, dict[str, Any]]:
    kind, data = None, ""
    for line in chunk.split("\n"):
        if line.startswith("event: "):
            kind = line[7:]
        elif line.startswith("data: "):
            data += line[6:]
    return kind, (json.loads(data) if data else {})


def _save(turn: AnalysisTurn, status: str, latency_ms: int | None) -> int | None:
    if turn.saved:
        return None
    turn.saved = True
    content = turn.final if turn.final is not None else "".join(turn.text)
    prov = turn.provider or {}
    with get_sessionmaker()() as db:
        return store_answer(
            db,
            turn.conversation_id,
            replaces_answer_to=turn.user_message_id if turn.replace else None,
            content=content,
            status=status,
            provider=prov.get("provider"),
            model=prov.get("model"),
            locality=prov.get("locality"),
            latency_ms=latency_ms,
            error_code=turn.error_code,
            analysis_run_id=turn.run_id,
            tool_data=turn.clarify,
        )


async def stream(turn: AnalysisTurn, runtime: LLMRuntime) -> AsyncIterator[str]:
    """The assistant's events unchanged, after a `turn` event; `saved` follows `done` or `error`."""
    started = time.monotonic()
    yield sse_event("turn", {"user_message_id": turn.user_message_id, "conversation": turn.conversation})
    try:
        async for chunk in assistant.stream_ask(turn.prepared, runtime):
            kind, data = parse_event(chunk)
            if kind == "result":
                turn.run_id = data["run"]["id"]
            elif kind == "clarify":
                turn.clarify = clarify_data(data, turn.prepared.dataset_id)
            elif kind == "start":
                turn.provider = data
            elif kind == "rewrite":
                turn.text.clear()  # the rewritten answer streams again from the start
            elif kind == "delta":
                turn.text.append(data.get("text", ""))
            yield chunk
            if kind == "done":
                turn.final = data.get("text", "")
                mid = _save(turn, "complete", int((time.monotonic() - started) * 1000))
                yield sse_event("saved", {"message_id": mid, "run_id": turn.run_id})
                return
            if kind == "error":
                turn.error_code = data.get("code")
                status = "partial" if turn.run_id is not None else "error"
                mid = _save(turn, status, None)
                yield sse_event("saved", {"message_id": mid, "run_id": turn.run_id})
                return
    except Exception:
        log.exception("chat analysis turn: unexpected error")
        turn.error_code = turn.error_code or "internal"
        mid = _save(turn, "error" if turn.run_id is None else "partial", None)
        yield sse_event("error", {"code": "internal", "message": "Ichki xatolik yuz berdi."})
        yield sse_event("saved", {"message_id": mid, "run_id": turn.run_id})
    finally:
        if not turn.saved:  # the client went away mid-stream
            turn.error_code = turn.error_code or "client_disconnected"
            _save(turn, "partial", None)
