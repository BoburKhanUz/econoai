"""Turn parsed document blocks into retrievable chunks that keep section headings and page numbers."""

import re
from dataclasses import dataclass, field
from itertools import groupby
from typing import Literal

from app.journals.collection import Article, owners

BlockKind = Literal["heading", "text", "table"]
_APOSTROPHES = re.compile(r"[‘’ʻʼ`'´]")
_NON_WORD = re.compile(r"[^\w\s.,%-]+", re.UNICODE)


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    text: str
    page: int | None


@dataclass
class Chunk:
    kind: Literal["text", "table"]
    heading: str
    content: str
    page_from: int | None
    page_to: int | None
    pages: list[int] = field(default_factory=list)
    article: Article | None = None  # of a collection of papers (ADR-048)


def normalize_for_search(text: str) -> str:
    """Lower-case and drop apostrophe variants so o‘, o', oʻ match each other in full-text search."""
    return _NON_WORD.sub(" ", _APOSTROPHES.sub("", text.lower()))


_HEADING_END = re.compile(r"[.,;:!?…)\]»\"]$")


def promote_headings(blocks: list[Block], max_chars: int = 80, max_words: int = 8) -> list[Block]:
    """Docling sometimes labels short section titles as plain text. Treat a short line that starts with a
    capital letter or a number, has no sentence punctuation at the end and is followed by body text
    or a table as a heading. Existing headings and the text itself are never changed."""
    out = list(blocks)
    for i, b in enumerate(blocks):
        if b.kind != "text" or i + 1 >= len(blocks) or blocks[i + 1].kind == "heading":
            continue
        t = b.text.strip()
        if (
            0 < len(t) <= max_chars
            and len(t.split()) <= max_words
            and (t[0].isupper() or t[0].isdigit())
            and not _HEADING_END.search(t)
            and any(ch.isalpha() for ch in t)
        ):
            out[i] = Block("heading", t, b.page)
    return out


def _split_long(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    parts, start = [], 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):
            cut = max(text.rfind(". ", start, end), text.rfind("\n", start, end))
            if cut > start + max_chars // 2:
                end = cut + 1
        parts.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [p for p in parts if p]


def chunk_blocks(blocks: list[Block], max_chars: int = 1500, overlap: int = 200) -> list[Chunk]:
    """Headings start a new chunk and label the following text; tables are always their own chunk."""
    chunks: list[Chunk] = []
    heading = ""
    buf: list[str] = []
    pages: list[int] = []

    def flush() -> None:
        nonlocal buf, pages
        text = "\n".join(buf).strip()
        if text:
            for piece in _split_long(text, max_chars, overlap):
                chunks.append(_make("text", heading, piece, pages))
        buf, pages = [], []

    for b in blocks:
        t = b.text.strip()
        if not t:
            continue
        if b.kind == "heading":
            flush()
            heading = t[:300]
            continue
        if b.kind == "table":
            flush()
            chunks.append(_make("table", heading, t, [b.page] if b.page else []))
            continue
        if buf and sum(len(x) for x in buf) + len(t) > max_chars:
            flush()
        buf.append(t)
        if b.page and b.page not in pages:
            pages.append(b.page)
    flush()
    return chunks


def chunk_collection(
    blocks: list[Block], articles: list[Article], max_chars: int = 1500, overlap: int = 200
) -> list[Chunk]:
    """Like `chunk_blocks`, but no part holds the words of two authors, and each knows its article."""
    whose = owners(articles, [(b.text, b.page) for b in blocks])
    out = []
    for _, group in groupby(zip(blocks, whose, strict=True), key=lambda x: id(x[1])):
        members = list(group)
        for c in chunk_blocks([b for b, _ in members], max_chars, overlap):
            c.article = members[0][1]
            out.append(c)
    return out


def _make(kind, heading: str, content: str, pages: list[int]) -> Chunk:
    ps = sorted(p for p in pages if p)
    return Chunk(
        kind=kind,
        heading=heading,
        content=content,
        page_from=ps[0] if ps else None,
        page_to=ps[-1] if ps else None,
        pages=ps,
    )
