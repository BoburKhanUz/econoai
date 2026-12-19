"""Background worker entrypoint: ``python -m app.worker``."""

from __future__ import annotations

import logging
import os
import signal
import socket
import time

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import get_sessionmaker
from app.jobs import queue
from app.jobs.handlers import HANDLERS

log = logging.getLogger("econoai.worker")


def run_once(session, worker_id: str) -> bool:
    """Claim and run at most one job. Returns True if a job was processed."""
    job = queue.claim(session, worker_id)
    if job is None:
        return False
    handler = HANDLERS.get(job.type)
    try:
        if handler is None:
            raise LookupError(f"no handler for job type '{job.type}'")
        result = handler(job.payload)
    except Exception as e:  # noqa: BLE001 - any handler error is recorded on the job
        status = queue.fail(session, job, f"{type(e).__name__}: {e}")
        log.warning("job %s (%s) failed on attempt %s -> %s", job.id, job.type, job.attempts, status)
    else:
        queue.complete(session, job.id, result)
        log.info("job %s (%s) succeeded", job.id, job.type)
    return True


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    log.info("worker %s started", worker_id)
    session_factory = get_sessionmaker()
    last_maintenance = 0.0
    while not stopping:
        with session_factory() as session:
            now = time.monotonic()
            if now - last_maintenance >= 10:
                queue.heartbeat(session, worker_id)
                if n := queue.requeue_stale(session, settings.worker_stale_job_seconds):
                    log.warning("re-queued %s stale job(s)", n)
                last_maintenance = now
            busy = run_once(session, worker_id)
        if not busy:
            time.sleep(settings.worker_poll_seconds)
    log.info("worker %s stopped", worker_id)


if __name__ == "__main__":
    main()
