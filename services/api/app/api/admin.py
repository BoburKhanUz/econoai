"""User management for the `admin` role (P1 roles). Every endpoint requires an admin session.

An admin cannot deactivate or demote themself, so the platform cannot be left without an admin by mistake.
Deactivating a user ends all of their sessions at once; their data is kept (deletion stays a CLI action).
"""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth.deps import AdminUser
from app.db.models import User, UserSession
from app.db.session import get_session

router = APIRouter(prefix="/api/admin", tags=["admin"])
SessionDep = Annotated[Session, Depends(get_session)]


class UserPatch(BaseModel):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None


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
