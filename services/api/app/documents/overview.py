"""Questions about a document as a whole: «Hujjatning qisqacha mazmunini ber», «Bu kitob nima haqida?».

Searching such words finds noise: none of them says what to look for (in a real 106-page book they found an
air-pollution chart and a table of crops, 2026-12-29). The answer is written from the document's own summary:
its summary sections, else its introduction and conclusion, else its beginning.
"""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import zip_longest

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import DocumentChunk
from app.documents.chunker import normalize_for_search

_WORD = re.compile(r"\w+")
# What is asked about the whole: at least one of these ...
_SUBJECT = re.compile(
    r"mazmun\w*|annotatsiya\w*|rezyume\w*|nima|raqam(?:lar)?(?:i|ni|ini)?|summary|summarize|numbers|figures|about|"
    r"содержание|резюме|цифры|о"
)
# ... and nothing besides words like these: one more word is a topic, and then the question is searched.
_FILLER = re.compile(
    r"(?:hujjat|kitob|maqola|matn|fayl|asar)(?:lar)?(?:im)?(?:ning|da|dagi|ni|dan)?|haqida|togrisida|qanday|qanaqa|qaysi|"
    r"nima(?:lar)?|unda|undagi|uning|ular\w*|bu|shu|ushbu|bor|bormi|qisqa(?:cha)?|umumiy|asosiy|muhim|eng|ber|bering|"
    r"ayt|aytib|ayting|tushuntir|tushuntiring|yoz|yozib|yozing|keltirilgan|keltir|keltiring|yozilgan|deyilgan|"
    r"iltimos|menga|the|this|that|a|an|of|is|are|what|which|give|me|please|short|brief|key|main|important|"
    r"document|book|article|paper|there|in|it|"
    r"это|эта|этот|чем|о|в|кратко|краткое|дай|какие|главные|важные|есть|книга|книги|документ|документа|"
    r"документе|книге|статья|статьи"
)
_NUMBERS = re.compile(r"raqam\w*|numbers|figures|цифры")
_SUMMARY = re.compile(
    r"^\W*(?:[0-9ivx]+[.)]?\s+)?(?:(?:executive|brief)\s+)?(?:summary|abstract|annotatsiya|annotation|rezyume|"
    r"qisqacha\s+(?:mazmuni?|bayoni?)|аннотация|резюме|краткое\s+содержание|реферат)\W*$"
)
# An article often has no heading over its abstract: the text itself begins with the word.
_SUMMARY_TEXT = re.compile(r"^\W*(?:annotatsiya|abstract|annotation|аннотация|резюме)\b")
_ENDS = re.compile(
    r"^\W*(?:(?:[0-9ivx]+[.)]?|chapter\s+\w+|\w+\s+bob)\s+)?(?:introduction|conclusions?|kirish|xulosa(?:lar)?"
    r"(?:\s+va\s+(?:tavsiya|taklif)lar)?|введение|заключение|выводы)\W*$"
)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_YEAR = re.compile(r"(?:19|20)\d\d")


def is_overview_question(question: str) -> bool:
    words = _WORD.findall(normalize_for_search(question))
    return any(_SUBJECT.fullmatch(w) for w in words) and all(
        _SUBJECT.fullmatch(w) or _FILLER.fullmatch(w) for w in words
    )


@dataclass(frozen=True)
class _Piece:
    id: int
    heading: str
    numbers: int
    abstract: bool = False  # begins with «Annotatsiya: …»


def _of_document(pieces: list[_Piece], k: int, numbers: bool) -> list[int]:
    pool = [p for p in pieces if _SUMMARY.match(p.heading) or p.abstract]
    pool = pool or [p for p in pieces if _ENDS.match(p.heading)]
    pool = pool or pieces[: 2 * k]
    if numbers:
        rich = sorted((p for p in pool if p.numbers), key=lambda p: -p.numbers)[:k]
        pool = [p for p in pool if p in rich]  # back in the order of the document
    return [p.id for p in pool[:k]]


def overview_chunks(
    db: Session, document_ids: Sequence[uuid.UUID], question: str, k: int, skip: set[int]
) -> list[int]:
    """Chunks to answer a question about the whole from; with several documents each gets its turn."""
    numbers = any(_NUMBERS.fullmatch(w) for w in _WORD.findall(normalize_for_search(question)))
    by_document: dict[uuid.UUID, list[_Piece]] = {i: [] for i in document_ids}
    rows = db.execute(
        select(DocumentChunk.id, DocumentChunk.document_id, DocumentChunk.heading, DocumentChunk.content)
        .where(DocumentChunk.document_id.in_(document_ids))
        .order_by(DocumentChunk.document_id, DocumentChunk.ord)
    )
    for cid, doc_id, heading, content in rows:
        if cid not in skip:
            found = {n for n in _NUMBER.findall(content) if not _YEAR.fullmatch(n)}
            abstract = bool(_SUMMARY_TEXT.match(normalize_for_search(content[:60])))
            by_document[doc_id].append(_Piece(cid, normalize_for_search(heading), len(found), abstract))
    turns = zip_longest(*(_of_document(p, k, numbers) for p in by_document.values()))
    return [cid for turn in turns for cid in turn if cid is not None][:k]
