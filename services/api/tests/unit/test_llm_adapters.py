"""Adapter tests against a fake HTTP transport (fixtures live only in tests/, rule 6)."""

import json

import httpx
import pytest

from app.llm.anthropic import AnthropicProvider
from app.llm.ollama import OllamaProvider
from app.llm.openai import OpenAIProvider
from app.llm.types import GenerationParams, LLMError, Message

pytestmark = pytest.mark.anyio
PARAMS = GenerationParams(max_output_tokens=64, temperature=None)
MSGS = [Message("system", "Siz yordamchisiz."), Message("user", "Salom")]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def sse(*events: tuple[str | None, object]) -> bytes:
    out = []
    for event, data in events:
        if event:
            out.append(f"event: {event}")
        out.append(f"data: {data if isinstance(data, str) else json.dumps(data)}")
        out.append("")
    return ("\n".join(out) + "\n").encode()


def make(cls, handler, **kw):
    base = {"base_url": "http://fake", "model": "test-model", "max_context_tokens": 4096}
    return cls(transport=httpx.MockTransport(handler), **base, **kw)


async def collect(provider):
    return [c async for c in provider.stream_chat(MSGS, PARAMS)]


# --- Ollama ---------------------------------------------------------------------------------------


async def test_ollama_streams_ndjson_and_reports_usage():
    seen = {}

    def handler(req: httpx.Request):
        seen["body"] = json.loads(req.content)
        lines = [
            {"message": {"role": "assistant", "content": "Sa"}, "done": False},
            {"message": {"role": "assistant", "content": "lom"}, "done": False},
            {
                "message": {"role": "assistant", "content": ""},
                "done": True,
                "prompt_eval_count": 7,
                "eval_count": 2,
            },
        ]
        return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())

    chunks = await collect(make(OllamaProvider, handler))
    assert "".join(c.text for c in chunks) == "Salom"
    assert (chunks[-1].input_tokens, chunks[-1].output_tokens) == (7, 2)
    body = seen["body"]
    assert body["model"] == "test-model" and body["stream"] is True
    assert body["options"] == {"num_predict": 64, "num_ctx": 4096}  # no temperature unless configured
    assert body["messages"][0] == {"role": "system", "content": "Siz yordamchisiz."}
    assert body["think"] is False  # default: reasoning off (Spike 5)


async def test_ollama_think_model_default_sends_no_flag_and_hides_thinking_text():
    seen = {}

    def handler(req: httpx.Request):
        seen["body"] = json.loads(req.content)
        lines = [
            {
                "message": {"role": "assistant", "content": "", "thinking": "Avval o‘ylab ko‘ramiz..."},
                "done": False,
            },
            {"message": {"role": "assistant", "content": "Javob"}, "done": False},
            {"message": {"role": "assistant", "content": ""}, "done": True, "eval_count": 9},
        ]
        return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())

    p = make(OllamaProvider, handler, think=None)
    chunks = await collect(p)
    assert "think" not in seen["body"]
    assert "".join(c.text for c in chunks) == "Javob"  # thinking text is never streamed to the user


async def test_ollama_missing_model_maps_to_model_missing():
    p = make(OllamaProvider, lambda r: httpx.Response(404, json={"error": "model 'x' not found"}))
    with pytest.raises(LLMError) as e:
        await collect(p)
    assert e.value.kind == "model_missing" and e.value.provider == "ollama"


async def test_ollama_connection_refused_maps_to_unreachable():
    def handler(req):
        raise httpx.ConnectError("refused", request=req)

    with pytest.raises(LLMError) as e:
        await collect(make(OllamaProvider, handler))
    assert e.value.kind == "unreachable"


async def test_ollama_truncated_stream_is_an_error():
    line = json.dumps({"message": {"content": "Sa"}, "done": False})
    with pytest.raises(LLMError) as e:
        await collect(make(OllamaProvider, lambda r: httpx.Response(200, content=line.encode())))
    assert e.value.kind == "upstream"


async def test_ollama_health_checks_model_is_pulled():
    tags = {"models": [{"name": "test-model:latest"}, {"name": "other:7b"}]}
    assert (await make(OllamaProvider, lambda r: httpx.Response(200, json=tags)).health()).status == "ok"
    no_model = {"models": [{"name": "other:7b"}]}
    h = await make(OllamaProvider, lambda r: httpx.Response(200, json=no_model)).health()
    assert h.status == "model_missing"


async def test_ollama_health_unreachable():
    def handler(req):
        raise httpx.ConnectError("refused", request=req)

    assert (await make(OllamaProvider, handler).health()).status == "unreachable"


async def test_local_provider_ignores_proxy_env_but_cloud_respects_it():
    ollama = make(OllamaProvider, lambda r: httpx.Response(200))
    openai = make(OpenAIProvider, lambda r: httpx.Response(200), api_key="k")
    async with ollama.client() as a, openai.client() as b:
        assert a.trust_env is False and b.trust_env is True


# --- OpenAI ---------------------------------------------------------------------------------------


