"""Shared HTTP plumbing for adapters: client creation, error mapping, SSE parsing.

Two read timeouts (see `Timeouts`): waiting for the FIRST data of a reply includes waiting in the model
server's queue (Ollama runs one request at a time on a small GPU/CPU), loading the model and reading the
prompt, so it gets the longer `first_token` budget. Once text flows, a gap longer than `read` means the
stream stalled.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import httpx

from app.llm.types import LLMError, Locality, error_kind_for_status

log = logging.getLogger(__name__)

# Contract (relied on by app/research/streaming.py): a read timeout is LLMError(kind="timeout",
# detail=READ_TIMEOUT_DETAIL) whether no first data came within `first_token` (httpx.ReadTimeout) or a
# stream that had started stalled for longer than `read`. Connect/pool timeouts stay "unreachable".
READ_TIMEOUT_DETAIL = "ReadTimeout"


@dataclass(frozen=True)
class Timeouts:
    connect: float = 5.0
    read: float = 120.0  # longest gap between two pieces of a reply that is already streaming
    first_token: float = 300.0  # longest wait for the first data (queue + model load + prompt)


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
            # httpx's read timeout covers the wait for the headers and the first data; the shorter
            # mid-stream limit is enforced by `lines()`.
            timeout=httpx.Timeout(max(t.read, t.first_token), connect=t.connect),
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
        except httpx.ReadTimeout as e:
            raise LLMError(self.name, "timeout", READ_TIMEOUT_DETAIL) from e
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as e:
            raise LLMError(self.name, "unreachable", type(e).__name__) from e
        except httpx.HTTPError as e:
            raise LLMError(self.name, "upstream", type(e).__name__) from e

    async def lines(self, resp: httpx.Response) -> AsyncIterator[str]:
        """Response lines; after the first one, at most `Timeouts.read` seconds may pass between two.

        asyncio.timeout keeps the read in the current task (the httpx stream never changes task)."""
        it = resp.aiter_lines().__aiter__()
        stall: float | None = None  # no extra limit before the first line: the client timeout applies
        while True:
            try:
                async with asyncio.timeout(stall):
                    line = await it.__anext__()
            except StopAsyncIteration:
                return
            except TimeoutError as e:
                log.warning("%s: stream stalled, no data for %.0f s", self.name, stall)
                raise LLMError(self.name, "timeout", READ_TIMEOUT_DETAIL) from e
            stall = self._timeouts.read
            yield line

    async def raise_for_status(self, resp: httpx.Response) -> None:
        if resp.status_code >= 400:
            body = (await resp.aread()).decode("utf-8", errors="replace")
            raise LLMError(
                self.name, error_kind_for_status(resp.status_code), f"HTTP {resp.status_code}: {body}"
            )


async def iter_sse(lines: AsyncIterator[str]) -> AsyncIterator[tuple[str | None, str]]:
    """Yield (event, data) pairs from the lines of a text/event-stream response (WHATWG SSE framing)."""
    event: str | None = None
    data: list[str] = []
    async for line in lines:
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
