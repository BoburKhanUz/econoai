"""Chat endpoints (all require login). Messages are streamed with SSE."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.documents import EmbedderDep
from app.api.search import ConnectorsDep, FullTextDep
from app.auth.deps import CurrentUser
from app.chat import analysis_turn, service, tool_turn
from app.chat.service import ChatError
from app.chat.sse import SSE_HEADERS
from app.db.models import Conversation
from app.db.session import get_session
from app.llm.runtime import LLMRuntime, get_llm_runtime

router = APIRouter(prefix="/api/chat", tags=["chat"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
RuntimeDep = Annotated[LLMRuntime, Depends(get_llm_runtime)]


REPLACE = (
    "answer the conversation's last question again: the new answer takes the place of the old one once it is "
    "complete; 409 when `content` or the files are not those of the last question"
)


class ConversationIn(BaseModel):
    title: str = Field(default="", max_length=200)
    local_only: bool = False


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    local_only: bool | None = None


class MessageIn(BaseModel):
    content: str = Field(max_length=100_000)


class AnalyzeIn(BaseModel):
    dataset_id: uuid.UUID
    question: str = Field(max_length=2000)
    # as in /api/analysis/ask: the user picks the tool, no planning by the model
    tool: str | None = None
    params: dict[str, Any] | None = None
    replace: bool = Field(default=False, description=REPLACE)


class TurnIn(BaseModel):
    content: str = Field(max_length=100_000)
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=10)
    tool: tool_turn.ToolName | None = Field(default=None, description="the user's choice; absent = automatic")
    replace: bool = Field(default=False, description=REPLACE)


def _err(e: ChatError) -> JSONResponse:
    return JSONResponse({"detail": e.detail}, status_code=e.status)


@router.get("/conversations")
def list_conversations(user: CurrentUser, db: SessionDep) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(200)
    )
    return [service.conversation_out(c) for c in rows]


@router.post("/conversations", status_code=201)
def create_conversation(body: ConversationIn, user: CurrentUser, db: SessionDep) -> dict[str, Any]:
    conv = Conversation(
        user_id=user.id,
        title=body.title.strip(),
        local_only=body.local_only,
        local_only_reason="user" if body.local_only else None,
    )
    db.add(conv)
    db.commit()
    return service.conversation_out(conv)


@router.get("/conversations/{conversation_id}", response_model=None)
def get_conversation(conversation_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    try:
        conv = service.get_owned(db, user.id, conversation_id)
    except ChatError as e:
        return _err(e)
    return {
        **service.conversation_out(conv),
        "messages": service.messages_out(db, service.list_messages(db, conv.id)),
    }


@router.patch("/conversations/{conversation_id}", response_model=None)
def update_conversation(
    conversation_id: uuid.UUID, body: ConversationPatch, user: CurrentUser, db: SessionDep
) -> Any:
    try:
        conv = service.get_owned(db, user.id, conversation_id)
    except ChatError as e:
        return _err(e)
    if body.local_only is False and conv.local_only:
        return JSONResponse(
            {"detail": "Maxfiy suhbatni oddiy suhbatga qaytarib bo‘lmaydi. Yangi suhbat oching."},
            status_code=409,
        )
    if body.local_only and not conv.local_only:
        conv.local_only, conv.local_only_reason = True, "user"
    if body.title is not None:
        conv.title = body.title.strip()
    conv.updated_at = datetime.now(UTC)
    db.commit()
    return service.conversation_out(conv)


@router.delete("/conversations/{conversation_id}", status_code=204, response_model=None)
def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    try:
        service.get_owned(db, user.id, conversation_id)
    except ChatError as e:
        return _err(e)
    db.execute(delete(Conversation).where(Conversation.id == conversation_id))
    db.commit()
    return None


@router.post("/conversations/{conversation_id}/messages", response_model=None)
def send_message(
    conversation_id: uuid.UUID, body: MessageIn, user: CurrentUser, db: SessionDep, runtime: RuntimeDep
) -> Any:
    try:
        turn = service.prepare_turn(db, runtime, user.id, conversation_id, body.content)
    except ChatError as e:
        return _err(e)
    return StreamingResponse(
        service.stream_turn(turn, runtime), media_type="text/event-stream", headers=SSE_HEADERS
    )


@router.post("/conversations/{conversation_id}/analyze", response_model=None)
def analyze_in_conversation(
    conversation_id: uuid.UUID, body: AnalyzeIn, user: CurrentUser, db: SessionDep, runtime: RuntimeDep
) -> Any:
    """Analysis turn inside the conversation (SSE): the AI plans a tool on the attached dataset, the code
    computes it, the AI interprets the stored result and its numbers are checked; both messages are saved."""
    try:
        turn = analysis_turn.prepare(
            db, user.id, conversation_id, body.dataset_id, body.question, body.tool, body.params, body.replace
        )
    except ChatError as e:
        return _err(e)
    return StreamingResponse(
        analysis_turn.stream(turn, runtime), media_type="text/event-stream", headers=SSE_HEADERS
    )


@router.post("/conversations/{conversation_id}/turn", response_model=None)
def turn_in_conversation(
    conversation_id: uuid.UUID,
    body: TurnIn,
    user: CurrentUser,
    db: SessionDep,
    runtime: RuntimeDep,
    connectors: ConnectorsDep,
    reader: FullTextDep,
    embedder: EmbedderDep,
) -> Any:
    """A message the AI answers with the tool it picks (SSE): plain chat, academic search, the user's
    documents or official statistics with a computed analysis. What the answer cites is stored with it."""
    try:
        turn = tool_turn.prepare(
            db, runtime, user.id, conversation_id, body.content, body.document_ids, body.tool, body.replace
        )
    except ChatError as e:
        return _err(e)
    return StreamingResponse(
        tool_turn.stream(turn, runtime, connectors, embedder, reader),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
