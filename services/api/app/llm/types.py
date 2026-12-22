"""Provider-neutral types for the LLM layer (ADR-002)."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]
Locality = Literal["local", "cloud"]
HealthStatus = Literal["ok", "unreachable", "unauthorized", "model_missing", "error"]
# "timeout": the server was reached (or the request was accepted) but sent nothing for the read timeout —
# on a single-request local server that usually means it is busy with another request, not that it is down.
ErrorKind = Literal[
    "unreachable", "timeout", "unauthorized", "rate_limited", "model_missing", "bad_request", "upstream"
]


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True)
class ChatChunk:
    """One streamed piece: text delta, and/or token usage (usually on the last chunk)."""

    text: str = ""
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class Health:
    status: HealthStatus
    detail: str | None = None


@dataclass(frozen=True)
class GenerationParams:
    max_output_tokens: int
    temperature: float | None = None


class LLMError(Exception):
    """A provider call failed. `kind` drives routing (fallback) and the user-facing message."""

    def __init__(self, provider: str, kind: ErrorKind, detail: str = ""):
        self.provider = provider
        self.kind = kind
        self.detail = detail[:300]
        super().__init__(f"{provider}: {kind}: {self.detail}")


class LLMProvider(Protocol):
    name: str  # adapter id: "ollama" | "openai" | "anthropic"
    locality: Locality
    model: str
    max_context_tokens: int

    def stream_chat(self, messages: list[Message], params: GenerationParams) -> AsyncIterator[ChatChunk]: ...

    async def health(self) -> Health: ...


def error_kind_for_status(status: int) -> ErrorKind:
    if status in (401, 403):
        return "unauthorized"
    if status == 404:
        return "model_missing"
    if status == 429:
        return "rate_limited"
    if 400 <= status < 500:
        return "bad_request"
    return "upstream"


def health_for_status(status: int) -> Health:
    if status == 200:
        return Health("ok")
    if status in (401, 403):
        return Health("unauthorized", f"HTTP {status}")
    if status == 404:
        return Health("model_missing", "model not found")
    return Health("error", f"HTTP {status}")
