"""Anthropic Messages API adapter (SSE stream). Locality: cloud."""

from collections.abc import AsyncIterator
from typing import Any

from app.llm.http import HttpProvider, iter_sse, loads
from app.llm.types import ChatChunk, GenerationParams, Health, LLMError, Message, health_for_status

API_VERSION = "2023-06-01"


class AnthropicProvider(HttpProvider):
    name = "anthropic"
    locality = "cloud"

    def __init__(self, *, api_key: str, **kw: Any):
        super().__init__(**kw)
        self._api_key = api_key

    def headers(self) -> dict[str, str]:
        return {"x-api-key": self._api_key, "anthropic-version": API_VERSION}

    async def stream_chat(
        self, messages: list[Message], params: GenerationParams
    ) -> AsyncIterator[ChatChunk]:
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": params.max_output_tokens,
            "messages": [{"role": m.role, "content": m.content} for m in messages if m.role != "system"],
            "stream": True,
        }
        if system:
            body["system"] = system
        if params.temperature is not None:
            body["temperature"] = params.temperature
        input_tokens: int | None = None
        with self.map_errors():
            async with (
                self.client() as c,
                c.stream("POST", f"{self.base_url}/v1/messages", json=body) as resp,
            ):
                await self.raise_for_status(resp)
                async for event, data in iter_sse(self.lines(resp)):
                    obj = loads(self.name, data)
                    kind = obj.get("type") or event
                    if kind == "message_start":
                        input_tokens = ((obj.get("message") or {}).get("usage") or {}).get("input_tokens")
                    elif kind == "content_block_delta":
                        delta = obj.get("delta") or {}
                        if delta.get("type") == "text_delta" and delta.get("text"):
                            yield ChatChunk(text=delta["text"])
                    elif kind == "message_delta":
                        out = (obj.get("usage") or {}).get("output_tokens")
                        yield ChatChunk(input_tokens=input_tokens, output_tokens=out)
                    elif kind == "message_stop":
                        return
                    elif kind == "error":
                        err = obj.get("error") or {}
                        etype = err.get("type", "")
                        ek = (
                            "rate_limited"
                            if etype in ("rate_limit_error", "overloaded_error")
                            else "upstream"
                        )
                        raise LLMError(self.name, ek, f"{etype}: {err.get('message', '')}")
        raise LLMError(self.name, "upstream", "stream ended without message_stop")

    async def health(self) -> Health:
        try:
            with self.map_errors():
                async with self.client() as c:
                    resp = await c.get(f"{self.base_url}/v1/models/{self.model}")
        except LLMError as e:
            return Health("unreachable", e.detail)
        return health_for_status(resp.status_code)
