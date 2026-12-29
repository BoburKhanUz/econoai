import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.jobs import queue
from app.worker import run_once

pytestmark = pytest.mark.integration


def status_of(session, job_id):
    return session.execute(
        text("SELECT status, attempts, error, result FROM jobs WHERE id=:i"), {"i": job_id}
    ).one()


def test_enqueue_claim_complete(session):
    jid = queue.enqueue(session, "ping", {"echo": 1})
    job = queue.claim(session, "w1")
    assert job is not None and job.id == jid and job.attempts == 1
    queue.complete(session, jid, {"ok": True})
    row = status_of(session, jid)
    assert row.status == "succeeded" and row.result == {"ok": True}


def test_claim_on_empty_queue_returns_none(session):
    assert queue.claim(session, "w1") is None


def test_skip_locked_gives_concurrent_workers_different_jobs(session, migrated_db):
    a, b = queue.enqueue(session, "ping"), queue.enqueue(session, "ping")
    other = sessionmaker(bind=migrated_db)()
    # Hold a row lock in session 1 (transaction kept open) while session 2 claims.
    session.execute(text("SELECT id FROM jobs WHERE id=:i FOR UPDATE"), {"i": a})
    job2 = queue.claim(other, "w2")
    assert job2 is not None and job2.id == b
    session.rollback()
    other.close()


def test_failed_job_is_retried_with_backoff_then_marked_failed(session):
    jid = queue.enqueue(session, "ping", {"fail": True}, max_attempts=2)
    assert run_once(session, "w1") is True
    row = status_of(session, jid)
    assert row.status == "queued" and row.attempts == 1 and "ping asked to fail" in row.error
    # backoff: not claimable yet
    assert queue.claim(session, "w1") is None
    session.execute(text("UPDATE jobs SET run_after = now() WHERE id=:i"), {"i": jid})
    session.commit()
    assert run_once(session, "w1") is True
    assert status_of(session, jid).status == "failed"


def test_unknown_job_type_fails_cleanly(session):
    jid = queue.enqueue(session, "does_not_exist", max_attempts=1)
    run_once(session, "w1")
    row = status_of(session, jid)
    assert row.status == "failed" and "no handler" in row.error


def test_stale_running_job_is_requeued(session):
    jid = queue.enqueue(session, "ping")
    queue.claim(session, "crashed-worker")
    session.execute(text("UPDATE jobs SET locked_at = now() - interval '1 hour' WHERE id=:i"), {"i": jid})
    session.commit()
    assert queue.requeue_stale(session, older_than_seconds=600) == 1
    assert status_of(session, jid).status == "queued"


def test_ping_job_end_to_end(session):
    jid = queue.enqueue(session, "ping", {"echo": "salom"})
    assert run_once(session, "w1") is True
    row = status_of(session, jid)
    assert row.status == "succeeded" and row.result["echo"] == "salom"


def test_jobs_ahead_only_while_a_worker_is_working(session):
    """Small files behind one big book: they wait for it, the worker is not down (2026-12-29)."""
    book, a, b = (queue.enqueue(session, "ping") for _ in range(3))
    assert queue.jobs_ahead(session, [a, b], 30) == {}  # nobody works: the wait has another cause
    assert queue.claim(session, "w1").id == book
    session.commit()
    assert queue.jobs_ahead(session, [book, a, b], 30) == {a: 1, b: 2}
    assert queue.jobs_ahead(session, [], 30) == {}
    session.execute(text("UPDATE jobs SET locked_at = now() - interval '5 minutes' WHERE status = 'running'"))
    session.commit()
    assert queue.jobs_ahead(session, [a, b], 30) == {}  # the worker died in the middle of the book
