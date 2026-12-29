"""Report endpoints (login required): build a DOCX from stored runs and saved works (ADR-014)."""

import re
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser
from app.db.session import get_session
from app.references.styles import Style
from app.reports.conversation import conversation_report
from app.reports.service import ReportError, build_report
from app.reports.spec import ReportSpec

router = APIRouter(prefix="/api/reports", tags=["reports"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class ConversationReportIn(BaseModel):
    style: Style = "apa"
    message_id: int | None = Field(default=None, description="only this answer, with its question")


def filename_for(title: str) -> str:
    stem = re.sub(r"[^\w\- ]+", "", title, flags=re.UNICODE).strip().replace(" ", "_")[:80] or "hisobot"
    return f"{stem}_{datetime.now(UTC):%Y-%m-%d}.docx"


@router.post("/docx", response_model=None)
def report_docx(spec: ReportSpec, user: CurrentUser, db: SessionDep) -> Any:
    try:
        content = build_report(db, user.id, spec)
    except ReportError as e:
        return JSONResponse({"detail": e.detail}, status_code=e.status)
    return _docx_response(content, spec.title)


@router.post("/conversations/{conversation_id}", response_model=None)
def conversation_docx(
    conversation_id: uuid.UUID, body: ConversationReportIn, user: CurrentUser, db: SessionDep
) -> Any:
    """The conversation, or one answer of it, as a Word file: stored answers, tables, charts, sources."""
    try:
        spec = conversation_report(db, user.id, conversation_id, body.style, body.message_id)
        content = build_report(db, user.id, spec)
    except ReportError as e:
        return JSONResponse({"detail": e.detail}, status_code=e.status)
    return _docx_response(content, spec.title)


def _docx_response(content: bytes, title: str) -> Response:
    name = filename_for(title)
    ascii_name = name.encode("ascii", "ignore").decode() or "hisobot.docx"
    return Response(
        content,
        media_type=DOCX_MIME,
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        },
    )
