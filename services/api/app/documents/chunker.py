"""Turn parsed document blocks into retrievable chunks that keep section headings and page numbers."""

import re
from dataclasses import dataclass, field
from typing import Literal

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


def normalize_for_search(text: str) -> str:
    """Lower-case and drop apostrophe variants so o‘, o', oʻ match each other in full-text search."""
    return _NON_WORD.sub(" ", _APOSTROPHES.sub("", text.lower()))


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
