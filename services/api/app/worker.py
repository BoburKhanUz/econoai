"""Background worker entrypoint: ``python -m app.worker``.

A heartbeat thread runs next to the job loop. Every WORKER_HEARTBEAT_SECONDS it records the worker as
alive (``worker_heartbeats``, shown by GET /api/system/status), refreshes the lock of the job being run,
and touches WORKER_ALIVE_FILE for the container healthcheck. So a worker busy with a 20-minute deep
research or Docling parse is still reported alive, and its job is not taken for abandoned.
"""

from __future__ import annotations

import logging
import os
import pathlib
import signal
import socket
import threading
import time
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import get_sessionmaker
from app.jobs import queue
from app.jobs.handlers import HANDLERS, ON_FAILED

log = logging.getLogger("econoai.worker")
ERROR_BACKOFF_SECONDS = 5.0


class Heartbeat(threading.Thread):
    def __init__(
        self,
        session_factory: Callable[[], Session],
        worker_id: str,
        interval: float,
        alive_file: str | None = None,
    ):
        super().__init__(name="heartbeat", daemon=True)
        self.session_factory = session_factory
        self.worker_id = worker_id
        self.interval = interval
        self.alive_file = pathlib.Path(alive_file) if alive_file else None
        self.current_job: int | None = None  # set by the job loop
        self._stop_event = threading.Event()
        self._failing = False

    def beat(self) -> bool:
        try:
            with self.session_factory() as session:
                queue.heartbeat(session, self.worker_id)
                job_id = self.current_job
                if job_id is not None:
                    queue.touch(session, job_id, self.worker_id)
            if self.alive_file is not None:
                self.alive_file.touch()
        except Exception as e:  # noqa: BLE001 - the database may be briefly unreachable; keep trying
            if not self._failing:
                log.warning("heartbeat failed: %s: %s", type(e).__name__, e)
            self._failing = True
            return False
        if self._failing:
            log.info("heartbeat restored")
        self._failing = False
        return True

    def run(self) -> None:
        while not self._stop_event.is_set():
            self.beat()
            self._stop_event.wait(self.interval)

    def stop(self) -> None:
        self._stop_event.set()


def mark_failed(job: queue.ClaimedJob) -> None:
    """Let the job type mark its own record (document, research run) failed."""
    hook = ON_FAILED.get(job.type)
    if hook is None:
        return
    try:
        hook(job.payload)
    except Exception:  # noqa: BLE001 - recovery must go on for the other jobs
        log.exception("could not mark the record of failed job %s (%s)", job.id, job.type)


def recover(session: Session, stale_seconds: int, own_worker_id: str | None = None) -> queue.Recovery:
    rec = queue.recover_stale(session, stale_seconds, own_worker_id)
    for job in rec.requeued:
        log.warning("job %s (%s): worker died during attempt %s, re-queued", job.id, job.type, job.attempts)
    for job in rec.failed:
        log.error(
            "job %s (%s): worker died during the last attempt %s, failed", job.id, job.type, job.attempts
        )
        mark_failed(job)
    return rec


def run_once(session: Session, worker_id: str, heartbeat: Heartbeat | None = None) -> bool:
    """Claim and run at most one job. Returns True if a job was processed."""
    job = queue.claim(session, worker_id)
    if job is None:
        return False
    handler = HANDLERS.get(job.type)
    if heartbeat is not None:
        heartbeat.current_job = job.id
    try:
        if handler is None:
            raise LookupError(f"no handler for job type '{job.type}'")
        result = handler(job.payload)
    except Exception as e:  # noqa: BLE001 - any handler error is recorded on the job
        status = queue.fail(session, job, f"{type(e).__name__}: {e}")
        log.warning("job %s (%s) failed on attempt %s -> %s", job.id, job.type, job.attempts, status)
        if status == "failed":
            mark_failed(job)
    else:
        queue.complete(session, job.id, result)
        log.info("job %s (%s) succeeded", job.id, job.type)
    finally:
        if heartbeat is not None:
            heartbeat.current_job = None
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
    heartbeat = Heartbeat(
        session_factory, worker_id, settings.worker_heartbeat_seconds, settings.worker_alive_file
    )
    heartbeat.start()
    # In a container the worker id (hostname:pid) is the same after a restart: whatever this id still
    # holds was interrupted by the restart and is recovered now, without waiting for the timeout.
    own_worker_id: str | None = worker_id
    last_maintenance = 0.0
    while not stopping:
        busy = False
        try:
            with session_factory() as session:
                now = time.monotonic()
                if now - last_maintenance >= settings.worker_heartbeat_seconds:
                    recover(session, settings.worker_stale_job_seconds, own_worker_id)
                    own_worker_id = None
                    last_maintenance = now
                busy = run_once(session, worker_id, heartbeat)
        except Exception as e:  # noqa: BLE001 - e.g. database down: log, wait, try again (no crash loop)
            log.error("worker loop error: %s: %s", type(e).__name__, e)
            time.sleep(ERROR_BACKOFF_SECONDS)
            continue
        if not busy:
            time.sleep(settings.worker_poll_seconds)
    heartbeat.stop()
    log.info("worker %s stopped", worker_id)


if __name__ == "__main__":
    main()
