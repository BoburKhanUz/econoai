"""User management for the `admin` role (P1 roles). Every endpoint requires an admin session.

An admin cannot deactivate or demote themself, so the platform cannot be left without an admin by mistake.
Deactivating a user ends all of their sessions at once; their data is kept (deletion stays a CLI action).

Creating a user and resetting a password work like the CLI (`create-user`, `set-password`). Without a
password in the request a strong temporary one is generated and returned ONCE in the response
(`temporary_password`); it is not stored in clear, not logged and never shown again. A reset lifts a lockout
and ends all of the user's sessions; when admins reset their own password, only their current session is
kept (they are not logged out mid-action, any other device is).
"""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.deps import AdminUser
from app.core.config import get_settings
from app.db.models import User, UserSession
from app.db.session import get_session

router = APIRouter(prefix="/api/admin", tags=["admin"])
SessionDep = Annotated[Session, Depends(get_session)]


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
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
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
    db.refresh(user)
    row = admin_user_out(user, _session_counts(db).get(user.id, 0))
    return {"user": row, "temporary_password": temporary}
