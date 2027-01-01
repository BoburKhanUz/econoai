"""Word report of a chat conversation (ADR-031): question by question, from what is stored.

Tables, charts and data sources come from the stored analysis runs, found works from the stored search
answer.
No model is called and no text is rewritten: the report shows the answers as they were given, with their
checks.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat.service import ChatError, get_owned, list_messages, plain_title
from app.db.models import AnalysisRun, ChatMessage
from app.documents.qa import article_label
from app.references.styles import Style
from app.reports import labels as L
from app.reports.service import MAX_RUN_SECTIONS, ReportError
from app.reports.spec import MAX_SECTIONS, AnswerSection, ConversationReport, RunSection

MAX_HEADING = 300


def _heading(question: str) -> str:
    q = " ".join(question.split())
    return q if len(q) <= MAX_HEADING else q[: MAX_HEADING - 1].rstrip() + "…"


def _excerpt(n: int, s: dict[str, Any]) -> str:
    name = L.ANSWER_DELETED_DOC if s.get("deleted") else f"«{s['document_title']}»"
    if label := article_label(s.get("article")):
        name = f"{label} // {name}"
    return ", ".join(x for x in (f"[{n}] {name}", s.get("page_label")) if x)


def _answer(question: str, m: ChatMessage) -> AnswerSection | None:
    data = m.tool_data or {}
    kind = data.get("kind")
    works = data.get("works") or [] if kind == "search" else []
    if not m.content.strip() and not works:
        return None
    label = L.ANSWER_LABELS.get(m.tool or "chat", L.ANSWER_LABELS["chat"])
    sources = data.get("sources") or [] if kind == "documents" else []
    return AnswerSection(
        heading=_heading(question),
        text=m.content,
        label=label,
        check=data.get("check") if kind in ("search", "documents") else None,
        works=[{"n": w["n"], "work": w["work"]} for w in works],
        excerpts=[_excerpt(s.get("n") or i, s) for i, s in enumerate(sources, 1)],
        model={"provider": m.provider, "model": m.model, "locality": m.locality} if m.provider else None,
    )


def conversation_report(
    db: Session,
    user_id: int,
    conversation_id: uuid.UUID,
    style: Style = "apa",
    message_id: int | None = None,
) -> ConversationReport:
    """The whole conversation, or with `message_id` one answer and its question."""
    try:
        conv = get_owned(db, user_id, conversation_id)
    except ChatError as e:
        raise ReportError(e.status, e.detail) from e
    messages = list_messages(db, conv.id)
    title = conv.title
    if message_id is not None:
        at = next((i for i, m in enumerate(messages) if m.id == message_id and m.role == "assistant"), None)
        if at is None:
            raise ReportError(404, "Javob topilmadi.")
        messages = messages[max(at - 1, 0) : at + 1]
        title = messages[0].content if messages[0].role == "user" else title
    title = plain_title(title)
    computed = set(
        db.scalars(
            select(AnalysisRun.id)
            .join(ChatMessage, ChatMessage.analysis_run_id == AnalysisRun.id)
            .where(ChatMessage.conversation_id == conv.id, AnalysisRun.result.is_not(None))
        )
    )
    sections: list[RunSection | AnswerSection] = []
    question: ChatMessage | None = None
    for m in messages:
        if m.role == "user":
            question = m
            continue
        data = m.tool_data or {}
        # a question back to the user is not an answer
        if question is None or data.get("kind") == "clarify" or data.get("status") == "ask":
            continue
        if m.analysis_run_id in computed:
            sections.append(RunSection(run_id=m.analysis_run_id, heading=_heading(question.content)))
        elif m.status == "complete":
            answer = _answer(question.content, m)
            if answer and question.dataset_id is not None:
                answer.label = L.ANSWER_LABELS["data"]
            if answer:
                sections.append(answer)
        question = None
    if not sections:
        if message_id is not None:
            raise ReportError(422, "Bu javob tugallanmagan, uni Word fayliga yozib bo‘lmaydi.")
        raise ReportError(422, "Suhbatda hisobotga qo‘shiladigan tugallangan javob yo‘q.")
    runs = sum(isinstance(s, RunSection) for s in sections)
    if len(sections) > MAX_SECTIONS or runs > MAX_RUN_SECTIONS:
        raise ReportError(
            422,
            f"Suhbat bitta hisobot uchun juda uzun (ko‘pi bilan {MAX_SECTIONS} ta javob, shundan "
            f"{MAX_RUN_SECTIONS} ta tahlil). Kerakli tahlillarni «Hisobotlar» sahifasida tanlang.",
        )
    return ConversationReport(title=_heading(title) or L.CONVERSATION_TITLE, style=style, sections=sections)
