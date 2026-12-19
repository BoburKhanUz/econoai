"""Test-only fake LLM provider (never imported by application code, rule 6)."""

from collections.abc import AsyncIterator

from app.llm.types import ChatChunk, Health, LLMError, Message


class FakeProvider:
    def __init__(self, name, locality, *, fail_with=None, fail_after=None, text="javob", max_context=10_000):
        self.name, self.locality, self.model = name, locality, f"{name}-model"
        self.max_context_tokens = max_context
        self.fail_with, self.fail_after, self.text = fail_with, fail_after, text
        self.calls: list[list[Message]] = []

    async def stream_chat(self, messages, params) -> AsyncIterator[ChatChunk]:
        self.calls.append(messages)
        if self.fail_with:
            raise LLMError(self.name, self.fail_with, "fake")
        for i, ch in enumerate(self.text):
            if self.fail_after is not None and i == self.fail_after:
                raise LLMError(self.name, "upstream", "cut")
            yield ChatChunk(text=ch)
        yield ChatChunk(input_tokens=1, output_tokens=len(self.text))

    async def health(self):
        return Health("ok")
