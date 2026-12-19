"""Non-streaming completion on top of the routed stream (same privacy rules as chat, ADR-009)."""

from dataclasses import dataclass

from app.llm.router import Started, plan_route, stream_routed
from app.llm.runtime import LLMRuntime
from app.llm.types import GenerationParams, Message


@dataclass(frozen=True)
class Completion:
    text: str
    provider: str
    model: str
    locality: str
    route_reason: str
    input_tokens: int | None
    output_tokens: int | None


async def complete(
    runtime: LLMRuntime,
    messages: list[Message],
    *,
    local_only: bool,
    sensitive_detected: bool,
    max_output_tokens: int | None = None,
    temperature: float | None = None,
) -> Completion:
    """Raises app.llm.router.NoProviderAvailable when no allowed provider answers."""
    plan = plan_route(
        runtime.providers,
        runtime.settings,
        runtime.book,
        conversation_local_only=local_only,
        sensitive_detected=sensitive_detected,
    )
    base = runtime.params()
    params = GenerationParams(
        max_output_tokens=max_output_tokens or base.max_output_tokens,
        temperature=base.temperature if temperature is None else temperature,
    )
    parts: list[str] = []
    provider = None
    tin = tout = None
    async for item in stream_routed(plan, messages, params, runtime.book):
        if isinstance(item, Started):
            provider = item.provider
            continue
        parts.append(item.text)
        tin = item.input_tokens if item.input_tokens is not None else tin
        tout = item.output_tokens if item.output_tokens is not None else tout
    assert provider is not None  # stream_routed always yields Started before returning
    return Completion(
        text="".join(parts),
        provider=provider.name,
        model=provider.model,
        locality=provider.locality,
        route_reason=plan.reason,
        input_tokens=tin,
        output_tokens=tout,
    )
