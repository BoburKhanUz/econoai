"""LLM failures in the research assistants: read timeouts get a clear Uzbek message, a broken stream is
reported instead of crashing, and a non-streaming LLM call is cancelled when the client disconnects.
Fake providers only (rule 6); no network."""

import asyncio
import json

import pytest

from app.api.research import ClientGone, cancel_on_disconnect
from app.chat import prompts as chat_prompts
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, LLMError, Message
from app.research import methodology, topics
from app.research.deep.graph import DeepResearchError, Deps, run_deep_research
from app.research.streaming import TextSink, is_read_timeout, stream_text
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
        raise LLMError(self.name, "timeout", "ReadTimeout")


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


def test_read_timeout_is_recognised_by_kind_not_by_detail_text():
    """R-3: research reads LLMError.kind; the detail text is diagnostic only."""
    assert is_read_timeout(LLMError("ollama", "timeout", ""))
    assert not is_read_timeout(LLMError("ollama", "unreachable", "ReadTimeout"))
    assert not is_read_timeout(LLMError("ollama", "unreachable", "ConnectTimeout"))


def test_read_timeout_messages_are_unchanged():
    """R-3 moved detection from detail to kind; the Uzbek texts are exactly as before."""
    before = asyncio.run(
        collect(
            stream_text(runtime(TimeoutProvider(), 120), [Message("user", "x")], TextSink(), sensitive=False)
        )
    )
    assert before[-1]["message"] == (
        "Javob: til modeli 120 soniya ichida javob bermadi. Model band (boshqa so‘rovni bajaryapti) "
        "yoki juda sekin ishlayapti. Birozdan keyin qayta urinib ko‘ring."
    )
    mid = asyncio.run(
        collect(
            stream_text(
                runtime(TimeoutProvider(after=1), 90), [Message("user", "x")], TextSink(), sensitive=False
            )
        )
    )
    assert mid[-1]["message"] == "Javob uzilib qoldi: til modeli 90 soniya davomida yangi matn yubormadi."
    # chat, document Q&A and analysis show the kind's Uzbek name: a timeout reads as before ("unreachable")
    for kinds in ([("ollama", "timeout")], [("ollama", "timeout"), ("openai", "unreachable")]):
        old = [(name, "unreachable") for name, _ in kinds]
        assert chat_prompts.no_provider_message(False, kinds) == chat_prompts.no_provider_message(False, old)
    assert chat_prompts.no_provider_message(False, [("ollama", "timeout")])[1] == (
        "Til modeli javob bera olmadi (ollama: ulanib bo‘lmadi). Keyinroq qayta urinib ko‘ring."
    )
    assert chat_prompts.interrupted_message("ollama", "timeout") == (
        "Javob uzilib qoldi (ollama: ulanib bo‘lmadi). Qisman javob saqlandi."
    )


def test_other_provider_failures_keep_their_message():
    sink = TextSink()
    llm = FakeProvider("ollama", "local", fail_with="unreachable")
    events = asyncio.run(collect(stream_text(runtime(llm), [Message("user", "x")], sink, sensitive=False)))
    assert events[-1]["code"] == "providers_failed"


def test_methodology_timeout_and_broken_stream_are_uzbek_errors():
    with pytest.raises(methodology.MethodologyError) as e:
        asyncio.run(methodology.suggest(runtime(TimeoutProvider()), "Savol savol savol?", None, False, []))
    assert e.value.status == 504 and "soniya ichida javob bermadi" in e.value.detail
    # the model stopped sending mid-answer: a timeout too (504), worded as a cut answer
    with pytest.raises(methodology.MethodologyError) as e:
        asyncio.run(methodology.suggest(runtime(TimeoutProvider(after=3)), "Savol savol?", None, False, []))
    assert e.value.status == 504 and "uzilib qoldi" in e.value.detail
    # the provider stream broke off for another reason
    broken = FakeProvider("ollama", "local", text="{" + "x" * 50, fail_after=5)
    with pytest.raises(methodology.MethodologyError) as e:
        asyncio.run(methodology.suggest(runtime(broken), "Savol savol?", None, False, []))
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


