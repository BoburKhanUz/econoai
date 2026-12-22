"""R-4: the topics keyword step (a non-streaming LLM call) sends SSE keep-alive pings while it waits.

Fake providers only (rule 6). The interval is shortened for the test; production uses 15 s
(app.llm.relay.KEEPALIVE_SECONDS, the same as the other streams)."""

import asyncio
import inspect

from app.chat.sse import SSE_PING
from app.core.config import Settings
from app.llm import relay
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, LLMError
from app.research import topics
from tests.fakes import FakeProvider

CONCEPTS = '{"concepts": [{"name": "Pul o‘tkazmalari", "synonyms_en": ["remittances"]}], "years_from": null}'
BODY = topics.TopicsIn(area="Pul o‘tkazmalari va iste’mol")


class SlowProvider(FakeProvider):
    """Thinks for `delay` seconds before the first token (a CPU model reading the prompt), then answers or
    raises `error`; records whether its stream was closed (what closes the HTTP request to the model)."""

    def __init__(self, delay: float | None, error: LLMError | None = None):
        super().__init__("ollama", "local", text=CONCEPTS)
        self.delay, self.error = delay, error
        self.closed = asyncio.Event()

    async def stream_chat(self, messages, params):
        self.calls.append(messages)
        try:
            if self.delay is None:
                await asyncio.Event().wait()
            await asyncio.sleep(self.delay)
            if self.error:
                raise self.error
            yield ChatChunk(text=self.text)
        finally:
            self.closed.set()


def runtime(provider) -> LLMRuntime:
    return LLMRuntime(
        settings=Settings(_env_file=None),
        providers={provider.name: provider},
        book=ProviderHealthBook(60, 30),
    )


async def until_query(provider, keepalive: float) -> list[str]:
    """Raw SSE pieces up to the `query` event (OpenAlex is not reached: the generator is closed there)."""
    out = []
    gen = topics.stream_topics(BODY, runtime(provider), None, None, 1.0, 2026, keepalive=keepalive)
    async for raw in gen:
        out.append(raw)
        if raw.startswith(("event: query", "event: error")):
            break
    await gen.aclose()
    return out


def test_slow_keyword_step_sends_pings_then_the_query():
    raw = asyncio.run(until_query(SlowProvider(0.35), keepalive=0.05))
    assert raw[0].startswith("event: stage") and '"query"' in raw[0]
    assert raw[-1].startswith("event: query") and "remittances" in raw[-1]
    pings = raw[1:-1]
    assert len(pings) >= 3 and set(pings) == {SSE_PING}


def test_fast_keyword_step_sends_no_ping():
    raw = asyncio.run(until_query(SlowProvider(0), keepalive=0.5))
    assert SSE_PING not in raw and raw[-1].startswith("event: query")


def test_keyword_step_error_after_pings_is_still_reported():
    err = LLMError("ollama", "timeout", "ReadTimeout")
    raw = asyncio.run(until_query(SlowProvider(0.2, error=err), keepalive=0.05))
    assert SSE_PING in raw
    assert raw[-1].startswith("event: error") and '"llm_timeout"' in raw[-1]


def test_client_leaving_during_the_keyword_step_closes_the_model_request():
    llm = SlowProvider(None)  # never answers

    async def scenario():
        gen = topics.stream_topics(BODY, runtime(llm), None, None, 1.0, 2026, keepalive=0.05)
        assert (await anext(gen)).startswith("event: stage")
        assert await anext(gen) == SSE_PING
        await gen.aclose()  # what Starlette does when the client disconnects
        await asyncio.wait_for(llm.closed.wait(), 1)
        return True

    assert asyncio.run(scenario()) is True


def test_default_interval_is_the_shared_15_seconds():
    assert relay.KEEPALIVE_SECONDS == 15.0
    assert inspect.signature(topics.stream_topics).parameters["keepalive"].default == relay.KEEPALIVE_SECONDS


def test_pings_while_stops_when_the_task_is_done():
    async def scenario():
        task = asyncio.ensure_future(asyncio.sleep(0.12, result=7))
        pings = [p async for p in relay.pings_while(task, keepalive=0.05)]
        return pings, task.result()

    pings, result = asyncio.run(scenario())
    assert result == 7 and pings == [SSE_PING, SSE_PING]
