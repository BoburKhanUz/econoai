"""Request ids and a last-resort error handler.

Each HTTP request gets an id (a safe incoming `X-Request-ID` is kept, otherwise a new one). It is put on
every log line of the request (`app.core.logging`) and returned in the `X-Request-ID` response header.
An unhandled exception is logged once with its traceback and the id, and the user gets an Uzbek message
with the same id, so a reported problem can be found in `docker compose logs api`.
"""

import logging
import re
import uuid

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import request_id_var

log = logging.getLogger("econoai.request")
HEADER = "x-request-id"
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def internal_error_message(request_id: str) -> str:
    return f"Ichki xatolik yuz berdi. Administratorga shu kodni ayting: {request_id}"


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = next((v.decode("latin-1") for k, v in scope["headers"] if k == HEADER.encode()), "")
        request_id = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex[:16]
        token = request_id_var.set(request_id)
        started = False

        async def send_with_id(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                MutableHeaders(scope=message).append(HEADER, request_id)
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            log.exception("unhandled error in %s %s", scope.get("method"), scope.get("path"))
            if started:
                raise
            await JSONResponse(
                {"detail": internal_error_message(request_id), "request_id": request_id},
                status_code=500,
                headers={HEADER: request_id},
            )(scope, receive, send)
        finally:
            request_id_var.reset(token)
