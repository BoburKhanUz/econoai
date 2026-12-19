"""Admin CLI. Usage (inside the api container):

    python -m app.cli create-user --email user@example.uz --name "Ism Familiya" [--admin] [--password-stdin]

Without --password-stdin the password is asked interactively (not echoed).
"""

import argparse
import getpass
import sys

from app.auth.service import AuthError, create_user
from app.db.session import get_sessionmaker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    cu = sub.add_parser("create-user", help="foydalanuvchi yaratish")
    cu.add_argument("--email", required=True)
    cu.add_argument("--name", default="")
    cu.add_argument("--admin", action="store_true")
    cu.add_argument("--password-stdin", action="store_true", help="parolni stdin dan o‘qish")
    args = parser.parse_args(argv)

    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Parol: ")
        if password != getpass.getpass("Parolni takrorlang: "):
            print("Parollar mos emas.", file=sys.stderr)
            return 2
    with get_sessionmaker()() as db:
        try:
            user = create_user(db, args.email, password, args.name, role="admin" if args.admin else "user")
        except AuthError as e:
            print(e.message, file=sys.stderr)
            return 1
    print(f"Foydalanuvchi yaratildi: {user.email} (id={user.id}, rol={user.role})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
