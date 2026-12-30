"""OpenAI Chat Completions adapter (SSE stream). Also works with OpenAI-compatible endpoints via base_url.

Locality: cloud. Pointing it at a self-hosted server does not make it "local" for privacy routing.
"""

from collections.abc import AsyncIterator
from typing import Any

from app.llm.http import HttpProvider, iter_sse, loads
from app.llm.types import ChatChunk, GenerationParams, Health, LLMError, Message, health_for_status


class OpenAIProvider(HttpProvider):
    name = "openai"
    locality = "cloud"

    def __init__(self, *, api_key: str, **kw: Any):
        super().__init__(**kw)
        self._api_key = api_key

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"}

    async def stream_chat(
        self, messages: list[Message], params: GenerationParams
    ) -> AsyncIterator[ChatChunk]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "stream_options": {"include_usage": True},
            "max_completion_tokens": params.max_output_tokens,
        }
        if params.temperature is not None:
            body["temperature"] = params.temperature
        finished = False
        with self.map_errors():
            async with (
                self.client() as c,
                c.stream("POST", f"{self.base_url}/chat/completions", json=body) as resp,
            ):
                await self.raise_for_status(resp)
                async for _event, data in iter_sse(self.lines(resp)):
                    if data == "[DONE]":
                        finished = True
                        break
                    obj = loads(self.name, data)
                    if "error" in obj:
                        raise LLMError(self.name, "upstream", str(obj["error"]))
                    usage = obj.get("usage")
                    text = ""
                    for choice in obj.get("choices") or []:
                        text += (choice.get("delta") or {}).get("content") or ""
                        if choice.get("finish_reason"):
                            finished = True
                    if text or usage:
                        yield ChatChunk(
                            text=text,
                            input_tokens=(usage or {}).get("prompt_tokens"),
                            output_tokens=(usage or {}).get("completion_tokens"),
                        )
        if not finished:
            raise LLMError(self.name, "upstream", "stream ended unexpectedly")

    async def health(self) -> Health:
        try:
            with self.map_errors():
                async with self.client() as c:
                    resp = await c.get(f"{self.base_url}/models/{self.model}")
                    if resp.status_code == 404:
                        # OpenAI-compatible services (e.g. OpenRouter) may only have the list
                        listed = await c.get(f"{self.base_url}/models")
                        if listed.status_code == 200 and any(
                            m.get("id") == self.model for m in listed.json().get("data", [])
                        ):
                            resp = listed
        except LLMError as e:
            return Health("unreachable", e.detail)
        except ValueError:
            return Health("unreachable", "models list is not JSON")
        return health_for_status(resp.status_code)
