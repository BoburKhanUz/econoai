"""Shared HTTP plumbing for adapters: client creation, error mapping, SSE parsing."""

import json
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import httpx

from app.llm.types import LLMError, Locality, error_kind_for_status


@dataclass(frozen=True)
class Timeouts:
    connect: float = 5.0
    read: float = 120.0


class HttpProvider:
    """Base for HTTP adapters. `transport` is injectable so unit tests never touch the network."""

    name: str = "base"
    locality: Locality = "cloud"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        max_context_tokens: int,
        timeouts: Timeouts | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.max_context_tokens = max_context_tokens
        self._timeouts = timeouts or Timeouts()
        self._transport = transport

    def client(self) -> httpx.AsyncClient:
        t = self._timeouts
        return httpx.AsyncClient(
            transport=self._transport,
            timeout=httpx.Timeout(t.read, connect=t.connect),
            headers=self.headers(),
            # A local model server must never be reached through an outbound proxy.
            trust_env=self.locality == "cloud",
        )

    def headers(self) -> dict[str, str]:
        return {}

    @contextmanager
    def map_errors(self) -> Iterator[None]:
        try:
            yield
        except LLMError:
            raise
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.PoolTimeout) as e:
            raise LLMError(self.name, "unreachable", type(e).__name__) from e
        except httpx.HTTPError as e:
            raise LLMError(self.name, "upstream", type(e).__name__) from e

    async def raise_for_status(self, resp: httpx.Response) -> None:
        if resp.status_code >= 400:
            body = (await resp.aread()).decode("utf-8", errors="replace")
            raise LLMError(
                self.name, error_kind_for_status(resp.status_code), f"HTTP {resp.status_code}: {body}"
            )


async def iter_sse(resp: httpx.Response) -> AsyncIterator[tuple[str | None, str]]:
    """Yield (event, data) pairs from a text/event-stream response (WHATWG SSE framing)."""
    event: str | None = None
    data: list[str] = []
    async for line in resp.aiter_lines():
        if line == "":
            if data:
                yield event, "\n".join(data)
            event, data = None, []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if field == "event":
            event = value
        elif field == "data":
            data.append(value)
    if data:
        yield event, "\n".join(data)


def loads(provider: str, raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise LLMError(provider, "upstream", f"invalid JSON in stream: {raw[:80]}") from e
