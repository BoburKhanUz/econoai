"""Routed LLM text stream as SSE events (start, delta, error), shared by the research assistants.

The caller passes a `TextSink`; after the generator ends, `sink.ok` tells whether the model finished and
`sink.text` holds the answer. Errors are reported in Uzbek and never raise into the response stream.
"""

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from app.chat import prompts as chat_prompts
from app.chat.sse import sse_event
from app.llm.relay import relay
from app.llm.router import NoProviderAvailable, Started, plan_route
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, GenerationParams, LLMError, LLMProvider, Message

# app/llm/http.py maps httpx.ReadTimeout to LLMError(kind="unreachable", detail="ReadTimeout"): the server
# was reached but sent nothing for llm_read_timeout_seconds — on a single-request local server (Ollama on
# CPU) that usually means it is still busy with another request, not that it is down.
READ_TIMEOUT_DETAIL = "ReadTimeout"

log = logging.getLogger(__name__)


@dataclass
class TextSink:
    parts: list[str] = field(default_factory=list)
    provider: LLMProvider | None = None
    ok: bool = False
    error: dict[str, str] | None = None  # the error event's payload, set just before it is yielded

    @property
    def text(self) -> str:
        return "".join(self.parts)

    def llm(self) -> dict[str, str | None]:
        p = self.provider
        return {
            "provider": p.name if p else None,
            "model": p.model if p else None,
            "locality": p.locality if p else None,
        }

    def fail(self, code: str, message: str) -> str:
        self.error = {"code": code, "message": message}
        return error_event(code, message)


def error_event(code: str, message: str) -> str:
    return sse_event("error", {"code": code, "message": message})


def is_read_timeout(e: LLMError) -> bool:
    return e.detail == READ_TIMEOUT_DETAIL


def timeout_message(seconds: float, what: str = "Javob") -> str:
    return (
        f"{what}: til modeli {seconds:g} soniya ichida javob bermadi. Model band (boshqa so‘rovni "
        "bajaryapti) yoki juda sekin ishlayapti. Birozdan keyin qayta urinib ko‘ring."
    )


def read_timeout_of(errors: list[LLMError]) -> bool:
    """Every tried provider failed by a read timeout (so "could not connect" would be misleading)."""
    return bool(errors) and all(is_read_timeout(e) for e in errors)


async def stream_text(
    runtime: LLMRuntime,
    messages: list[Message],
    sink: TextSink,
    *,
    sensitive: bool,
    local_only: bool = False,
    what: str = "Javob",
    privacy_reason: str = "So‘rovda maxfiy ma’lumot bor",
    params: GenerationParams | None = None,
) -> AsyncIterator[str]:
    plan = plan_route(
        runtime.providers,
        runtime.settings,
        runtime.book,
        conversation_local_only=local_only,
        sensitive_detected=sensitive,
    )
    async for item in relay(plan, messages, runtime, params=params):
        if isinstance(item, str):
            yield item
        elif isinstance(item, Started):
            sink.provider = item.provider
            yield sse_event(
                "start",
                {
                    "provider": item.provider.name,
                    "model": item.provider.model,
                    "locality": item.provider.locality,
                },
            )
        elif isinstance(item, ChatChunk):
            if item.text:
                sink.parts.append(item.text)
                yield sse_event("delta", {"text": item.text})
        elif isinstance(item, NoProviderAvailable) and read_timeout_of(item.errors):
            yield sink.fail("llm_timeout", timeout_message(runtime.settings.llm_read_timeout_seconds, what))
            return
        elif isinstance(item, NoProviderAvailable):
            code, message = chat_prompts.no_provider_message(
                item.plan.local_only, [(x.provider, x.kind) for x in item.errors]
            )
            yield sink.fail(code, message.replace("Bu suhbat maxfiy", privacy_reason))
            return
        elif isinstance(item, LLMError) and is_read_timeout(item):
            seconds = runtime.settings.llm_read_timeout_seconds
            yield sink.fail(
                "llm_timeout",
                f"{what} uzilib qoldi: til modeli {seconds:g} soniya davomida yangi matn yubormadi.",
            )
            return
        elif isinstance(item, LLMError):
            kind = chat_prompts.ERROR_KIND_UZ.get(item.kind, item.kind)
            yield sink.fail("stream_interrupted", f"{what} uzilib qoldi ({item.provider}: {kind}).")
            return
        else:
            log.exception("research: unexpected stream error", exc_info=item)
            yield sink.fail("internal", "Ichki xatolik yuz berdi.")
            return
    sink.ok = True
