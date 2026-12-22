"""Time to first token vs a stalled stream, and cancellation closing the model connection (app/llm/http.py).

Fake transport only (rule 6): no model server is called."""

import asyncio
import json

import httpx
import pytest

from app.core.config import Settings
from app.llm.http import Timeouts
from app.llm.ollama import OllamaProvider
from app.llm.openai import OpenAIProvider
from app.llm.registry import build_providers
from app.llm.types import GenerationParams, LLMError, Message

pytestmark = pytest.mark.anyio
PARAMS = GenerationParams(max_output_tokens=64, temperature=None)
MSGS = [Message("user", "Salom")]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def line(text: str, done: bool = False) -> bytes:
    obj = {"message": {"content": text}, "done": done}
    if done:
        obj |= {"prompt_eval_count": 3, "eval_count": 2}
    return (json.dumps(obj) + "\n").encode()


class SlowStream(httpx.AsyncByteStream):
    """Yields (delay, bytes) pieces; a delay of None waits for ever (a model busy elsewhere)."""

    def __init__(self, pieces):
        self.pieces = pieces
        self.closed = asyncio.Event()

    async def __aiter__(self):
        for delay, data in self.pieces:
            if delay is None:
                await asyncio.Event().wait()
            await asyncio.sleep(delay)
            yield data

    async def aclose(self):
        self.closed.set()


def ollama(stream: SlowStream, read: float = 120, first_token: float = 300) -> OllamaProvider:
    return OllamaProvider(
        base_url="http://fake",
        model="test-model",
        max_context_tokens=4096,
        timeouts=Timeouts(connect=5, read=read, first_token=first_token),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, stream=stream)),
    )


async def collect(provider):
    return [c async for c in provider.stream_chat(MSGS, PARAMS)]


async def test_slow_first_token_is_not_a_stall():
    """Waiting for the first data (queue, model load, prompt) is bounded by first_token, not by read."""
    stream = SlowStream([(0.3, line("Sa")), (0, line("lom", done=True))])
    chunks = await collect(ollama(stream, read=0.1))
    assert "".join(c.text for c in chunks) == "Salom"


async def test_gap_mid_stream_longer_than_read_timeout_is_an_error():
    stream = SlowStream([(0, line("Sa")), (0.5, line("lom", done=True))])
    with pytest.raises(LLMError) as e:
        await collect(ollama(stream, read=0.1))
    assert (e.value.kind, e.value.detail) == ("timeout", "ReadTimeout")  # research relies on the kind
    assert stream.closed.is_set()  # the connection is closed, so the server stops generating


async def test_openai_sse_stream_uses_the_same_stall_limit():
    pieces = [
        (0, b'data: {"choices":[{"delta":{"content":"Sa"}}]}\n\n'),
        (0.5, b'data: {"choices":[{"delta":{"content":"lom"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'),
    ]
    stream = SlowStream(pieces)
    provider = OpenAIProvider(
        api_key="k",
        base_url="http://fake",
        model="test-model",
        max_context_tokens=4096,
        timeouts=Timeouts(connect=5, read=0.1, first_token=300),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, stream=stream)),
    )
    with pytest.raises(LLMError) as e:
        await collect(provider)
    assert (e.value.kind, e.value.detail) == ("timeout", "ReadTimeout")


def raising(exc_type):
    def handler(request):
        raise exc_type("simulated", request=request)

    return httpx.MockTransport(handler)


@pytest.mark.parametrize(
    ("exc_type", "kind"),
    [
        (httpx.ReadTimeout, "timeout"),  # no first data within first_token: reached but busy
        (httpx.ConnectTimeout, "unreachable"),
        (httpx.ConnectError, "unreachable"),
        (httpx.PoolTimeout, "unreachable"),
    ],
)
async def test_httpx_errors_map_to_kinds(exc_type, kind):
    provider = OllamaProvider(
        base_url="http://fake", model="test-model", max_context_tokens=4096, transport=raising(exc_type)
    )
    with pytest.raises(LLMError) as e:
        await collect(provider)
    assert e.value.kind == kind
    assert e.value.detail == ("ReadTimeout" if kind == "timeout" else exc_type.__name__)


async def test_cancelling_the_caller_closes_the_model_connection():
    """A cancelled request task (client gone) must not leave the model generating for nobody."""
    stream = SlowStream([(0, line("Sa")), (None, b"")])
    provider = ollama(stream)
    task = asyncio.create_task(collect(provider))
    await asyncio.sleep(0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(stream.closed.wait(), 1)


def test_client_read_timeout_is_the_first_token_budget_and_settings_reach_it(monkeypatch):
    monkeypatch.setenv("LLM_OLLAMA_MODEL", "test-model")
    monkeypatch.setenv("LLM_READ_TIMEOUT_SECONDS", "90")
    monkeypatch.setenv("LLM_FIRST_TOKEN_TIMEOUT_SECONDS", "400")
    provider = build_providers(Settings(_env_file=None))["ollama"]
    assert provider._timeouts == Timeouts(connect=5.0, read=90.0, first_token=400.0)
    assert provider.client().timeout.read == 400.0
    defaults = Settings(_env_file=None)
    assert defaults.llm_first_token_timeout_seconds >= defaults.llm_read_timeout_seconds
