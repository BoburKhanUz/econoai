"""Postgres-backed job queue (ADR-004).

Workers claim jobs with ``FOR UPDATE SKIP LOCKED`` so several workers never take
the same job. Failed jobs are retried with exponential backoff up to max_attempts.

Crash recovery: while a job runs, the worker refreshes its ``locked_at`` (``touch``). A job left
'running' by a worker that died (crash, restart, out of memory) is recovered after a timeout, or at
once when the same worker id starts again. Recovery honours max_attempts: a job that keeps killing the
worker is marked failed instead of being re-queued for ever (a "poison" job would otherwise block the
queue again and again).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class ClaimedJob:
    id: int
    type: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int


def enqueue(
    session: Session, job_type: str, payload: dict[str, Any] | None = None, max_attempts: int = 3
) -> int:
    row = session.execute(
        text(
            "INSERT INTO jobs (type, payload, max_attempts) VALUES (:t, CAST(:p AS jsonb), :m) RETURNING id"
        ),
        {"t": job_type, "p": json.dumps(payload or {}), "m": max_attempts},
    ).one()
    session.commit()
    return row.id


def claim(session: Session, worker_id: str) -> ClaimedJob | None:
    row = session.execute(
        text("""
            UPDATE jobs SET status = 'running', locked_at = now(), locked_by = :w,
                   attempts = attempts + 1, updated_at = now()
            WHERE id = (
                SELECT id FROM jobs
                WHERE status = 'queued' AND run_after <= now()
                ORDER BY run_after, id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            RETURNING id, type, payload, attempts, max_attempts
        """),
        {"w": worker_id},
    ).one_or_none()
    session.commit()
    if row is None:
        return None
    return ClaimedJob(row.id, row.type, row.payload, row.attempts, row.max_attempts)


def complete(session: Session, job_id: int, result: dict[str, Any] | None) -> None:
    session.execute(
        text(
            "UPDATE jobs SET status = 'succeeded', result = CAST(:r AS jsonb), error = NULL, "
            "locked_at = NULL, updated_at = now() WHERE id = :id"
        ),
        {"id": job_id, "r": json.dumps(result) if result is not None else None},
    )
    session.commit()


def fail(session: Session, job: ClaimedJob, error: str, base_backoff_seconds: int = 5) -> str:
    """Re-queue with backoff, or mark failed when attempts are exhausted. Returns the new status."""
    final = job.attempts >= job.max_attempts
    new_status = "failed" if final else "queued"
    session.execute(
        text(
            "UPDATE jobs SET status = :s, error = :e, locked_at = NULL, locked_by = NULL, "
            "run_after = now() + make_interval(secs => :delay), updated_at = now() WHERE id = :id"
        ),
        {
            "s": new_status,
            "e": error[:4000],
            "id": job.id,
            "delay": 0 if final else base_backoff_seconds * 2 ** (job.attempts - 1),
        },
    )
    session.commit()
    return new_status


STALE_ERROR = "worker stopped while running this job (crash, restart or out of memory)"


@dataclass(frozen=True)
class Recovery:
    requeued: list[ClaimedJob]
    failed: list[ClaimedJob]  # attempts exhausted: the caller marks the job's own record failed


def recover_stale(session: Session, older_than_seconds: int, own_worker_id: str | None = None) -> Recovery:
    """Recover jobs whose worker died: lock older than the timeout, or held by `own_worker_id`
    (pass it once at worker start: nothing of this worker can be running before it started)."""
    rows = session.execute(
        text("""
            WITH stale AS (
                SELECT id FROM jobs
                WHERE status = 'running'
                  AND (locked_at < now() - make_interval(secs => :s) OR locked_by = :own)
                FOR UPDATE SKIP LOCKED
            )
            UPDATE jobs SET
                status = CASE WHEN jobs.attempts >= jobs.max_attempts THEN 'failed' ELSE 'queued' END,
                error = :e, locked_at = NULL, locked_by = NULL, run_after = now(), updated_at = now()
            FROM stale WHERE jobs.id = stale.id
            RETURNING jobs.id, jobs.type, jobs.payload, jobs.attempts, jobs.max_attempts, jobs.status
        """),
        {"s": older_than_seconds, "own": own_worker_id, "e": STALE_ERROR},
    ).all()
    session.commit()
    out = Recovery(requeued=[], failed=[])
    for r in rows:
        job = ClaimedJob(r.id, r.type, r.payload, r.attempts, r.max_attempts)
        (out.failed if r.status == "failed" else out.requeued).append(job)
    return out


def requeue_stale(session: Session, older_than_seconds: int) -> int:
    """Number of stale jobs recovered (re-queued or, with no attempts left, failed)."""
    rec = recover_stale(session, older_than_seconds)
    return len(rec.requeued) + len(rec.failed)


def touch(session: Session, job_id: int, worker_id: str) -> None:
    """Keep a running job's lock fresh, so a long job of a live worker is never taken for stale."""
    session.execute(
        text("UPDATE jobs SET locked_at = now() WHERE id = :id AND status = 'running' AND locked_by = :w"),
        {"id": job_id, "w": worker_id},
    )
    session.commit()


def heartbeat(session: Session, worker_id: str) -> None:
    session.execute(
        text(
            "INSERT INTO worker_heartbeats (worker_id, last_seen) VALUES (:w, now()) "
            "ON CONFLICT (worker_id) DO UPDATE SET last_seen = now()"
        ),
        {"w": worker_id},
    )
    session.commit()


def jobs_ahead(session: Session, job_ids: list[int], fresh_seconds: int) -> dict[int, int]:
    """How many jobs each waiting job has before it, while a worker is busy with one. Empty when no worker is
    working (none has touched a running job in the last `fresh_seconds`): then the wait has another cause."""
    if not job_ids:
        return {}
    rows = session.execute(
        text("""
            WITH busy AS (
                SELECT count(*) AS n FROM jobs
                WHERE status = 'running' AND locked_at > now() - make_interval(secs => :s)
            )
            SELECT j.id, busy.n + (
                SELECT count(*) FROM jobs q
                WHERE q.status = 'queued' AND (q.run_after, q.id) < (j.run_after, j.id)
            ) AS ahead
            FROM jobs j, busy
            WHERE j.id = ANY(:ids) AND j.status = 'queued' AND busy.n > 0
        """),
        {"ids": job_ids, "s": fresh_seconds},
    )
    return {r.id: r.ahead for r in rows}
