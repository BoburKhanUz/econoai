"""D-01 / ADR-018: re-check of detector-set "confidential" dataset flags (synthetic tables only, rule 6)."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.cli import main as cli_main
from app.datasets.rescan import CLEAR, ERROR, KEEP, cleared_note, rescan_confidential, rescan_documents
from app.datasets.service import SENSITIVE_NOTE
from app.db.models import Dataset, Document, DocumentChunk, User
from tests.integration.test_datasets import env, login, upload  # noqa: F401 - pytest fixture

pytestmark = pytest.mark.integration

# Full-precision decimals: before the detector fix their fractional digits matched the JSHSHIR pattern.
DECIMALS = "yil;qiymat\n" + "\n".join(f"{y};{17.5241796514054 + y / 7}" for y in range(2001, 2021)) + "\n"
JSHSHIR = b"F.I.Sh.;JSHSHIR;Maosh\nAli Valiyev;31234567890123;5000\nVali Aliyev;41234567890123;6000\n"
WHEN = datetime(2026, 12, 21, tzinfo=UTC)


def _old_bug_flag(session, dataset_id: str, *, reason: str = "sensitive_data") -> None:
    """Put a dataset into the state the old detector left it in."""
    ds = session.get(Dataset, uuid.UUID(dataset_id))
    session.execute(
        update(Dataset)
        .where(Dataset.id == ds.id)
        .values(
            confidential=True,
            confidential_reason=reason,
            privacy_flags=["pinfl"] if reason == "sensitive_data" else [],
            report=[*ds.report, SENSITIVE_NOTE] if reason == "sensitive_data" else ds.report,
        )
    )
    session.commit()


@pytest.fixture
def datasets(env, session):  # noqa: F811 - the imported fixture
    c = login("u1@uni.uz")
    false_flag = upload(c, data=DECIMALS.encode(), filename="wb.csv").json()["id"]
    real = upload(c, data=JSHSHIR, filename="xodimlar.csv").json()["id"]
    by_user = upload(c, data=DECIMALS.encode(), filename="meniki.csv").json()["id"]
    ordinary = upload(login("u2@uni.uz"), data=DECIMALS.encode(), filename="oddiy.csv").json()["id"]
    _old_bug_flag(session, false_flag)
    _old_bug_flag(session, by_user, reason="user")
    session.execute(update(Dataset).where(Dataset.id == uuid.UUID(false_flag)).values(source="worldbank"))
    session.commit()
    return {"false_flag": false_flag, "real": real, "by_user": by_user, "ordinary": ordinary}


def _row(session, dataset_id: str) -> Dataset:
    session.expire_all()
    return session.get(Dataset, uuid.UUID(dataset_id))


def test_dry_run_lists_only_detector_flags_and_changes_nothing(session, datasets):
    items = rescan_confidential(session, now=WHEN)
    by_id = {it.dataset_id: it for it in items}
    assert set(by_id) == {datasets["false_flag"], datasets["real"]}  # never 'user', never unflagged
    assert by_id[datasets["false_flag"]].action == CLEAR
    assert (
        by_id[datasets["false_flag"]].old_flags == ["pinfl"] and by_id[datasets["false_flag"]].new_flags == []
    )
    assert by_id[datasets["false_flag"]].owner == "u1@uni.uz"
    assert by_id[datasets["real"]].action == KEEP and by_id[datasets["real"]].new_flags == ["pinfl"]
    ds = _row(session, datasets["false_flag"])
    assert (
        ds.confidential is True
        and ds.confidential_reason == "sensitive_data"
        and ds.privacy_flags == ["pinfl"]
    )


def test_apply_clears_only_false_detector_flags_with_an_audit_line(session, datasets):
    rescan_confidential(session, apply=True, now=WHEN)
    ds = _row(session, datasets["false_flag"])
    assert ds.confidential is False and ds.confidential_reason is None and ds.privacy_flags == []
    assert SENSITIVE_NOTE not in ds.report and ds.report[-1] == cleared_note(["pinfl"], WHEN)
    assert "2026-12-21" in ds.report[-1]
    real = _row(session, datasets["real"])
    assert real.confidential is True and real.confidential_reason == "sensitive_data"
    assert real.privacy_flags == ["pinfl"]
    mine = _row(session, datasets["by_user"])
    assert mine.confidential is True and mine.confidential_reason == "user"
    assert _row(session, datasets["ordinary"]).confidential is False
    # Idempotent: nothing left to clear on a second run.
    assert [it.action for it in rescan_confidential(session, now=WHEN)] == [KEEP]


def test_cleared_dataset_shows_as_not_confidential_in_the_api(session, datasets):
    rescan_confidential(session, apply=True, now=WHEN)
    d = login("u1@uni.uz").get(f"/api/datasets/{datasets['false_flag']}").json()
    assert d["confidential"] is False and d["confidential_reason"] is None


def test_source_filter(session, datasets):
    assert [it.dataset_id for it in rescan_confidential(session, source="worldbank")] == [
        datasets["false_flag"]
    ]
    assert [it.dataset_id for it in rescan_confidential(session, source="upload")] == [datasets["real"]]


def test_unreadable_file_keeps_the_flag(session, datasets):
    Path(_row(session, datasets["false_flag"]).data_path).unlink()
    items = {it.dataset_id: it for it in rescan_confidential(session, apply=True, now=WHEN)}
    assert items[datasets["false_flag"]].action == ERROR
    assert "FileNotFoundError" in items[datasets["false_flag"]].error
    assert _row(session, datasets["false_flag"]).confidential_reason == "sensitive_data"


def test_cli_dry_run_then_apply(session, datasets, capsys):
    assert cli_main(["rescan-confidential"]) == 0
    out = capsys.readouterr().out
    assert "dry-run" in out and "olib tashlanadi: 1" in out and "backup.py create" in out
    assert datasets["false_flag"] in out and datasets["by_user"] not in out
    assert _row(session, datasets["false_flag"]).confidential is True

    assert cli_main(["rescan-confidential", "--source", "worldbank", "--apply"]) == 0
    out = capsys.readouterr().out
    assert "--apply" in out and "olib tashlandi: 1" in out
    assert _row(session, datasets["false_flag"]).confidential is False
    left = session.scalars(select(Dataset.id).where(Dataset.confidential_reason == "sensitive_data")).all()
    assert [str(x) for x in left] == [datasets["real"]]


def test_documents_are_checked_again_on_their_stored_text(session, datasets, capsys):
    owner = session.scalar(select(User.id).where(User.email == "u1@uni.uz"))
    contacts = "Aloqa: muallif@example.org, +998 90 123 45 67"
    texts = {
        "kitob": ["This work may be reproduced, in whole or in part.", contacts],
        "xat": [contacts],
        "meniki": ["ISSN 2181-0000"],
        "bosh": [],
    }
    ids = {}
    for name, parts in texts.items():
        doc = Document(
            user_id=owner, title=name, filename=f"{name}.pdf", mime="application/pdf", size_bytes=1,
            status="ready", sha256=name, storage_path=name, confidential=True, privacy_flags=["email"],
            confidential_reason="user" if name == "meniki" else "sensitive_data",
        )  # fmt: skip
        session.add(doc)
        session.flush()
        ids[name] = doc.id
        for i, t in enumerate(parts):
            session.add(DocumentChunk(document_id=doc.id, ord=i, kind="text", content=t, fts_text=t))
    session.commit()

    def flags():
        session.expire_all()
        return {n: session.get(Document, i).confidential for n, i in ids.items()}

    actions = {i.title: i.action for i in rescan_documents(session)}
    assert actions == {"kitob": CLEAR, "xat": KEEP, "bosh": ERROR} and all(flags().values())
    assert cli_main(["rescan-confidential", "--source", "document", "--apply"]) == 1  # one could not be read
    assert "«kitob»" in capsys.readouterr().out
    assert flags() == {"kitob": False, "xat": True, "meniki": True, "bosh": True}
    assert _row(session, datasets["false_flag"]).confidential  # --source document leaves datasets alone
