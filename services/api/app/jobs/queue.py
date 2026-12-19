"""Postgres-backed job queue (ADR-004).

Workers claim jobs with ``FOR UPDATE SKIP LOCKED`` so several workers never take
the same job. Failed jobs are retried with exponential backoff up to max_attempts.
Jobs left 'running' by a crashed worker are re-queued after a timeout.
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


def requeue_stale(session: Session, older_than_seconds: int) -> int:
    res = session.execute(
        text(
            "UPDATE jobs SET status = 'queued', locked_at = NULL, locked_by = NULL, updated_at = now() "
            "WHERE status = 'running' AND locked_at < now() - make_interval(secs => :s)"
        ),
        {"s": older_than_seconds},
    )
    session.commit()
    return res.rowcount or 0


def heartbeat(session: Session, worker_id: str) -> None:
    session.execute(
        text(
            "INSERT INTO worker_heartbeats (worker_id, last_seen) VALUES (:w, now()) "
            "ON CONFLICT (worker_id) DO UPDATE SET last_seen = now()"
        ),
        {"w": worker_id},
    )
    session.commit()
