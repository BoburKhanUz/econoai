"""Admin CLI. Usage (inside the api container):

    python -m app.cli create-user --email user@example.uz --name "Ism Familiya" [--admin] [--password-stdin]
    python -m app.cli delete-user --email user@example.uz      (also deletes the user's conversations)
    python -m app.cli set-role --email user@example.uz --role admin|user
    python -m app.cli set-password --email user@example.uz [--password-stdin]
        (new password; also lifts a lockout and ends all of the user's sessions)
    python -m app.cli rescan-confidential [--source worldbank] [--apply]
        (re-checks datasets and documents the detector marked; without --apply nothing is changed.
         Make a backup first: python3 scripts/backup.py create. See ADR-018.)
    python -m app.cli reembed-documents [--document ID ...] [--force] [--dry-run]
        (computes chunk embeddings for EMBEDDING_MODEL for parsed documents that have none or another
         model's; idempotent, resumable; the files are not parsed again. See ADR-022.)
    python -m app.cli cleanup-orphan-files [--apply [--allow-empty-db]] [--min-age-hours 24]
        (files under uploads/ and datasets/ that no document or dataset row points to, e.g. left by
         delete-user before ADR-024; without --apply nothing is deleted. Make a backup first. If the
         database references no file at all, --apply also needs --allow-empty-db.)
    python -m app.cli harvest-journals [--journal KEY] [--full]
    python -m app.cli read-articles --topic "qishloq xo‘jaligida klasterlar" [--topic ...]
        (descriptions of articles of the open economic journals of Uzbekistan, for the search; the first run
         takes several minutes, the next ones ask only for what changed. See ADR-039.)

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
    rc = sub.add_parser(
        "rescan-confidential", help="detektor qo‘ygan «maxfiy» belgisini qayta tekshirish (ADR-018)"
    )
    rc.add_argument("--source", help="faqat shu manba (worldbank, upload, document, ...)")
    rc.add_argument("--apply", action="store_true", help="o‘zgartirish (busiz faqat ro‘yxat)")
    re_ = sub.add_parser("reembed-documents", help="hujjat bo‘laklari embeddinglarini hisoblash (ADR-022)")
    re_.add_argument("--document", action="append", default=[], help="faqat shu hujjat (id; bir necha marta)")
    re_.add_argument("--force", action="store_true", help="shu model bilan qilinganlarini ham qayta")
    re_.add_argument("--dry-run", action="store_true", help="faqat ro‘yxat, hech narsa o‘zgarmaydi")
    co = sub.add_parser("cleanup-orphan-files", help="bazada qatori yo‘q fayllar (ADR-024)")
    co.add_argument("--apply", action="store_true", help="o‘chirish (busiz faqat ro‘yxat)")
    co.add_argument(
        "--allow-empty-db",
        action="store_true",
        help="bazada birorta fayl qatori bo‘lmasa ham o‘chirish (hamma fayl yetim bo‘ladi)",
    )
    co.add_argument(
        "--min-age-hours",
        type=float,
        default=24.0,
        help="shundan yangi fayllarga tegilmaydi (yuklanayotgan bo‘lishi mumkin); sukut 24",
    )
    ra = sub.add_parser("read-articles", help="mavzu bo‘yicha ochiq maqolalarni o‘qib saqlash (ADR-043)")
    ra.add_argument("--topic", action="append", required=True, help="mavzu; bir necha marta berish mumkin")
    hj = sub.add_parser("harvest-journals", help="ochiq iqtisodiyot jurnallari ro‘yxatini yig‘ish (ADR-039)")
    hj.add_argument(
        "--journal", action="append", default=[], help="faqat shu jurnal (kaliti, masalan: ged, rit, miq)"
    )
    hj.add_argument("--full", action="store_true", help="faqat yangilarini emas, hammasini qaytadan")
    args = parser.parse_args(argv)

    if args.cmd == "read-articles":
        return _read_articles(args.topic)
    if args.cmd == "harvest-journals":
        return _harvest_journals(args.journal, args.full)

    if args.cmd == "cleanup-orphan-files":
        return _cleanup_orphan_files(args.apply, args.min_age_hours, args.allow_empty_db)

    if args.cmd == "reembed-documents":
        return _reembed_documents(args.document, args.force, args.dry_run)

    if args.cmd == "rescan-confidential":
        return _rescan_confidential(args.source, args.apply)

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
    from app.db.models import Dataset, Document
    from app.storage import get_storage

    with get_sessionmaker()() as db:
        user_id = db.execute(select(User.id).where(User.email == email)).scalar()
        if user_id is None:
            print(f"Foydalanuvchi topilmadi: {email}", file=sys.stderr)
            return 1
        # Rows cascade with the user, their files do not: collect them first (ADR-024). Files are
        # removed only after the commit, so a failed delete keeps both the rows and the files.
        files = list(db.execute(select(Document.storage_path).where(Document.user_id == user_id)).scalars())
        for data_path, original_path in db.execute(
            select(Dataset.data_path, Dataset.original_path).where(Dataset.user_id == user_id)
        ):
            files += [p for p in (data_path, original_path) if p]
        db.execute(delete(User).where(User.id == user_id))
        db.commit()
    storage = get_storage()
    for location in files:
        storage.delete(location)
    print(f"Foydalanuvchi o‘chirildi: {email} (fayllar: {len(files)})")
    return 0


def _rescan_confidential(source: str | None, apply: bool) -> int:
    from app.datasets.rescan import CLEAR, ERROR, rescan_confidential, rescan_documents

    with get_sessionmaker()() as db:
        items = [] if source == "document" else rescan_confidential(db, apply=apply, source=source)
        if source in (None, "document"):
            items += rescan_documents(db, apply=apply)
    labels = {
        CLEAR: "olib tashlandi" if apply else "olib tashlanadi",
        "keep": "qoladi",
        ERROR: "qoladi (o‘qib bo‘lmadi)",
    }
    print("Rejim: " + ("--apply (o‘zgartirildi)" if apply else "dry-run (hech narsa o‘zgartirilmadi)"))
    for it in items:
        new = ", ".join(it.new_flags) or "—"
        print(
            f"{it.dataset_id}  {it.owner}  {it.source}  «{it.title}»  avval: {', '.join(it.old_flags) or '—'}"
            f"  hozir: {new}  → {labels[it.action]}" + (f"  [{it.error}]" if it.error else "")
        )
    n_clear = sum(it.action == CLEAR for it in items)
    n_err = sum(it.action == ERROR for it in items)
    print(
        f"Jami: {len(items)} ta «sensitive_data»; "
        f"{labels[CLEAR]}: {n_clear}; qoladi: {len(items) - n_clear - n_err}; "
        f"o‘qib bo‘lmadi: {n_err}. Foydalanuvchi qo‘ygan belgilarga tegilmaydi."
    )
    if not apply and n_clear:
        print(
            "O‘zgartirish uchun avval zaxira oling (python3 scripts/backup.py create), "
            "so‘ng --apply bilan qayta ishga tushiring."
        )
    return 1 if n_err else 0


def _cleanup_orphan_files(apply: bool, min_age_hours: float, allow_empty_db: bool = False) -> int:
    from datetime import timedelta

    from app.storage import get_storage
    from app.storage.orphans import CleanupRefused, delete_orphans, find_orphans

    if min_age_hours < 0:
        print("--min-age-hours manfiy bo‘lmasligi kerak", file=sys.stderr)
        return 2
    storage = get_storage()
    with get_sessionmaker()() as db:
        scan = find_orphans(db, storage, min_age=timedelta(hours=min_age_hours))
        print("Rejim: " + ("--apply (o‘chiriladi)" if apply else "dry-run (hech narsa o‘chirilmaydi)"))
        for f in scan.orphans:
            print(f"yetim  {f.location}  {f.size} bayt  {f.modified:%Y-%m-%d %H:%M} UTC")
        print(
            f"Ko‘rildi: {scan.scanned} ta fayl; bazada {scan.referenced} ta fayl joyi, "
            f"ulardan omborda topildi: {scan.referenced_present}; "
            f"yetim: {len(scan.orphans)} ({scan.orphan_bytes} bayt); "
            f"{min_age_hours:g} soatdan yangi, qatori yo‘q (tegilmaydi): {len(scan.recent)}."
        )
        if scan.looks_misconfigured:
            print(
                "To‘xtatildi: bazadagi fayl joylarining birortasi ham omborda yo‘q. STORAGE_DIR yoki baza "
                "noto‘g‘ri bo‘lishi mumkin — hech narsa o‘chirilmaydi.",
                file=sys.stderr,
            )
            return 2
        if scan.database_has_no_files:
            print(
                "Diqqat: bazada birorta ham fayl qatori yo‘q — omborning hamma fayli yetim hisoblanadi. "
                "DATABASE_URL to‘g‘ri ekaniga ishonch hosil qiling; o‘chirish uchun --apply bilan birga "
                "--allow-empty-db kerak.",
                file=sys.stderr,
            )
            if apply and not allow_empty_db:
                return 2
        if not apply:
            if scan.orphans:
                print(
                    "O‘chirish uchun avval zaxira oling (python3 scripts/backup.py create), "
                    "so‘ng --apply bilan qayta ishga tushiring."
                )
            return 0
        try:
            deleted, failed = delete_orphans(db, storage, scan, allow_empty_db=allow_empty_db)
        except CleanupRefused as e:  # pragma: no cover - both refusals are checked above
            print(f"To‘xtatildi: {e}", file=sys.stderr)
            return 2
    for location, error in failed:
        print(f"o‘chirib bo‘lmadi  {location}  [{error}]", file=sys.stderr)
    print(f"O‘chirildi: {deleted} ta fayl; o‘chirib bo‘lmadi: {len(failed)}.")
    return 1 if failed else 0


def _read_articles(topics: list[str]) -> int:
    """Fills the memory before the questions come: the same search as in the chat, then the open texts."""
    import asyncio

    from app.chat.tool_turn import find_for_topic
    from app.search.deps import article_memory, get_connectors, new_reader
    from app.search.memory import read_all, worth_reading

    kept = article_memory()
    if kept is None:
        print("SEARCH_MEMORY o‘chirilgan (.env).", file=sys.stderr)
        return 2

    async def run() -> int:
        reader, failed = new_reader(), 0
        for topic in topics:
            print(f"«{topic}»: qidirilmoqda...", flush=True)
            result = await find_for_topic(topic, get_connectors())
            if not any(s.status == "ok" for s in result.sources):
                failed += 1
                print("  Ilmiy bazalar javob bermadi.", file=sys.stderr)
                continue
            works = worth_reading([m.work for m in result.works])
            print(f"  {len(result.works)} ta ish topildi, {len(works)} tasining matni ochiq.", flush=True)
            done = dict.fromkeys(("read", "known", "missed", "not_kept"), 0)
            for i in range(0, len(works), 6):
                part = await read_all(works[i : i + 6], reader, get_sessionmaker())
                done = {k: done[k] + part[k] for k in done}
            print(
                f"  Yangi o‘qildi: {done['read']}, avvaldan bor: {done['known']}, "
                f"o‘qib bo‘lmadi: {done['missed'] + done['not_kept']}."
            )
        return failed

    failed = asyncio.run(run())
    _embed_articles()
    print(f"Xotirada jami {kept.listing(limit=0)['total']} ta maqola bor.")
    return 1 if failed else 0


def _embed_articles() -> bool:
    """What the kept articles are about (ADR-050): then a plain question finds them too."""
    from app.core.config import get_settings
    from app.documents.embeddings import EmbeddingError
    from app.documents.service import embedder_from_settings
    from app.search.deps import article_memory

    kept, embedder = article_memory(), embedder_from_settings(get_settings())
    if kept is None or embedder is None:
        return True
    try:
        done = kept.embed_missing(embedder)
    except EmbeddingError as e:
        print(f"Saqlangan maqolalarga embedding qo‘shilmadi: {e}", file=sys.stderr)
        return False
    print(f"Saqlangan maqolalar: {done} tasiga embedding qo‘shildi.")
    return True


def _harvest_journals(keys: list[str], full: bool) -> int:
    import httpx

    from app.core.config import get_settings
    from app.journals.oai import JOURNALS, HarvestError, registered_dois
    from app.journals.service import Harvested, harvest

    unknown = [k for k in keys if k not in JOURNALS]
    if unknown:
        print(f"Bunday jurnal yo‘q: {', '.join(unknown)}. Bor: {', '.join(JOURNALS)}", file=sys.stderr)
        return 2
    failed = 0
    dois: dict[str, set[str]] = {}
    headers = {"User-Agent": get_settings().search_user_agent}
    with httpx.Client(headers=headers, timeout=90, follow_redirects=True) as client:
        for key in keys or list(JOURNALS):
            journal = JOURNALS[key]
            print(f"{journal.name}: yig‘ilmoqda...", flush=True)

            prefix = journal.doi_prefix
            if prefix and prefix not in dois:
                try:
                    dois[prefix] = registered_dois(prefix, client)
                except HarvestError as e:
                    dois[prefix] = set()
                    print(f"  {e}: DOI o‘rniga maqola sahifasining havolasi saqlanadi.", file=sys.stderr)

            def progress(h: Harvested) -> None:
                print(f"  {h.saved + h.removed} / {h.total or '?'}", flush=True)

            try:
                known = dois.get(prefix, set())
                h = harvest(
                    journal,
                    get_sessionmaker(),
                    client,
                    registered=known,
                    full=full,
                    progress=progress,
                    text_hours=get_settings().search_cache_ttl_hours,
                )
            except HarvestError as e:
                failed += 1
                print(f"  To‘xtadi: {e}. Yig‘ilgani saqlandi; buyruqni qayta bering.", file=sys.stderr)
                continue
            for note in h.notes:
                print(f"  {note}")
            print(f"  Tayyor: {h.saved} ta maqola saqlandi, {h.removed} tasi olib tashlandi.")
    return 1 if failed else 0


def _reembed_documents(document_ids: list[str], force: bool, dry_run: bool) -> int:
    import uuid

    from app.core.config import get_settings
    from app.documents.reembed import reembed_documents
    from app.documents.service import embedder_from_settings

    embedder = embedder_from_settings(get_settings())
    if embedder is None:
        print(
            "EMBEDDING_MODEL bo‘sh — embeddinglar o‘chirilgan. .env da EMBEDDING_MODEL=bge-m3 ni bering "
            "(model Ollama da bo‘lishi kerak: ollama pull bge-m3), so‘ng qayta ishga tushiring.",
            file=sys.stderr,
        )
        return 2
    try:
        ids = [uuid.UUID(x) for x in document_ids]
    except ValueError:
        print("Hujjat id si noto‘g‘ri (UUID kutilgan).", file=sys.stderr)
        return 2
    print(f"Model: {embedder.model}" + ("  [dry-run]" if dry_run else ""))
    with get_sessionmaker()() as db:
        report = reembed_documents(db, embedder, force=force, document_ids=ids or None, dry_run=dry_run)
    if not dry_run:
        print(
            f"Jami: {report.candidates} ta hujjat; embedding qilindi: {len(report.embedded)} "
            f"({report.chunks} bo‘lak); o‘zgargani uchun o‘tkazildi: {len(report.skipped_changed)}"
            + ("; XATO bilan to‘xtadi" if report.error else "")
        )
    if report.error:
        return 1
    return 0 if dry_run or ids or _embed_articles() else 1


if __name__ == "__main__":
    raise SystemExit(main())
