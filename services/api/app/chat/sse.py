"""Server-Sent Events helpers."""

import json
from typing import Any

SSE_HEADERS = {
    # no-transform keeps compression middlewares (e.g. in the web proxy) from buffering the stream
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no",
}


def _default(o: Any) -> str:
    return o.isoformat() if hasattr(o, "isoformat") else str(o)


def sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=_default)}\n\n"


SSE_PING = ": ping\n\n"
