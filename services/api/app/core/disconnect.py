"""Stop a request's work when its client has gone, before any response was sent.

Starlette does not watch the connection while a non-streaming endpoint runs. So when the web proxy gives
up on a slow AI request (Node fetch waits 300 s for response headers), the endpoint keeps awaiting the
model, Ollama keeps generating for nobody, and - because a small GPU/CPU answers one request at a time -
the next user's request waits behind it until its own timeout (seen in the CPU regression, 2026-12-20).

This middleware reads the connection once the endpoint has consumed the request body. If the client
disconnects before the response has started, the endpoint task is cancelled; the LLM adapters then leave
their `async with` blocks, which closes the HTTP connection to the model server, and Ollama stops that
generation. Streaming responses (SSE) have started their response and are left to Starlette's own
disconnect handling. Requests whose body the endpoint never reads (GET) are not watched: they are short.
"""

import asyncio
import contextlib
import logging

from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("econoai.request")
DISCONNECT: Message = {"type": "http.disconnect"}


class CancelOnDisconnectMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        body_read = asyncio.Event()
        client_gone = asyncio.Event()
        response_started = False

        async def app_receive() -> Message:
            # After the body, the watcher is the only reader of the connection; later reads by the app
            # (e.g. a streaming response listening for the disconnect) get it from the watcher.
            if body_read.is_set():
                await client_gone.wait()
                return DISCONNECT
            message = await receive()
            if message["type"] == "http.disconnect":
                client_gone.set()
                body_read.set()
            elif not message.get("more_body", False):
                body_read.set()
            return message

        async def app_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        async def watch() -> None:
            await body_read.wait()
            if not client_gone.is_set() and (await receive())["type"] == "http.disconnect":
                client_gone.set()

        app_task = asyncio.ensure_future(self.app(scope, app_receive, app_send))
        watcher = asyncio.ensure_future(watch())
        cancelled_by_us = False
        try:
            gone = asyncio.ensure_future(client_gone.wait())
            try:
                await asyncio.wait({app_task, gone}, return_when=asyncio.FIRST_COMPLETED)
            finally:
                gone.cancel()
            if not app_task.done() and client_gone.is_set() and not response_started:
                log.info(
                    "client disconnected before the response: %s %s cancelled", scope["method"], scope["path"]
                )
                cancelled_by_us = True
                app_task.cancel()
            try:
                await app_task
            except asyncio.CancelledError:
                if not cancelled_by_us:
                    raise
        except asyncio.CancelledError:
            app_task.cancel()  # the server itself is cancelling us (shutdown): stop the endpoint too
            raise
        finally:
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher
