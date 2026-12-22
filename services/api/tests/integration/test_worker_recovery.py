"""Worker crash recovery and heartbeat (app/jobs/queue.py, app/worker.py, ON_FAILED hooks).

Real PostgreSQL; the "crash" is simulated by claiming a job and never finishing it."""

import uuid

import pytest
from sqlalchemy import text

from app.auth.service import create_user
from app.db.models import Document, ResearchRun
from app.jobs import handlers, queue
from app.worker import Heartbeat, recover, run_once

pytestmark = pytest.mark.integration


def row(session, job_id):
    return session.execute(
        text("SELECT status, attempts, error, locked_by, locked_at FROM jobs WHERE id=:i"), {"i": job_id}
    ).one()


def age_lock(session, job_id, seconds=3600):
    session.execute(
        text("UPDATE jobs SET locked_at = now() - make_interval(secs => :s) WHERE id=:i"),
        {"i": job_id, "s": seconds},
    )
    session.commit()


def test_stale_job_with_attempts_left_is_requeued_at_once(session):
    jid = queue.enqueue(session, "ping", max_attempts=3)
    queue.claim(session, "dead-worker")
    age_lock(session, jid)
    rec = queue.recover_stale(session, 600)
    assert [j.id for j in rec.requeued] == [jid] and rec.failed == []
    r = row(session, jid)
    assert r.status == "queued" and r.locked_by is None and r.error == queue.STALE_ERROR
    assert queue.claim(session, "w1").id == jid  # claimable now, no backoff


def test_poison_job_that_keeps_killing_the_worker_ends_failed(session):
    """Before: requeue_stale ignored max_attempts, so such a job was retried for ever."""
    jid = queue.enqueue(session, "ping", max_attempts=2)
    for expected in ("queued", "failed"):
        assert queue.claim(session, "dead-worker").id == jid
        age_lock(session, jid)
        recover(session, 600)
        assert row(session, jid).status == expected
    assert queue.claim(session, "w1") is None
    r = row(session, jid)
    assert r.attempts == 2 and r.error == queue.STALE_ERROR


def test_fresh_lock_of_another_worker_is_left_alone(session):
    jid = queue.enqueue(session, "ping")
    queue.claim(session, "busy-worker")
    rec = queue.recover_stale(session, 600, own_worker_id="restarted-worker")
    assert rec.requeued == [] and rec.failed == []
    assert row(session, jid).status == "running"


def test_restarted_worker_recovers_its_own_interrupted_job_without_waiting(session):
    jid = queue.enqueue(session, "ping", max_attempts=3)
    queue.claim(session, "host:1")  # lock is fresh: the timeout alone would wait 10 minutes
    rec = queue.recover_stale(session, 600, own_worker_id="host:1")
    assert [j.id for j in rec.requeued] == [jid]


def test_touch_refreshes_only_the_lock_holder(session):
    jid = queue.enqueue(session, "ping")
    queue.claim(session, "w1")
    age_lock(session, jid)
    queue.touch(session, jid, "someone-else")
    assert queue.requeue_stale(session, 600) == 1  # not refreshed by another worker id
    queue.claim(session, "w1")
    age_lock(session, jid)
    queue.touch(session, jid, "w1")
    assert queue.requeue_stale(session, 600) == 0


def test_heartbeat_keeps_worker_alive_and_running_job_fresh(session, migrated_db, tmp_path):
    from sqlalchemy.orm import sessionmaker

    jid = queue.enqueue(session, "ping")
    queue.claim(session, "w1")
    age_lock(session, jid)
    alive = tmp_path / "alive"
    hb = Heartbeat(sessionmaker(bind=migrated_db), "w1", interval=10, alive_file=str(alive))
    hb.current_job = jid
    assert hb.beat() is True
    assert alive.exists()
    seen = session.execute(text("SELECT last_seen FROM worker_heartbeats WHERE worker_id='w1'")).scalar()
    assert seen is not None
    assert queue.requeue_stale(session, 600) == 0  # the long job of a live worker is not stale


def test_heartbeat_survives_database_errors(tmp_path):
    def broken_factory():
        raise ConnectionError("database down")

    alive = tmp_path / "alive"
    hb = Heartbeat(broken_factory, "w1", interval=10, alive_file=str(alive))
    assert hb.beat() is False and not alive.exists()  # healthcheck then reports the worker unhealthy


def _user(session):
    return create_user(session, f"w{uuid.uuid4().hex[:6]}@example.uz", "parol-12345")


def _document(session, status):
    doc = Document(
        user_id=_user(session).id,
        title="t",
        filename="t.pdf",
        mime="application/pdf",
        size_bytes=1,
        sha256="0" * 64,
        storage_path="/nonexistent/t.pdf",
        status=status,
    )
    session.add(doc)
    session.commit()
    return doc


def test_document_stuck_in_parsing_is_marked_failed_when_the_worker_died(session):
    doc = _document(session, "parsing")
    jid = queue.enqueue(session, "parse_document", {"document_id": str(doc.id)}, max_attempts=1)
    queue.claim(session, "dead-worker")
    age_lock(session, jid)
    rec = recover(session, 600)
    assert [j.id for j in rec.failed] == [jid]
    session.expire_all()
    got = session.get(Document, doc.id)
    assert got.status == "failed" and got.error == handlers.DOCUMENT_STOPPED


