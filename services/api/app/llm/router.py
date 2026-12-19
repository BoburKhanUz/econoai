"""Local-first routing with privacy enforcement and fallback (ADR-009).

Rules, in order:
1. `local_only` (confidential conversation, detected sensitive data, or LLM_ROUTING=local_only):
   only local providers are candidates. If none works, the request fails; it is NEVER sent to a cloud API.
2. Otherwise `local_first` (default): local providers first, then cloud ones in LLM_CLOUD_ORDER.
   `cloud_first`: the reverse. Cloud providers exist only if LLM_CLOUD_ENABLED=true (see registry).
3. A provider that failed recently is skipped for LLM_FAILURE_COOLDOWN_SECONDS (unless nothing else is left).
4. Fallback happens only before the first token. A failure mid-answer is reported, never silently switched.
5. History is trimmed (oldest first) to fit each provider's context window.
"""

import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field

from app.core.config import Settings
from app.llm.types import ChatChunk, GenerationParams, Health, LLMError, LLMProvider, Message

CHARS_PER_TOKEN = 3  # conservative for Uzbek (Latin/Cyrillic) text


def estimate_tokens(messages: list[Message]) -> int:
    return sum(len(m.content) // CHARS_PER_TOKEN + 4 for m in messages)


def fit_messages(messages: list[Message], budget_tokens: int) -> list[Message]:
    """Keep system messages and the newest turns that fit; the last message is always kept."""
    system = [m for m in messages if m.role == "system"]
    rest = [m for m in messages if m.role != "system"]
    kept: list[Message] = []
    used = estimate_tokens(system)
    for m in reversed(rest):
        cost = estimate_tokens([m])
        if kept and used + cost > budget_tokens:
            break
        kept.append(m)
        used += cost
    kept.reverse()
    # Chat APIs expect the dialogue to start with a user turn.
    while len(kept) > 1 and kept[0].role != "user":
        kept.pop(0)
    return system + kept


class ProviderHealthBook:
    """Process-local memory of recent failures (circuit breaker) and cached health checks."""

    def __init__(
        self, cooldown_seconds: float, health_ttl_seconds: float, clock: Callable[[], float] = time.monotonic
    ):
        self.cooldown = cooldown_seconds
        self.ttl = health_ttl_seconds
        self._clock = clock
        self._failed_at: dict[str, float] = {}
        self._health: dict[str, tuple[float, Health]] = {}

    def failure(self, name: str) -> None:
        self._failed_at[name] = self._clock()

    def success(self, name: str) -> None:
        self._failed_at.pop(name, None)

    def cooling_down(self, name: str) -> bool:
        t = self._failed_at.get(name)
        return t is not None and self._clock() - t < self.cooldown

    async def health(self, provider: LLMProvider) -> Health:
        now = self._clock()
        cached = self._health.get(provider.name)
        if cached and now - cached[0] < self.ttl:
            return cached[1]
        h = await provider.health()
        self._health[provider.name] = (now, h)
        return h


@dataclass(frozen=True)
class RoutePlan:
    candidates: list[LLMProvider]
    # privacy_sensitive_data | conversation_local_only | policy_local_only | local_first | cloud_first
    reason: str
    local_only: bool


def plan_route(
    providers: dict[str, LLMProvider],
    settings: Settings,
    book: ProviderHealthBook,
    *,
    conversation_local_only: bool,
    sensitive_detected: bool,
) -> RoutePlan:
    local = [p for p in providers.values() if p.locality == "local"]
    cloud = [p for p in providers.values() if p.locality == "cloud"]
    if sensitive_detected:
        reason, local_only = "privacy_sensitive_data", True
    elif conversation_local_only:
        reason, local_only = "conversation_local_only", True
    elif settings.llm_routing == "local_only":
        reason, local_only = "policy_local_only", True
    else:
        reason, local_only = settings.llm_routing, False
    if local_only:
        ordered = local
    elif reason == "cloud_first":
        ordered = cloud + local
    else:
        ordered = local + cloud
    # Hard invariant: nothing cloud-hosted can appear in a local-only plan.
    if local_only and any(p.locality != "local" for p in ordered):
        raise RuntimeError("privacy invariant violated: cloud provider in a local-only plan")
    healthy = [p for p in ordered if not book.cooling_down(p.name)]
    cooling = [p for p in ordered if book.cooling_down(p.name)]
    return RoutePlan(candidates=healthy + cooling, reason=reason, local_only=local_only)


@dataclass(frozen=True)
class Started:
    provider: LLMProvider
    skipped: list[LLMError] = field(default_factory=list)


class NoProviderAvailable(Exception):
    def __init__(self, plan: RoutePlan, errors: list[LLMError]):
        self.plan = plan
        self.errors = errors
        super().__init__(f"no provider available ({plan.reason}): {[str(e) for e in errors]}")


async def stream_routed(
    plan: RoutePlan, messages: list[Message], params: GenerationParams, book: ProviderHealthBook
) -> AsyncIterator[Started | ChatChunk]:
    errors: list[LLMError] = []
    for provider in plan.candidates:
        budget = provider.max_context_tokens - params.max_output_tokens
        fitted = fit_messages(messages, max(budget, 256))
        started = False
        try:
            async for chunk in provider.stream_chat(fitted, params):
                if not started:
                    started = True
                    yield Started(provider, list(errors))
                yield chunk
        except LLMError as e:
            book.failure(provider.name)
            if started:
                raise
            errors.append(e)
            continue
        if not started:  # provider finished without producing anything
            yield Started(provider, list(errors))
        book.success(provider.name)
        return
    raise NoProviderAvailable(plan, errors)
