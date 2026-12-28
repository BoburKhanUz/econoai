"""User management for the `admin` role (P1 roles). Every endpoint requires an admin session.

An admin cannot deactivate or demote themself, so the platform cannot be left without an admin by mistake.
Deactivating a user ends all of their sessions at once; their data is kept (deletion stays a CLI action).

Creating a user and resetting a password work like the CLI (`create-user`, `set-password`). Without a
password in the request a strong temporary one is generated and returned ONCE in the response
(`temporary_password`); it is not stored in clear, not logged and never shown again. A reset lifts a lockout
and ends all of the user's sessions; when admins reset their own password, only their current session is
kept (they are not logged out mid-action, any other device is).

Every change to an account is written to `admin_audit_log` (who, what, whom, when; never a password).
The panel's read-only views — overview counts, per-user activity, background jobs, the audit log — only
count and list: they never return a user's content (questions, files, answers).
"""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.deps import AdminUser
from app.core.config import get_settings
from app.db.models import AdminAuditEntry, User, UserSession
from app.db.session import get_session

router = APIRouter(prefix="/api/admin", tags=["admin"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
# Days in the activity chart are counted in the users' time zone (the faculty is in Uzbekistan).
ACTIVITY_TZ = "Asia/Tashkent"
ACTIVITY_DAYS = 14
JOB_ERROR_CHARS = 500


def _audit(db: Session, admin: User, action: str, target: User, **detail: Any) -> None:
    """Adds an audit entry to the current transaction (the caller commits)."""
    db.add(
        AdminAuditEntry(
            actor_id=admin.id,
            actor_email=admin.email,
            action=action,
            target_id=target.id,
            target_email=target.email,
            detail=detail,
        )
    )


class UserPatch(BaseModel):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None


class UserCreate(BaseModel):
    email: str = Field(max_length=254)
    full_name: str = Field(default="", max_length=200)
    role: Literal["user", "admin"] = "user"
    # None: generate a temporary password and return it once.
    password: str | None = Field(default=None, max_length=service.MAX_PASSWORD)


class PasswordReset(BaseModel):
    password: str | None = Field(default=None, max_length=service.MAX_PASSWORD)


def _auth_error(e: service.AuthError) -> JSONResponse:
    return JSONResponse({"detail": e.message, "code": e.code}, status_code=e.status)


def _iso(v: datetime | None) -> str | None:
    return v.isoformat() if v else None


def admin_user_out(u: User, sessions: int) -> dict[str, Any]:
    now = datetime.now(UTC)
    return {
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role,
        "is_active": u.is_active,
        "locked": bool(u.locked_until and u.locked_until > now),
        "active_sessions": sessions,
        "created_at": _iso(u.created_at),
        "last_login_at": _iso(u.last_login_at),
    }


def _session_counts(db: Session) -> dict[int, int]:
    rows = db.execute(
        select(UserSession.user_id, func.count())
        .where(UserSession.expires_at > datetime.now(UTC))
        .group_by(UserSession.user_id)
    )
    return {uid: n for uid, n in rows}


@router.get("/users")
def list_users(admin: AdminUser, db: SessionDep) -> list[dict[str, Any]]:
    counts = _session_counts(db)
    users = db.scalars(select(User).order_by(User.created_at, User.id)).all()
    return [admin_user_out(u, counts.get(u.id, 0)) for u in users]


@router.patch("/users/{user_id}", response_model=None)
def update_user(user_id: int, body: UserPatch, admin: AdminUser, db: SessionDep) -> Any:
    user = db.get(User, user_id)
    if user is None:
        return JSONResponse({"detail": "Foydalanuvchi topilmadi."}, status_code=404)
    if user.id == admin.id and (body.is_active is False or body.role == "user"):
        return JSONResponse(
            {"detail": "O‘zingizni o‘chira yoki oddiy foydalanuvchiga aylantira olmaysiz."}, status_code=409
        )
    if body.role is not None and body.role != user.role:
        _audit(db, admin, "role_changed", user, old=user.role, new=body.role)
        user.role = body.role
    if body.is_active is not None:
        if body.is_active != user.is_active:
            _audit(db, admin, "activated" if body.is_active else "deactivated", user)
        user.is_active = body.is_active
        if not body.is_active:
            db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()
    db.refresh(user)
    return admin_user_out(user, _session_counts(db).get(user.id, 0))


@router.post("/users", status_code=201, response_model=None)
def create_user(body: UserCreate, admin: AdminUser, db: SessionDep) -> Any:
    temporary = service.generate_temporary_password() if body.password is None else None
    password = temporary if temporary is not None else (body.password or "")
    try:
        user = service.create_user(db, body.email, password, body.full_name, body.role)
    except service.AuthError as e:
        return _auth_error(e)
    _audit(db, admin, "user_created", user, role=user.role, temporary_password=temporary is not None)
    db.commit()
    return {"user": admin_user_out(user, 0), "temporary_password": temporary}


@router.post("/users/{user_id}/password", response_model=None)
def reset_password(
    user_id: int, body: PasswordReset, request: Request, admin: AdminUser, db: SessionDep
) -> Any:
    user = db.get(User, user_id)
    if user is None:
        return JSONResponse({"detail": "Foydalanuvchi topilmadi."}, status_code=404)
    temporary = service.generate_temporary_password() if body.password is None else None
    password = temporary if temporary is not None else (body.password or "")
    # Admins resetting their own password keep the session they are using (the others end).
    keep = request.cookies.get(get_settings().auth_cookie_name) if user.id == admin.id else None
    try:
        service.set_password(db, user, password, keep_token=keep)
    except service.AuthError as e:
        db.rollback()
        return _auth_error(e)
    _audit(
        db, admin, "password_reset", user, temporary_password=temporary is not None, own=user.id == admin.id
    )
    db.commit()
    db.refresh(user)
    row = admin_user_out(user, _session_counts(db).get(user.id, 0))
    return {"user": row, "temporary_password": temporary}


def _rows(db: Session, sql: str, **params: Any) -> list[dict[str, Any]]:
    return [dict(r) for r in db.execute(text(sql), params).mappings()]


def _by(db: Session, sql: str) -> dict[str, int]:
    return {str(k): int(v) for k, v in db.execute(text(sql)).all()}


@router.get("/overview")
def overview(admin: AdminUser, db: SessionDep) -> dict[str, Any]:
    """Counts for the panel's first tab, and activity per day for the last ACTIVITY_DAYS days."""
    users = _rows(
        db,
        "SELECT count(*) AS total, count(*) FILTER (WHERE is_active) AS active, "
        "count(*) FILTER (WHERE role = 'admin') AS admins, "
        "count(*) FILTER (WHERE last_login_at >= now() - interval '7 days') AS logged_in_7d FROM users",
    )[0]
    sessions = _rows(
        db,
        "SELECT count(*) AS sessions, count(DISTINCT user_id) AS users FROM user_sessions "
        "WHERE expires_at > now()",
    )[0]
    content = _rows(
        db,
        "SELECT (SELECT count(*) FROM datasets) AS datasets, "
        "(SELECT count(*) FROM analysis_runs) AS analysis_runs, "
        "(SELECT count(*) FROM analysis_runs WHERE created_at >= now() - interval '7 days') "
        "AS analysis_runs_7d, "
        "(SELECT count(*) FROM conversations) AS conversations, "
        "(SELECT count(*) FROM messages WHERE role = 'user') AS questions, "
        "(SELECT count(*) FROM messages WHERE role = 'assistant' AND status = 'error') AS answer_errors, "
        "(SELECT count(*) FROM saved_works) AS saved_works",
    )[0]
    activity = _rows(
        db,
        """
        WITH days AS (
          SELECT generate_series(
            (now() AT TIME ZONE :tz)::date - (:n - 1), (now() AT TIME ZONE :tz)::date, interval '1 day'
          )::date AS day
        ),
        events AS (
          SELECT 'analysis' AS kind, created_at FROM analysis_runs
          UNION ALL SELECT 'chat', created_at FROM messages WHERE role = 'user'
          UNION ALL SELECT 'documents', created_at FROM documents
          UNION ALL SELECT 'datasets', created_at FROM datasets
          UNION ALL SELECT 'research', created_at FROM research_runs
        )
        SELECT d.day,
          count(e.kind) FILTER (WHERE e.kind = 'analysis') AS analysis,
          count(e.kind) FILTER (WHERE e.kind = 'chat') AS chat,
          count(e.kind) FILTER (WHERE e.kind = 'documents') AS documents,
          count(e.kind) FILTER (WHERE e.kind = 'datasets') AS datasets,
          count(e.kind) FILTER (WHERE e.kind = 'research') AS research
        FROM days d LEFT JOIN events e ON (e.created_at AT TIME ZONE :tz)::date = d.day
        GROUP BY d.day ORDER BY d.day
        """,
        tz=ACTIVITY_TZ,
        n=ACTIVITY_DAYS,
    )
    return {
        "users": users,
        "sessions": sessions,
        "content": content,
        "documents": _by(db, "SELECT status, count(*) FROM documents GROUP BY status"),
        "research_runs": _by(db, "SELECT status, count(*) FROM research_runs GROUP BY status"),
        "jobs": _by(db, "SELECT status, count(*) FROM jobs GROUP BY status"),
        "activity": [{**a, "day": a["day"].isoformat()} for a in activity],
        "activity_time_zone": ACTIVITY_TZ,
    }


@router.get("/usage")
def usage(admin: AdminUser, db: SessionDep) -> list[dict[str, Any]]:
    """Per-user counts (no content): what each account has made and when it was last active."""
    rows = _rows(
        db,
        """
        SELECT u.id, u.email, u.full_name, u.role, u.is_active, u.last_login_at,
          (SELECT count(*) FROM datasets x WHERE x.user_id = u.id) AS datasets,
          (SELECT count(*) FROM documents x WHERE x.user_id = u.id) AS documents,
          (SELECT count(*) FROM analysis_runs x WHERE x.user_id = u.id) AS analysis_runs,
          (SELECT count(*) FROM conversations x WHERE x.user_id = u.id) AS conversations,
          (SELECT count(*) FROM messages m JOIN conversations c ON c.id = m.conversation_id
             WHERE c.user_id = u.id AND m.role = 'user') AS questions,
          (SELECT count(*) FROM saved_works x WHERE x.user_id = u.id) AS saved_works,
          (SELECT count(*) FROM research_runs x WHERE x.user_id = u.id) AS research_runs,
          GREATEST(
            u.last_login_at,
            (SELECT max(created_at) FROM datasets x WHERE x.user_id = u.id),
            (SELECT max(created_at) FROM documents x WHERE x.user_id = u.id),
            (SELECT max(created_at) FROM analysis_runs x WHERE x.user_id = u.id),
            (SELECT max(updated_at) FROM conversations x WHERE x.user_id = u.id),
            (SELECT max(created_at) FROM research_runs x WHERE x.user_id = u.id)
          ) AS last_activity_at
        FROM users u ORDER BY last_activity_at DESC NULLS LAST, u.id
        """,
    )
    return [
        {**r, "last_login_at": _iso(r["last_login_at"]), "last_activity_at": _iso(r["last_activity_at"])}
        for r in rows
    ]


@router.get("/jobs")
def jobs(
    admin: AdminUser,
    db: SessionDep,
    status: Literal["queued", "running", "succeeded", "failed"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict[str, Any]]:
    """Latest background jobs, newest first, with the error text (cut to JOB_ERROR_CHARS) and the owner's
    email where the job belongs to a document or a deep research run. Payloads are not returned."""
    rows = _rows(
        db,
        """
        SELECT j.id, j.type, j.status, j.attempts, j.max_attempts, left(j.error, :chars) AS error,
          j.created_at, j.updated_at, coalesce(du.email, ru.email) AS owner_email
        FROM jobs j
        LEFT JOIN documents d ON j.type = 'parse_document' AND d.id::text = j.payload->>'document_id'
        LEFT JOIN users du ON du.id = d.user_id
        LEFT JOIN research_runs r ON j.type = 'deep_research' AND r.id::text = j.payload->>'run_id'
        LEFT JOIN users ru ON ru.id = r.user_id
        WHERE CAST(:status AS text) IS NULL OR j.status = :status
        ORDER BY j.id DESC LIMIT :limit
        """,
        chars=JOB_ERROR_CHARS,
        status=status,
        limit=limit,
    )
    return [{**r, "created_at": _iso(r["created_at"]), "updated_at": _iso(r["updated_at"])} for r in rows]


@router.get("/audit")
def audit_log(
    admin: AdminUser, db: SessionDep, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[dict[str, Any]]:
    """What admins did to accounts, newest first."""
    entries = db.scalars(select(AdminAuditEntry).order_by(AdminAuditEntry.id.desc()).limit(limit)).all()
    return [
        {
            "id": e.id,
            "actor_email": e.actor_email,
            "action": e.action,
            "target_email": e.target_email,
            "detail": e.detail,
            "created_at": _iso(e.created_at),
        }
        for e in entries
    ]
