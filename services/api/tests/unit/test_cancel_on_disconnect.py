"""A client that goes away before the response stops the endpoint and the model call (app/core/disconnect.py).

Raw ASGI calls with a controllable connection; the model server is a fake httpx transport."""

import asyncio
import json

import httpx
import pytest
from fastapi import APIRouter
from starlette.responses import StreamingResponse

from app.core.disconnect import CancelOnDisconnectMiddleware
from app.llm.http import Timeouts
from app.llm.ollama import OllamaProvider
from app.llm.types import GenerationParams, Message
from app.main import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Connection:
    """The server side of one HTTP request: body first, then (maybe) a disconnect."""

    def __init__(self, body: bytes = b"{}"):
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.inbox.put_nowait({"type": "http.request", "body": body, "more_body": False})
        self.sent: list[dict] = []

    async def receive(self):
        return await self.inbox.get()

    async def send(self, message):
        self.sent.append(message)

    def disconnect(self):
        self.inbox.put_nowait({"type": "http.disconnect"})


def scope(method="POST", path="/x"):
    return {
        "type": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(b"content-type", b"application/json"), (b"host", b"testserver")],
        "http_version": "1.1",
        "scheme": "http",
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 1),
        "root_path": "",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
    }


async def test_slow_endpoint_is_cancelled_when_client_leaves_before_response():
    state = {"cancelled": False}

    async def slow_app(scope, receive, send):
        await receive()  # the body
        try:
            await asyncio.sleep(30)  # waiting for a model
        except asyncio.CancelledError:
            state["cancelled"] = True
            raise

    conn = Connection()
    run = asyncio.create_task(CancelOnDisconnectMiddleware(slow_app)(scope(), conn.receive, conn.send))
    await asyncio.sleep(0.05)
    conn.disconnect()
    await asyncio.wait_for(run, 2)  # returns normally: nobody is left to answer
    assert state["cancelled"] and conn.sent == []


async def test_normal_response_is_untouched():
    async def app(scope, receive, send):
        await receive()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    conn = Connection()
    await asyncio.wait_for(CancelOnDisconnectMiddleware(app)(scope(), conn.receive, conn.send), 2)
    assert [m["type"] for m in conn.sent] == ["http.response.start", "http.response.body"]


async def test_started_streaming_response_is_left_to_starlette():
    state = {"closed": False}

    async def events():
        try:
            yield b"data: 1\n\n"
            await asyncio.sleep(30)
            yield b"data: 2\n\n"
        finally:
            state["closed"] = True

    async def app(scope, receive, send):
        await receive()
        await StreamingResponse(events(), media_type="text/event-stream")(scope, receive, send)

    conn = Connection()
    run = asyncio.create_task(CancelOnDisconnectMiddleware(app)(scope(), conn.receive, conn.send))
    await asyncio.sleep(0.05)
    conn.disconnect()
    await asyncio.wait_for(run, 2)
    assert state["closed"]  # Starlette saw the disconnect through our receive and stopped the stream
    assert conn.sent[0]["type"] == "http.response.start"


async def test_endpoint_error_still_propagates():
    async def app(scope, receive, send):
        await receive()
        raise ValueError("bug")

    conn = Connection()
    with pytest.raises(ValueError):
        await CancelOnDisconnectMiddleware(app)(scope(), conn.receive, conn.send)


async def test_gone_client_stops_the_ollama_generation_through_the_real_app():
    """The 2026-12-20 regression: methodology outlived the proxy and blocked the next AI request."""
    closed = asyncio.Event()

    class ModelBusyStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield (json.dumps({"message": {"content": "Bosh"}, "done": False}) + "\n").encode()
            await asyncio.Event().wait()  # still generating
            yield b""

        async def aclose(self):
            closed.set()

    provider = OllamaProvider(
        base_url="http://fake",
        model="m",
        max_context_tokens=4096,
        timeouts=Timeouts(),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, stream=ModelBusyStream())),
    )
    app = create_app()
    router = APIRouter()

    @router.post("/api/_slow_ai")
    async def slow_ai(body: dict):
        params = GenerationParams(max_output_tokens=10, temperature=None)
        text = [c.text async for c in provider.stream_chat([Message("user", "q")], params)]
        return {"text": "".join(text)}

    app.include_router(router)
    conn = Connection(b'{"q": 1}')
    run = asyncio.create_task(app(scope(path="/api/_slow_ai"), conn.receive, conn.send))
    await asyncio.sleep(0.2)
    assert not closed.is_set()
    conn.disconnect()
    await asyncio.wait_for(closed.wait(), 2)  # connection to the model server closed -> Ollama stops
    await asyncio.wait_for(run, 2)
    assert not any(m["type"] == "http.response.start" for m in conn.sent)
