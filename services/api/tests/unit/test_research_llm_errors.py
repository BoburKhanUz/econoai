"""LLM failures in the research assistants: read timeouts get a clear Uzbek message, a broken stream is
reported instead of crashing, and a non-streaming LLM call is cancelled when the client disconnects.
Fake providers only (rule 6); no network."""

import asyncio
import json

import pytest

from app.api.research import ClientGone, cancel_on_disconnect
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, LLMError, Message
from app.research import methodology, topics
from app.research.deep.graph import DeepResearchError, Deps, run_deep_research
from app.research.streaming import TextSink, stream_text
from tests.fakes import FakeProvider


class TimeoutProvider(FakeProvider):
    """Raises what app/llm/http.py raises for httpx.ReadTimeout, before or after the first token."""

    def __init__(self, after: int | None = None):
        super().__init__("ollama", "local")
        self.after = after

    async def stream_chat(self, messages, params):
        self.calls.append(messages)
        for i in range(self.after or 0):
            yield ChatChunk(text=f"so‘z{i} ")
        raise LLMError(self.name, "unreachable", "ReadTimeout")


class HangingProvider(FakeProvider):
    """Never answers; records whether its stream was closed (what closes the HTTP request to Ollama)."""

    def __init__(self):
        super().__init__("ollama", "local")
        self.closed = asyncio.Event()

    async def stream_chat(self, messages, params):
        self.calls.append(messages)
        try:
            await asyncio.Event().wait()
            yield ChatChunk(text="never")
        finally:
            self.closed.set()


def runtime(provider, read_timeout: float = 120.0) -> LLMRuntime:
    return LLMRuntime(
        settings=Settings(_env_file=None, llm_read_timeout_seconds=read_timeout),
        providers={provider.name: provider},
        book=ProviderHealthBook(60, 30),
    )


async def collect(gen) -> list[dict]:
    out = []
    async for raw in gen:
        if raw.startswith("event: "):
            event, data = raw.split("\n", 1)
            out.append({"event": event[7:], **json.loads(data.removeprefix("data: ").strip())})
    return out


def test_stream_read_timeout_before_first_token_is_explained():
    sink = TextSink()
    gen = stream_text(
        runtime(TimeoutProvider(), 120), [Message("user", "x")], sink, sensitive=False, what="Tavsiyalar"
    )
    events = asyncio.run(collect(gen))
    assert events[-1]["event"] == "error" and events[-1]["code"] == "llm_timeout"
    assert "120 soniya ichida javob bermadi" in events[-1]["message"] and "band" in events[-1]["message"]
    assert events[-1]["message"].startswith("Tavsiyalar")
    assert sink.ok is False


def test_stream_read_timeout_mid_answer_is_explained():
    sink = TextSink()
    gen = stream_text(runtime(TimeoutProvider(after=2), 90), [Message("user", "x")], sink, sensitive=False)
    events = asyncio.run(collect(gen))
    assert [e["event"] for e in events] == ["start", "delta", "delta", "error"]
    assert events[-1]["code"] == "llm_timeout" and "90 soniya davomida" in events[-1]["message"]


def test_other_provider_failures_keep_their_message():
    sink = TextSink()
    llm = FakeProvider("ollama", "local", fail_with="unreachable")
    events = asyncio.run(collect(stream_text(runtime(llm), [Message("user", "x")], sink, sensitive=False)))
    assert events[-1]["code"] == "providers_failed"


def test_methodology_timeout_and_broken_stream_are_uzbek_errors():
    with pytest.raises(methodology.MethodologyError) as e:
        asyncio.run(methodology.suggest(runtime(TimeoutProvider()), "Savol savol savol?", None, False, []))
    assert e.value.status == 504 and "soniya ichida javob bermadi" in e.value.detail
    with pytest.raises(methodology.MethodologyError) as e:
        asyncio.run(methodology.suggest(runtime(TimeoutProvider(after=3)), "Savol savol?", None, False, []))
    assert e.value.status == 502 and "uzilib qoldi" in e.value.detail


def test_topics_query_step_timeout_and_broken_stream():
    with pytest.raises(topics.TopicsError) as e:
        asyncio.run(topics.build_search_text(runtime(TimeoutProvider()), "pul o‘tkazmalari"))
    assert e.value.code == "llm_timeout"
    with pytest.raises(topics.TopicsError) as e:
        asyncio.run(topics.build_search_text(runtime(TimeoutProvider(after=2)), "pul o‘tkazmalari"))
    assert e.value.code == "llm_interrupted"


def test_deep_research_timeout_code():
    async def search(text):
        return []

    deps = Deps(runtime=runtime(TimeoutProvider()), search=search)
    with pytest.raises(DeepResearchError) as e:
        asyncio.run(run_deep_research("Pul o‘tkazmalari qanday ta’sir qiladi?", deps))
    assert e.value.code == "llm_timeout"


class FakeRequest:
    def __init__(self, disconnect_after: int):
        self.polls = 0
        self.disconnect_after = disconnect_after

    async def is_disconnected(self) -> bool:
        self.polls += 1
        return self.polls >= self.disconnect_after


def test_methodology_llm_call_is_cancelled_when_the_client_disconnects():
    llm = HangingProvider()

    async def scenario():
        work = methodology.suggest(runtime(llm), "Savol savol savol?", None, False, [])
        with pytest.raises(ClientGone):
            await cancel_on_disconnect(FakeRequest(disconnect_after=2), work, poll=0.01)
        return llm.closed.is_set()

    assert asyncio.run(scenario()) is True  # the provider stream (the HTTP request) was closed
    assert len(llm.calls) == 1


def test_cancel_on_disconnect_returns_the_result_while_connected():
    async def work():
        await asyncio.sleep(0.03)
        return 42

    req = FakeRequest(disconnect_after=10**6)
    assert asyncio.run(cancel_on_disconnect(req, work(), poll=0.01)) == 42
    assert req.polls >= 1
