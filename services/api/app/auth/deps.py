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