async def test_openai_streams_sse_with_usage_and_auth_header():
    seen = {}

    def handler(req: httpx.Request):
        seen["auth"] = req.headers["authorization"]
        seen["body"] = json.loads(req.content)
        seen["url"] = str(req.url)
        return httpx.Response(
            200,
            content=sse(
                (None, {"choices": [{"delta": {"role": "assistant", "content": "Sa"}}]}),
                (None, {"choices": [{"delta": {"content": "lom"}, "finish_reason": "stop"}]}),
                (None, {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 2}}),
                (None, "[DONE]"),
            ),
        )

    chunks = await collect(make(OpenAIProvider, handler, api_key="sk-test"))
    assert "".join(c.text for c in chunks) == "Salom"
    assert (chunks[-1].input_tokens, chunks[-1].output_tokens) == (9, 2)
    assert seen["auth"] == "Bearer sk-test"
    assert seen["url"] == "http://fake/chat/completions"
    assert seen["body"]["max_completion_tokens"] == 64 and "temperature" not in seen["body"]
    assert seen["body"]["stream_options"] == {"include_usage": True}


async def test_openai_sends_temperature_only_when_configured():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, content=sse((None, "[DONE]")))

    p = make(OpenAIProvider, handler, api_key="k")
    _ = [c async for c in p.stream_chat(MSGS, GenerationParams(max_output_tokens=8, temperature=0.2))]
    assert seen["body"]["temperature"] == 0.2


@pytest.mark.parametrize(
    ("status", "kind"), [(401, "unauthorized"), (429, "rate_limited"), (500, "upstream")]
)
async def test_openai_http_errors(status, kind):
    p = make(OpenAIProvider, lambda r: httpx.Response(status, json={"error": {"message": "x"}}), api_key="k")
    with pytest.raises(LLMError) as e:
        await collect(p)
    assert e.value.kind == kind


async def test_openai_stream_cut_without_done_is_error():
    content = sse((None, {"choices": [{"delta": {"content": "Sa"}}]}))
    with pytest.raises(LLMError):
        await collect(make(OpenAIProvider, lambda r: httpx.Response(200, content=content), api_key="k"))


async def test_openai_health_maps_status():
    p = make(OpenAIProvider, lambda r: httpx.Response(401), api_key="bad")
    assert (await p.health()).status == "unauthorized"
    p = make(OpenAIProvider, lambda r: httpx.Response(404), api_key="k")
    assert (await p.health()).status == "model_missing"


@pytest.mark.parametrize(
    ("listed", "status"), [("test-model", "ok"), ("other", "model_missing"), (None, "unreachable")]
)
async def test_openai_health_reads_the_list_when_there_is_no_page_of_the_model(listed, status):
    """OpenRouter answers 404 to GET /models/{model} for models it serves."""

    def handler(req: httpx.Request):
        if not req.url.path.endswith("/models"):
            return httpx.Response(404)
        return (
            httpx.Response(200, json={"data": [{"id": listed}]}) if listed else httpx.Response(200, text="x")
        )

    assert (await make(OpenAIProvider, handler, api_key="k").health()).status == status


async def test_ollama_own_temperature_yields_to_the_one_of_the_request():
    seen = []

    def handler(req: httpx.Request):
        seen.append(json.loads(req.content)["options"].get("temperature"))
        return httpx.Response(200, content=json.dumps({"message": {"content": "a"}, "done": True}).encode())

    p = make(OllamaProvider, handler, temperature=0.2)
    for t in (None, 0.0, 0.7):
        _ = [c async for c in p.stream_chat(MSGS, GenerationParams(max_output_tokens=8, temperature=t))]
    assert seen == [0.2, 0.0, 0.7]


# --- Anthropic ------------------------------------------------------------------------------------


async def test_anthropic_streams_and_moves_system_prompt():
    seen = {}

    def handler(req: httpx.Request):
        seen["headers"] = req.headers
        seen["body"] = json.loads(req.content)
        return httpx.Response(
            200,
            content=sse(
                ("message_start", {"type": "message_start", "message": {"usage": {"input_tokens": 11}}}),
                ("content_block_start", {"type": "content_block_start", "index": 0}),
                ("ping", {"type": "ping"}),
                (
                    "content_block_delta",
                    {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Sa"}},
                ),
                (
                    "content_block_delta",
                    {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "lom"}},
                ),
                ("content_block_stop", {"type": "content_block_stop", "index": 0}),
                ("message_delta", {"type": "message_delta", "usage": {"output_tokens": 3}}),
                ("message_stop", {"type": "message_stop"}),
            ),
        )

    chunks = await collect(make(AnthropicProvider, handler, api_key="ak-test"))
    assert "".join(c.text for c in chunks) == "Salom"
    assert (chunks[-1].input_tokens, chunks[-1].output_tokens) == (11, 3)
    assert seen["headers"]["x-api-key"] == "ak-test" and seen["headers"]["anthropic-version"]
    body = seen["body"]
    assert body["system"] == "Siz yordamchisiz."
    assert body["messages"] == [{"role": "user", "content": "Salom"}]
    assert body["max_tokens"] == 64


async def test_anthropic_overloaded_error_event_is_rate_limited():
    content = sse(("error", {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}))
    p = make(AnthropicProvider, lambda r: httpx.Response(200, content=content), api_key="k")
    with pytest.raises(LLMError) as e:
        await collect(p)
    assert e.value.kind == "rate_limited"


async def test_anthropic_health_ok():
    p = make(AnthropicProvider, lambda r: httpx.Response(200, json={"id": "test-model"}), api_key="k")
    assert (await p.health()).status == "ok"
