"""Job handlers: job type -> function(payload) -> result dict.

Stage 0 has only the diagnostic 'ping' job. Real handlers (parse_document,
run_analysis, build_report, ...) are registered here in later stages.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

Handler = Callable[[dict[str, Any]], dict[str, Any] | None]


def ping(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("fail"):
        raise RuntimeError("ping asked to fail")  # used by tests to exercise retries
    return {"pong": True, "echo": payload.get("echo"), "handled_at": datetime.now(UTC).isoformat()}


HANDLERS: dict[str, Handler] = {"ping": ping}
