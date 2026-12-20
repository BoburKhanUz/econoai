"""Admin CLI. Usage (inside the api container):

    python -m app.cli create-user --email user@example.uz --name "Ism Familiya" [--admin] [--password-stdin]
    python -m app.cli delete-user --email user@example.uz      (also deletes the user's conversations)
    python -m app.cli set-role --email user@example.uz --role admin|user
    python -m app.cli set-password --email user@example.uz [--password-stdin]
        (new password; also lifts a lockout and ends all of the user's sessions)

Without --password-stdin the password is asked interactively (not echoed).
"""

import argparse
import getpass
import sys

from sqlalchemy import delete, select, update

from app.auth.service import AuthError, check_password_policy, create_user, hash_password, normalize_email
from app.db.models import User, UserSession
from app.db.session import get_sessionmaker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    cu = sub.add_parser("create-user", help="foydalanuvchi yaratish")
    cu.add_argument("--email", required=True)
    cu.add_argument("--name", default="")
    cu.add_argument("--admin", action="store_true")
    cu.add_argument("--password-stdin", action="store_true", help="parolni stdin dan o‘qish")
    du = sub.add_parser("delete-user", help="foydalanuvchini o‘chirish")
    du.add_argument("--email", required=True)
    sr = sub.add_parser("set-role", help="foydalanuvchi rolini o‘zgartirish")
    sr.add_argument("--email", required=True)
    sr.add_argument("--role", required=True, choices=["user", "admin"])
    sp = sub.add_parser("set-password", help="yangi parol (bloklash va sessiyalar bekor qilinadi)")
    sp.add_argument("--email", required=True)
    sp.add_argument("--password-stdin", action="store_true", help="parolni stdin dan o‘qish")
    args = parser.parse_args(argv)

    if args.cmd == "delete-user":
        return _delete_user(args.email)
    if args.cmd == "set-role":
        return _set_role(args.email, args.role)

    password = _read_password(args.password_stdin)
    if password is None:
        return 2
    if args.cmd == "set-password":
        return _set_password(args.email, password)
    with get_sessionmaker()() as db:
        try:
            user = create_user(db, args.email, password, args.name, role="admin" if args.admin else "user")
        except AuthError as e:
            print(e.message, file=sys.stderr)
            return 1
    print(f"Foydalanuvchi yaratildi: {user.email} (id={user.id}, rol={user.role})")
    return 0


def _read_password(from_stdin: bool) -> str | None:
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    password = getpass.getpass("Parol: ")
    if password != getpass.getpass("Parolni takrorlang: "):
        print("Parollar mos emas.", file=sys.stderr)
        return None
    return password


def _set_password(email: str, password: str) -> int:
    try:
        email = normalize_email(email)
        check_password_policy(password)
    except AuthError as e:
        print(e.message, file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            print(f"Foydalanuvchi topilmadi: {email}", file=sys.stderr)
            return 1
        user.password_hash = hash_password(password)
        user.failed_logins, user.locked_until = 0, None
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
        db.commit()
    print(f"Parol o‘zgartirildi: {email} (barcha sessiyalar yopildi)")
    return 0


def _set_role(email: str, role: str) -> int:
    try:
        email = normalize_email(email)
    except AuthError as e:
        print(e.message, file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        changed = db.execute(update(User).where(User.email == email).values(role=role)).rowcount
        db.commit()
    if not changed:
        print(f"Foydalanuvchi topilmadi: {email}", file=sys.stderr)
        return 1
    print(f"Rol o‘zgartirildi: {email} → {role}")
    return 0


def _delete_user(email: str) -> int:
    try:
        email = normalize_email(email)
    except AuthError as e:
        print(e.message, file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        deleted = db.execute(delete(User).where(User.email == email)).rowcount
        db.commit()
    if not deleted:
        print(f"Foydalanuvchi topilmadi: {email}", file=sys.stderr)
        return 1
    print(f"Foydalanuvchi o‘chirildi: {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
