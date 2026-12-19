"""Report endpoints (login required): build a DOCX from stored runs and saved works (ADR-014)."""

import re
from datetime import UTC, datetime
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser
from app.db.session import get_session
from app.reports.service import ReportError, build_report
from app.reports.spec import ReportSpec

router = APIRouter(prefix="/api/reports", tags=["reports"])
SessionDep = Annotated[Session, Depends(get_session)]
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def filename_for(title: str) -> str:
    stem = re.sub(r"[^\w\- ]+", "", title, flags=re.UNICODE).strip().replace(" ", "_")[:80] or "hisobot"
    return f"{stem}_{datetime.now(UTC):%Y-%m-%d}.docx"


@router.post("/docx", response_model=None)
def report_docx(spec: ReportSpec, user: CurrentUser, db: SessionDep) -> Any:
    try:
        content = build_report(db, user.id, spec)
    except ReportError as e:
        return JSONResponse({"detail": e.detail}, status_code=e.status)
    name = filename_for(spec.title)
    ascii_name = name.encode("ascii", "ignore").decode() or "hisobot.docx"
    return Response(
        content,
        media_type=DOCX_MIME,
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        },
    )
