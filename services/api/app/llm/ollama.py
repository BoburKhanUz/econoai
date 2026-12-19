"""Ollama adapter (native API: /api/chat NDJSON stream, /api/tags for model presence). Locality: local."""

from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.llm.http import HttpProvider, loads
from app.llm.types import ChatChunk, GenerationParams, Health, LLMError, Message


class OllamaProvider(HttpProvider):
    name = "ollama"
    locality = "local"

    def __init__(self, *, think: bool | None = False, **kw: Any):
        super().__init__(**kw)
        self.think = think  # None = model default; thinking text is never shown to the user

    async def stream_chat(
        self, messages: list[Message], params: GenerationParams
    ) -> AsyncIterator[ChatChunk]:
        options: dict[str, float | int] = {
            "num_predict": params.max_output_tokens,
            # Without num_ctx Ollama silently truncates long prompts to its small default context.
            "num_ctx": self.max_context_tokens,
        }
        if params.temperature is not None:
            options["temperature"] = params.temperature
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "options": options,
        }
        if self.think is not None:
            body["think"] = self.think
        with self.map_errors():
            async with self.client() as c, c.stream("POST", f"{self.base_url}/api/chat", json=body) as resp:
                await self.raise_for_status(resp)
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    obj = loads(self.name, line)
                    if "error" in obj:
                        raise LLMError(self.name, "upstream", str(obj["error"]))
                    text = (obj.get("message") or {}).get("content") or ""
                    if obj.get("done"):
                        yield ChatChunk(
                            text=text,
                            input_tokens=obj.get("prompt_eval_count"),
                            output_tokens=obj.get("eval_count"),
                        )
                        return
                    if text:
                        yield ChatChunk(text=text)
        raise LLMError(self.name, "upstream", "stream ended without done=true")

    async def health(self) -> Health:
        try:
            with self.map_errors():
                async with self.client() as c:
                    resp = await c.get(f"{self.base_url}/api/tags")
        except LLMError as e:
            return Health("unreachable", e.detail)
        if resp.status_code != 200:
            return Health("error", f"HTTP {resp.status_code}")
        try:
            names = {m.get("name") for m in resp.json().get("models", [])}
        except (ValueError, AttributeError, httpx.DecodingError):
            return Health("error", "unexpected /api/tags response")
        wanted = {self.model, f"{self.model}:latest"} if ":" not in self.model else {self.model}
        if names & wanted:
            return Health("ok")
        return Health("model_missing", f"`ollama pull {self.model}` kerak")
