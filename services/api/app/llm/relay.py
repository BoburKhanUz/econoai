"""Routed LLM stream with SSE keep-alive pings, shared by the streaming endpoints."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from app.chat.sse import SSE_PING
from app.llm.router import RoutePlan, stream_routed
from app.llm.runtime import LLMRuntime
from app.llm.types import GenerationParams, Message

KEEPALIVE_SECONDS = 15.0
_END = object()


async def relay(
    plan: RoutePlan,
    messages: list[Message],
    runtime: LLMRuntime,
    keepalive: float = KEEPALIVE_SECONDS,
    params: GenerationParams | None = None,
) -> AsyncIterator[Any]:
    """Yields SSE_PING strings, Started, ChatChunk, or the exception that ended the stream.
    `params` defaults to the runtime's generation settings."""
    queue: asyncio.Queue[Any] = asyncio.Queue()

    async def produce() -> None:
        try:
            async for item in stream_routed(plan, messages, params or runtime.params(), runtime.book):
                queue.put_nowait(item)
        except Exception as e:  # noqa: BLE001 - forwarded to the consumer
            queue.put_nowait(e)
            return
        queue.put_nowait(_END)

    task = asyncio.create_task(produce())
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=keepalive)
            except TimeoutError:
                yield SSE_PING
                continue
            if item is _END:
                return
            yield item
    finally:
        task.cancel()
