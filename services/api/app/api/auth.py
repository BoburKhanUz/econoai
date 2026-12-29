"""Auth endpoints. The session token lives only in an httpOnly cookie (never in JSON or localStorage)."""

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.deps import CurrentUser
from app.auth.throttle import AttemptLimiter, UnknownEmailLockout
from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import get_session

router = APIRouter(prefix="/api/auth", tags=["auth"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=service.MAX_PASSWORD)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=service.MAX_PASSWORD)
    new_password: str = Field(max_length=service.MAX_PASSWORD)


class ProfileIn(BaseModel):
    """Only the name: a body with an email, a role or anything else is refused, not silently ignored."""

    model_config = ConfigDict(extra="forbid")
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class RegisterIn(LoginIn):
    full_name: str = Field(default="", max_length=200)
    invite_code: str = Field(max_length=200)


# Wrong invitation codes allowed per window, for everyone together: behind the web proxy every request
# comes from the same address, so a per-client limit could be dodged. Users can still be created by CLI.
INVITE_KEY = "invite"
INVITE_ATTEMPTS, INVITE_WINDOW_SECONDS = 10, 15 * 60


def unknown_lockout(request: Request) -> UnknownEmailLockout:
    state = request.app.state
    if not hasattr(state, "unknown_email_lockout"):
        state.unknown_email_lockout = UnknownEmailLockout()
    return state.unknown_email_lockout


def invite_limiter(request: Request) -> AttemptLimiter:
    state = request.app.state
    if not hasattr(state, "invite_limiter"):
        state.invite_limiter = AttemptLimiter(INVITE_ATTEMPTS, INVITE_WINDOW_SECONDS)
    return state.invite_limiter


def user_out(user: User) -> dict[str, Any]:
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role}


def _error(e: service.AuthError) -> JSONResponse:
    return JSONResponse({"detail": e.message, "code": e.code}, status_code=e.status)


def _set_cookie(resp: Response, settings: Settings, token: str) -> None:
    resp.set_cookie(
        settings.auth_cookie_name,
        token,
        max_age=settings.auth_session_days * 86400,
        path="/",
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
    )


@router.get("/config")
def auth_config() -> dict[str, bool]:
    return {"registration_open": bool(get_settings().auth_registration_code.get_secret_value())}


@router.post("/register", status_code=201, response_model=None)
def register(body: RegisterIn, request: Request, response: Response, db: SessionDep) -> Any:
    settings = get_settings()
    code = settings.auth_registration_code.get_secret_value()
    if not code:
        return JSONResponse(
            {
                "detail": "Ro‘yxatdan o‘tish yopiq. Administratorga murojaat qiling.",
                "code": "registration_closed",
            },
            status_code=403,
        )
    limiter = invite_limiter(request)
    if wait := limiter.retry_after(INVITE_KEY):
        return JSONResponse(
            {
                "detail": f"Juda ko‘p noto‘g‘ri urinish. {int(wait // 60) + 1} daqiqadan keyin "
                "qayta urinib ko‘ring.",
                "code": "too_many_attempts",
            },
            status_code=429,
            headers={"Retry-After": str(int(wait) + 1)},
        )
    if not hmac.compare_digest(body.invite_code.encode(), code.encode()):
        limiter.record(INVITE_KEY)
        return JSONResponse({"detail": "Taklif kodi noto‘g‘ri.", "code": "invalid_invite"}, status_code=403)
    try:
        user = service.create_user(db, body.email, body.password, body.full_name)
    except service.AuthError as e:
        return _error(e)
    _set_cookie(
        response, settings, service.create_session(db, settings, user, request.headers.get("user-agent", ""))
    )
    return user_out(user)


@router.post("/login", response_model=None)
def login(body: LoginIn, request: Request, response: Response, db: SessionDep) -> Any:
    settings = get_settings()
    try:
        user = service.authenticate(db, settings, body.email, body.password, unknown_lockout(request))
    except service.AuthError as e:
        return _error(e)
    _set_cookie(
        response, settings, service.create_session(db, settings, user, request.headers.get("user-agent", ""))
    )
    return user_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: SessionDep) -> None:
    settings = get_settings()
    service.revoke_session(db, request.cookies.get(settings.auth_cookie_name))
    response.delete_cookie(
        settings.auth_cookie_name, path="/", httponly=True, secure=settings.auth_cookie_secure, samesite="lax"
    )


@router.get("/me")
def me(user: CurrentUser) -> dict[str, Any]:
    return user_out(user)


@router.patch("/me")
def update_me(body: ProfileIn, user: CurrentUser, db: SessionDep) -> dict[str, Any]:
    """The user's own display name; empty means "no name" (the interface then shows the email)."""
    service.set_full_name(db, user, body.full_name)
    return user_out(user)


@router.post("/password", response_model=None)
def change_password(body: PasswordChangeIn, request: Request, user: CurrentUser, db: SessionDep) -> Any:
    """Self-service password change. Wrong current passwords count towards the login lockout (403, then 429);
    this session stays open, the user's other sessions end (e.g. a forgotten browser elsewhere)."""
    settings = get_settings()
    try:
        ended = service.change_password(
            db,
            settings,
            user,
            body.current_password,
            body.new_password,
            request.cookies.get(settings.auth_cookie_name),
        )
    except service.AuthError as e:
        return _error(e)
    return {"ended_sessions": ended}
