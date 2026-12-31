"""Test-only fake LLM provider (never imported by application code, rule 6)."""

from collections.abc import AsyncIterator

from app.llm.types import ChatChunk, Health, LLMError, Message


class FakeProvider:
    def __init__(
        self,
        name,
        locality,
        *,
        fail_with=None,
        fail_after=None,
        text="javob",
        max_context=10_000,
        respond=None,
    ):
        """`respond(messages) -> str`, when given, produces the reply per call (plan, interpretation)."""
        self.name, self.locality, self.model = name, locality, f"{name}-model"
        self.respond = respond
        self.max_context_tokens = max_context
        self.fail_with, self.fail_after, self.text = fail_with, fail_after, text
        self.calls: list[list[Message]] = []

    async def stream_chat(self, messages, params) -> AsyncIterator[ChatChunk]:
        self.calls.append(messages)
        if self.fail_with:
            raise LLMError(self.name, self.fail_with, "fake")
        text = self.respond(messages) if self.respond else self.text
        for i, ch in enumerate(text):
            if self.fail_after is not None and i == self.fail_after:
                raise LLMError(self.name, "upstream", "cut")
            yield ChatChunk(text=ch)
        yield ChatChunk(input_tokens=1, output_tokens=len(text))

    async def health(self):
        return Health("ok")


class FakeReader:
    """Stands for the full-text reader (app/connectors/fulltext.py): the same pages for every open PDF."""

    def __init__(self, pages, memory=None):
        self.pages = pages
        self.memory = memory

    def readable(self, w):
        return bool(w.pdf_url)

    async def read(self, w):
        from datetime import UTC, datetime

        from app.connectors.fulltext import FullText

        return FullText(w.pdf_url, w.license, self.pages, datetime.now(UTC))