# --- methodology as SSE (R-1) ----------------------------------------------------------------------------

PLAN = json.dumps(
    {
        "methods": [{"id": "ols_robust", "why": "Kesim ma’lumot."}],
        "research_questions": ["Investitsiya o‘sishga ta’sir qiladimi?"],
        "hypotheses": [{"statement": "Investitsiya o‘sishni oshiradi", "y": "o‘sish",
                        "x_main": "investitsiya", "expected_sign": "+"}],
    },
    ensure_ascii=False,
)  # fmt: skip


class RecordingProvider(FakeProvider):
    def __init__(self, replies):
        super().__init__("ollama", "local", respond=lambda m: next(replies))
        self.params = []

    async def stream_chat(self, messages, params):
        self.params.append(params)
        async for chunk in super().stream_chat(messages, params):
            yield chunk


def test_methodology_stream_events_and_generation_params():
    llm = RecordingProvider(iter([PLAN]))
    gen = methodology.stream_suggest(runtime(llm), "Savol savol savol?", None, False, [])
    events = asyncio.run(collect(gen))
    kinds = [e["event"] for e in events]
    assert kinds[:3] == ["meta", "stage", "start"] and kinds[-1] == "done"
    assert set(kinds[3:-1]) == {"delta"}
    assert events[0] == {"event": "meta", "dataset": None, "local_only": False, "privacy_findings": []}
    assert events[1]["stage"] == "plan" and events[1]["attempt"] == 1
    done = events[-1]
    assert [m["id"] for m in done["methods"]] == ["ols_robust"] and done["hypotheses"][0]["testable"] is False
    assert done["llm"] == {"provider": "ollama", "model": "ollama-model", "locality": "local", "attempts": 1}
    assert isinstance(done["latency_ms"], int) and done["check"]["unverified"] == []
    [p] = llm.params  # the plan is generated deterministically and short, as before the stream
    assert p.temperature == 0.0 and p.max_output_tokens == methodology.PLAN_MAX_TOKENS


def test_methodology_stream_repair_round_then_plan_invalid():
    llm = RecordingProvider(iter(["kechirasiz", PLAN]))
    ok = asyncio.run(collect(methodology.stream_suggest(runtime(llm), "Savol savol?", None, False, [])))
    stages = [e for e in ok if e["event"] == "stage"]
    assert [(s["stage"], s["attempt"]) for s in stages] == [("plan", 1), ("repair", 2)]
    assert ok[-1]["event"] == "done" and ok[-1]["llm"]["attempts"] == 2

    llm = RecordingProvider(iter(["yo‘q", "baribir yo‘q"]))
    bad = asyncio.run(collect(methodology.stream_suggest(runtime(llm), "Savol savol?", None, False, [])))
    assert bad[-1]["event"] == "error" and bad[-1]["code"] == "plan_invalid"
    assert "JSON obyekt topilmadi" in bad[-1]["message"]


def test_methodology_stream_closed_by_the_client_closes_the_llm_stream():
    llm = HangingProvider()

    async def scenario():
        gen = methodology.stream_suggest(runtime(llm), "Savol savol savol?", None, False, [])
        assert (await anext(gen)).startswith("event: meta")
        assert (await anext(gen)).startswith("event: stage")
        reader = asyncio.ensure_future(anext(gen))  # waits on the model (keep-alive in 15 s)
        await asyncio.sleep(0.05)
        reader.cancel()  # what Starlette does when the client disconnects
        await asyncio.gather(reader, return_exceptions=True)
        await gen.aclose()
        await asyncio.sleep(0.05)
        return llm.closed.is_set()

    assert asyncio.run(scenario()) is True
    assert len(llm.calls) == 1