def test_deep_research_run_stuck_in_running_is_marked_failed_when_the_worker_died(session):
    run = ResearchRun(user_id=_user(session).id, question="q", status="running")
    session.add(run)
    session.commit()
    jid = queue.enqueue(session, "deep_research", {"run_id": str(run.id)}, max_attempts=1)
    queue.claim(session, "dead-worker")
    age_lock(session, jid)
    recover(session, 600)
    session.expire_all()
    got = session.get(ResearchRun, run.id)
    assert got.status == "failed" and got.error == handlers.RESEARCH_STOPPED


def test_failed_hook_never_overwrites_a_finished_record(session):
    doc = _document(session, "ready")
    handlers.parse_document_failed({"document_id": str(doc.id)})
    session.expire_all()
    assert session.get(Document, doc.id).status == "ready"


def test_final_handler_failure_calls_the_failed_hook(session, monkeypatch):
    seen = []
    monkeypatch.setitem(handlers.HANDLERS, "boom", lambda p: (_ for _ in ()).throw(RuntimeError("x")))
    monkeypatch.setitem(handlers.ON_FAILED, "boom", lambda p: seen.append(p))
    queue.enqueue(session, "boom", {"k": 1}, max_attempts=1)
    assert run_once(session, "w1") is True
    assert seen == [{"k": 1}]


def test_hook_error_does_not_stop_recovery_of_other_jobs(session, monkeypatch):
    monkeypatch.setitem(handlers.ON_FAILED, "ping", lambda p: (_ for _ in ()).throw(RuntimeError("hook")))
    a = queue.enqueue(session, "ping", max_attempts=1)
    b = queue.enqueue(session, "ping", max_attempts=1)
    queue.claim(session, "dead")
    queue.claim(session, "dead")
    age_lock(session, a)
    age_lock(session, b)
    rec = recover(session, 600)
    assert sorted(j.id for j in rec.failed) == [a, b]
    assert row(session, a).status == row(session, b).status == "failed"


def test_run_once_sets_and_clears_the_current_job_for_the_heartbeat(session, monkeypatch):
    seen = []

    class FakeHeartbeat:
        current_job = None

    hb = FakeHeartbeat()
    monkeypatch.setitem(handlers.HANDLERS, "probe", lambda p: seen.append(hb.current_job) or {})
    jid = queue.enqueue(session, "probe")
    run_once(session, "w1", hb)
    assert seen == [jid] and hb.current_job is None


def _due_now(session, job_id):
    session.execute(text("UPDATE jobs SET run_after = now() WHERE id = :i"), {"i": job_id})
    session.commit()


def _flaky_parse(monkeypatch, outcomes):
    """parse_pdf that raises or returns the next outcome; also no embedding model (no network in tests)."""
    from app.documents import parser
    from app.documents import service as doc_service
    from app.documents.chunker import Block

    def parse(path, ocr=False):
        out = outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return parser.ParsedDocument(pages=1, blocks=[Block("text", out, 1)])

    monkeypatch.setattr(parser, "parse_pdf", parse)
    monkeypatch.setattr(doc_service, "embedder_from_settings", lambda settings: None)


def test_transient_parse_error_keeps_document_queued_while_an_attempt_is_left(session, monkeypatch):
    """A refused model download must not show the document as failed before the retry has run."""
    doc = _document(session, "queued")
    _flaky_parse(monkeypatch, [RuntimeError("429 Too Many Requests"), "Matn: YaIM o‘sishi va investitsiya."])
    jid = queue.enqueue(session, "parse_document", {"document_id": str(doc.id)}, max_attempts=2)

    assert run_once(session, "w1") is True
    session.expire_all()
    got = session.get(Document, doc.id)
    assert row(session, jid).status == "queued"
    assert got.status == "queued" and "429" in got.error  # not "failed": the queue retries it

    _due_now(session, jid)
    assert run_once(session, "w1") is True
    session.expire_all()
    got = session.get(Document, doc.id)
    assert row(session, jid).status == "succeeded"
    assert got.status == "ready" and got.error is None and got.chunks == 1


def test_transient_parse_error_on_the_last_attempt_fails_with_its_own_reason(session, monkeypatch):
    doc = _document(session, "queued")
    _flaky_parse(monkeypatch, [RuntimeError("429 Too Many Requests"), RuntimeError("429 again")])
    jid = queue.enqueue(session, "parse_document", {"document_id": str(doc.id)}, max_attempts=2)

    run_once(session, "w1")
    _due_now(session, jid)
    run_once(session, "w1")
    session.expire_all()
    got = session.get(Document, doc.id)
    assert row(session, jid).status == "failed"
    # the failed hook keeps the last attempt's reason instead of the generic "worker stopped" text
    assert got.status == "failed" and "429 again" in got.error and got.error != handlers.DOCUMENT_STOPPED


def test_document_error_fails_at_once_with_the_uzbek_reason(session, monkeypatch):
    """No text in the file: retrying cannot help, so the user sees the reason straight away."""
    doc = _document(session, "queued")
    _flaky_parse(monkeypatch, ["", ""])  # empty text -> DocumentError (422)
    queue.enqueue(session, "parse_document", {"document_id": str(doc.id)}, max_attempts=2)

    run_once(session, "w1")
    session.expire_all()
    got = session.get(Document, doc.id)
    assert got.status == "failed" and "matn topilmadi" in got.error
