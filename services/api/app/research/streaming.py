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
from app.llm.types import ChatChunk, LLMError, LLMProvider, Message

log = logging.getLogger(__name__)


@dataclass
class TextSink:
    parts: list[str] = field(default_factory=list)
    provider: LLMProvider | None = None
    ok: bool = False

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


def error_event(code: str, message: str) -> str:
    return sse_event("error", {"code": code, "message": message})


async def stream_text(
    runtime: LLMRuntime,
    messages: list[Message],
    sink: TextSink,
    *,
    sensitive: bool,
    local_only: bool = False,
    what: str = "Javob",
    privacy_reason: str = "So‘rovda maxfiy ma’lumot bor",
) -> AsyncIterator[str]:
    plan = plan_route(
        runtime.providers,
        runtime.settings,
        runtime.book,
        conversation_local_only=local_only,
        sensitive_detected=sensitive,
    )
    async for item in relay(plan, messages, runtime):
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
        elif isinstance(item, NoProviderAvailable):
            code, message = chat_prompts.no_provider_message(
                item.plan.local_only, [(x.provider, x.kind) for x in item.errors]
            )
            yield error_event(code, message.replace("Bu suhbat maxfiy", privacy_reason))
            return
        elif isinstance(item, LLMError):
            kind = chat_prompts.ERROR_KIND_UZ.get(item.kind, item.kind)
            yield error_event("stream_interrupted", f"{what} uzilib qoldi ({item.provider}: {kind}).")
            return
        else:
            log.exception("research: unexpected stream error", exc_info=item)
            yield error_event("internal", "Ichki xatolik yuz berdi.")
            return
    sink.ok = True
