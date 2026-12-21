from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth.service import resolve_session
from app.core.config import get_settings
from app.db.models import User
from app.db.session import get_session


def current_user(request: Request, db: Annotated[Session, Depends(get_session)]) -> User:
    user = resolve_session(db, request.cookies.get(get_settings().auth_cookie_name))
    if user is None:
        raise HTTPException(status_code=401, detail="Tizimga kiring.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def optional_user(request: Request, db: Annotated[Session, Depends(get_session)]) -> User | None:
    """For public endpoints that show more to a signed-in user."""
    return resolve_session(db, request.cookies.get(get_settings().auth_cookie_name))


OptionalUser = Annotated[User | None, Depends(optional_user)]


def admin_user(user: CurrentUser) -> User:
    """Role check (P1 roles): only `admin` may manage users."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Bu amal faqat administrator uchun.")
    return user


AdminUser = Annotated[User, Depends(admin_user)]
