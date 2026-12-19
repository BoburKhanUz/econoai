"""Literature review from saved works (stage 4, P1).

The LLM only writes prose from the numbered titles/abstracts it is given; the code then checks it (rule 11):
- every [n] marker must point to one of the given sources;
- every substantive paragraph must carry at least one marker;
- every number must occur in the sources' metadata/abstracts or the topic (rule 10, `numbers.check_numbers`).
The check is recomputed from the text whenever a review is put into a report, so a stored or edited text
can never carry a stale "verified" status.
"""

import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.analysis.numbers import check_numbers
from app.chat import prompts as chat_prompts
from app.chat.sse import sse_event
from app.db.models import SavedWork
from app.llm.privacy import detect_sensitive
from app.llm.relay import relay
from app.llm.router import NoProviderAvailable, Started, plan_route
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, LLMError, Message
from app.references import service as library
from app.references.model import Reference

log = logging.getLogger(__name__)
MIN_WORKS, MAX_WORKS = 2, 20
ABSTRACT_CHARS = 1500
MIN_PARAGRAPH_CHARS = 120
MARKER = re.compile(r"\[(\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\]")

SYSTEM = """Siz iqtisodiyot bo‘yicha ilmiy adabiyotlar sharhini o‘zbek tilida (lotin yozuvida) yozasiz.
Qoidalar:
1. Faqat quyida raqamlangan manbalarning sarlavhasi va annotatsiyasidagi ma’lumotlardan foydalaning.
   O‘zingizdan fakt, raqam, muallif yoki manba qo‘shmang.
2. Har bir da’vodan keyin manba raqamini kvadrat qavsda yozing: [1] yoki [2, 3].
   Ro‘yxatda yo‘q raqamni ishlatmang.
3. Raqamlarni (foiz, koeffitsient, yil) faqat annotatsiyada bo‘lsa va aynan o‘sha ko‘rinishda keltiring.
4. Annotatsiyasi yo‘q manba haqida faqat sarlavhasidan kelib chiqib, ehtiyotkorlik bilan yozing.
5. Tuzilishi: qisqa kirish; asosiy yo‘nalishlar (mavzular bo‘yicha guruhlab); manbalar orasidagi
   o‘xshashlik va farqlar; aniqlangan bo‘shliqlar va keyingi tadqiqot uchun savollar.
6. 3–6 xatboshi, sarlavhalarsiz yoki qisqa sarlavhalar bilan. Adabiyotlar ro‘yxatini yozmang —
   uni dastur o‘zi qo‘shadi."""


class ReviewError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class Source:
    n: int
    id: str
    reference: Reference
    abstract: str | None


@dataclass
class PreparedReview:
    topic: str
    sources: list[Source]
    sensitive: bool
    findings: list[str] = field(default_factory=list)


