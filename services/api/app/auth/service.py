"""Email/password authentication with argon2id hashes and server-side sessions (ADR-009)."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.throttle import UnknownEmailLockout
from app.core.config import Settings
from app.db.models import User, UserSession

_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters
# Verified against when the email is unknown, so response time does not reveal which emails exist.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
MIN_PASSWORD, MAX_PASSWORD = 8, 256
# Temporary passwords set by an admin: no look-alike characters (0/O, 1/l/I), 16 random characters
# (about 92 bits) in groups of four, so they can be read out or typed without mistakes.
_TEMP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"


class AuthError(Exception):
    """`code` is stable for clients; `message` is the Uzbek text shown to the user."""

    def __init__(self, code: str, message: str, status: int):
        self.code, self.message, self.status = code, message, status
        super().__init__(code)


def normalize_email(email: str) -> str:
    e = email.strip().lower()
    if len(e) > 254 or not EMAIL_RE.match(e):
        raise AuthError("invalid_email", "Email manzili noto‘g‘ri.", 422)
    return e


def check_password_policy(password: str) -> None:
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AuthError("weak_password", f"Parol kamida {MIN_PASSWORD} belgidan iborat bo‘lishi kerak.", 422)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_temporary_password() -> str:
    """A strong one-time password for an admin to hand over; it is never stored or logged in clear."""
    chars = "".join(secrets.choice(_TEMP_ALPHABET) for _ in range(16))
    return "-".join(chars[i : i + 4] for i in range(0, 16, 4))


def create_user(db: Session, email: str, password: str, full_name: str = "", role: str = "user") -> User:
    check_password_policy(password)
    user = User(
        email=normalize_email(email),
        password_hash=_hasher.hash(password),
        full_name=full_name.strip()[:200],
        role=role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise AuthError("email_taken", "Bu email bilan foydalanuvchi allaqachon mavjud.", 409) from e
    return user


def _locked(seconds_left: float) -> AuthError:
    minutes = max(1, int(seconds_left // 60) + 1)
    return AuthError(
        "locked",
        f"Juda ko‘p muvaffaqiyatsiz urinish. {minutes} daqiqadan keyin qayta urinib ko‘ring.",
        429,
    )


def authenticate(
    db: Session,
    settings: Settings,
    email: str,
    password: str,
    unknown_lockout: UnknownEmailLockout | None = None,
) -> User:
    """`unknown_lockout` locks unknown emails like real accounts, so the lockout reply does not
    reveal which emails exist (app.auth.throttle)."""
    invalid = AuthError("invalid_credentials", "Email yoki parol noto‘g‘ri.", 401)
    try:
        email = normalize_email(email)
    except AuthError:
        raise invalid from None
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    now = datetime.now(UTC)
    if user is None:
        db.rollback()
        if unknown_lockout is not None and (left := unknown_lockout.locked_for(email)):
            raise _locked(left)
        _verify(_DUMMY_HASH, password)
        if unknown_lockout is not None:
            unknown_lockout.record_failure(
                email, settings.auth_max_failed_logins, settings.auth_lockout_minutes * 60
            )
        raise invalid
    if user.locked_until and user.locked_until > now:
        db.rollback()
        raise _locked((user.locked_until - now).total_seconds())
    if not _verify(user.password_hash, password) or not user.is_active:
        user.failed_logins += 1
        if user.failed_logins >= settings.auth_max_failed_logins:
            user.locked_until = now + timedelta(minutes=settings.auth_lockout_minutes)
            user.failed_logins = 0
        db.commit()
        raise invalid
    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = _hasher.hash(password)
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    db.commit()
    return user


def _verify(stored: str, password: str) -> bool:
    try:
        return _hasher.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def set_full_name(db: Session, user: User, full_name: str) -> None:
    """One line of printable text: line breaks become spaces, control characters (NUL too) are dropped."""
    one_line = " ".join(full_name.split())
    user.full_name = "".join(c for c in one_line if c.isprintable()).strip()[:200]
    db.commit()


def set_password(db: Session, user: User, password: str, keep_token: str | None = None) -> int:
    """New password (policy-checked); lifts a lockout and ends the user's sessions, except the one whose
    raw token is `keep_token` (the caller's own session). Returns the number of unexpired sessions ended."""
    check_password_policy(password)
    user.password_hash = _hasher.hash(password)
    user.failed_logins, user.locked_until = 0, None
    stmt = delete(UserSession).where(UserSession.user_id == user.id)
    if keep_token:
        stmt = stmt.where(UserSession.token_hash != hash_token(keep_token))
    now = datetime.now(UTC)
    ended = sum(1 for exp in db.scalars(stmt.returning(UserSession.expires_at)) if exp > now)
    db.commit()
    return ended


def change_password(
    db: Session, settings: Settings, user: User, current: str, new: str, keep_token: str | None
) -> int:
    """Self-service change: the current password must be right. Wrong guesses count towards the same
    lockout as the login form (users.failed_logins/locked_until), so a stolen session cannot be used to
    brute-force the password. The caller's session is kept; the user's other sessions end."""
    locked_row = select(User).where(User.id == user.id).with_for_update()
    user = db.scalar(locked_row.execution_options(populate_existing=True)) or user
    now = datetime.now(UTC)
    if user.locked_until and user.locked_until > now:
        db.rollback()
        raise _locked((user.locked_until - now).total_seconds())
    if not _verify(user.password_hash, current):
        user.failed_logins += 1
        if user.failed_logins >= settings.auth_max_failed_logins:
            user.locked_until = now + timedelta(minutes=settings.auth_lockout_minutes)
            user.failed_logins = 0
        db.commit()
        raise AuthError("wrong_password", "Hozirgi parol noto‘g‘ri.", 403)
    if new == current:
        db.rollback()
        raise AuthError("same_password", "Yangi parol joriy paroldan farq qilishi kerak.", 422)
    try:
        check_password_policy(new)
    except AuthError:
        db.rollback()
        raise
    return set_password(db, user, new, keep_token)


def create_session(db: Session, settings: Settings, user: User, user_agent: str = "") -> str:
    """Returns the raw token for the cookie; only its hash is stored."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at < now))
    db.add(
        UserSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=now + timedelta(days=settings.auth_session_days),
            user_agent=user_agent[:300],
        )
    )
    db.commit()
    return token


def resolve_session(db: Session, token: str | None) -> User | None:
    if not token or len(token) > 128:
        return None
    row = db.execute(
        select(User, UserSession.expires_at)
        .join(UserSession, UserSession.user_id == User.id)
        .where(UserSession.token_hash == hash_token(token))
    ).one_or_none()
    if row is None:
        return None
    user, expires_at = row
    if expires_at <= datetime.now(UTC) or not user.is_active:
        return None
    return user


def revoke_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
        db.commit()