def expand_marker(body: str) -> list[int]:
    """'1, 3–5' -> [1, 3, 4, 5]."""
    out: list[int] = []
    for part in re.split(r"\s*[,;]\s*", body.strip()):
        m = re.fullmatch(r"(\d+)\s*[–-]\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            out.extend(range(a, b + 1) if 0 < b - a <= 50 else [a, b])
        elif part.isdigit():
            out.append(int(part))
    return out


def source_line(s: Source) -> str:
    r = s.reference
    authors = ", ".join(a.family for a in r.authors[:3]) + (" va boshq." if len(r.authors) > 3 else "")
    head = f"[{s.n}] {r.full_title()}"
    meta = "; ".join(x for x in (authors, str(r.year) if r.year else "", r.container or "") if x)
    abstract = (s.abstract or "").strip()
    if len(abstract) > ABSTRACT_CHARS:
        abstract = abstract[:ABSTRACT_CHARS].rsplit(" ", 1)[0] + " …"
    return f"{head}\n{meta}\nAnnotatsiya: {abstract or '(annotatsiya yo‘q)'}"


def review_messages(p: PreparedReview) -> list[Message]:
    topic = f"Sharh mavzusi: {p.topic}\n\n" if p.topic else ""
    sources = "\n\n".join(source_line(s) for s in p.sources)
    return [
        Message("system", SYSTEM),
        Message(
            "user", f"{topic}Manbalar:\n\n{sources}\n\nShu manbalar asosida adabiyotlar sharhini yozing."
        ),
    ]


def context_texts(p: PreparedReview) -> list[str]:
    out = [p.topic]
    for s in p.sources:
        r = s.reference
        out += [
            r.full_title(),
            s.abstract or "",
            str(r.year or ""),
            r.volume or "",
            r.issue or "",
            r.pages or "",
        ]
    return out


def check_review(text: str, n_sources: int, contexts: list[str]) -> dict[str, Any]:
    cited: set[int] = set()
    invalid: list[str] = []
    for m in MARKER.finditer(text):
        nums = expand_marker(m.group(1))
        bad = [n for n in nums if not 1 <= n <= n_sources]
        if bad:
            invalid.append(m.group(0))
        cited.update(n for n in nums if 1 <= n <= n_sources)
    uncited_paragraphs = []
    for para in re.split(r"\n\s*\n", text.strip()):
        flat = " ".join(para.split())
        if len(flat) >= MIN_PARAGRAPH_CHARS and not MARKER.search(flat) and not flat.startswith("#"):
            uncited_paragraphs.append(flat[:80] + ("…" if len(flat) > 80 else ""))
    numbers = check_numbers(MARKER.sub(" ", text), [], contexts)
    return {
        "sources": n_sources,
        "cited": sorted(cited),
        "uncited_sources": [n for n in range(1, n_sources + 1) if n not in cited],
        "invalid_markers": list(dict.fromkeys(invalid)),
        "paragraphs_without_citation": uncited_paragraphs,
        "numbers": numbers.as_dict(),
        # A review that cites none of its sources cannot be traced back to them, however short it is.
        "no_citations": not cited,
        "ok": bool(cited) and not invalid and not uncited_paragraphs and not numbers.unverified,
    }


def load_sources(db: Session, user_id: int, work_ids: list[uuid.UUID]) -> list[Source]:
    ids = list(dict.fromkeys(work_ids))
    try:
        rows: list[SavedWork] = library.get_many(db, user_id, ids)
    except library.LibraryError as e:
        raise ReviewError(e.status, e.detail) from e
    return [
        Source(n=i, id=str(r.id), reference=library.reference_of(r), abstract=library.abstract_of(r))
        for i, r in enumerate(rows, start=1)
    ]


def prepare(db: Session, user_id: int, work_ids: list[uuid.UUID], topic: str) -> PreparedReview:
    ids = list(dict.fromkeys(work_ids))
    if not MIN_WORKS <= len(ids) <= MAX_WORKS:
        raise ReviewError(422, f"Sharh uchun {MIN_WORKS} tadan {MAX_WORKS} tagacha manba tanlang.")
    sources = load_sources(db, user_id, ids)
    if not any(s.abstract for s in sources):
        raise ReviewError(
            422,
            "Tanlangan manbalarning hech birida annotatsiya yo‘q — sharh faqat sarlavhalardan yozilmaydi. "
            "Annotatsiyasi bor manbalarni tanlang.",
        )
    findings = detect_sensitive(topic) if topic else []
    return PreparedReview(
        topic=topic.strip(),
        sources=sources,
        sensitive=bool(findings),
        findings=[f.label_uz for f in findings],
    )


def _error(code: str, message: str) -> str:
    return sse_event("error", {"code": code, "message": message})


async def stream_review(p: PreparedReview, runtime: LLMRuntime) -> AsyncIterator[str]:
    started = time.monotonic()
    yield sse_event(
        "meta",
        {
            "local_only": p.sensitive,
            "privacy_findings": p.findings,
            "sources": [
                {
                    "n": s.n,
                    "id": s.id,
                    "title": s.reference.full_title(),
                    "year": s.reference.year,
                    "has_abstract": bool(s.abstract),
                }
                for s in p.sources
            ],
        },
    )
    plan = plan_route(
        runtime.providers,
        runtime.settings,
        runtime.book,
        conversation_local_only=False,
        sensitive_detected=p.sensitive,
    )
    text: list[str] = []
    provider = None
    async for item in relay(plan, review_messages(p), runtime):
        if isinstance(item, str):
            yield item
        elif isinstance(item, Started):
            provider = item.provider
            yield sse_event(
                "start", {"provider": provider.name, "model": provider.model, "locality": provider.locality}
            )
        elif isinstance(item, ChatChunk):
            if item.text:
                text.append(item.text)
                yield sse_event("delta", {"text": item.text})
        elif isinstance(item, NoProviderAvailable):
            code, message = chat_prompts.no_provider_message(
                item.plan.local_only, [(x.provider, x.kind) for x in item.errors]
            )
            yield _error(code, message.replace("Bu suhbat maxfiy", "Sharh mavzusida maxfiy ma’lumot bor"))
            return
        elif isinstance(item, LLMError):
            kind = chat_prompts.ERROR_KIND_UZ.get(item.kind, item.kind)
            yield _error("stream_interrupted", f"Sharh uzilib qoldi ({item.provider}: {kind}).")
            return
        else:
            log.exception("references.review: unexpected error", exc_info=item)
            yield _error("internal", "Ichki xatolik yuz berdi.")
            return
    answer = "".join(text)
    check = check_review(answer, len(p.sources), context_texts(p))
    yield sse_event(
        "done",
        {
            "check": check,
            "llm": {
                "provider": provider.name if provider else None,
                "model": provider.model if provider else None,
                "locality": provider.locality if provider else None,
            },
            "latency_ms": int((time.monotonic() - started) * 1000),
        },
    )
