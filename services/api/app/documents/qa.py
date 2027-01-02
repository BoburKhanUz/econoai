"""Question answering over the user's documents with numbered citations (not persisted in the MVP).

Flow: hybrid retrieval -> numbered sources [n] (title, section, page) -> routed LLM stream.
Privacy (ADR-009/011): a confidential document among the sources, or sensitive data in the question,
makes the request local-only. The LLM is told to cite [n]; which [n] it actually used is checked in code:
markers outside the retrieved chunks are reported as invalid, and every number of the answer must occur in
the retrieved chunks or the question (rule 10, `numbers.check_numbers`) — otherwise it is reported unverified.
"""

import asyncio
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.numbers import check_numbers
from app.chat import prompts as chat_prompts
from app.chat.sse import SSE_PING, sse_event
from app.db.models import Document, DocumentChunk
from app.documents.chunker import normalize_for_search
from app.documents.embeddings import EmbeddingError, OllamaEmbedder
from app.documents.service import DocumentError, Retrieved, readable_by, retrieve
from app.llm.privacy import detect_sensitive
from app.llm.router import NoProviderAvailable, RoutePlan, Started, plan_route, stream_routed
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, LLMError, Message
from app.references.review import MARKER, expand_marker

log = logging.getLogger(__name__)
KEEPALIVE_SECONDS = 15.0
EXCERPT_CHARS = 300
NOT_FOUND_CHARS = 300
_END = object()

SYSTEM_PROMPT = (
    """Siz EconoAI hujjat tahlili yordamchisisiz. Foydalanuvchi yuklagan hujjatlardan olingan
raqamlangan parchalar ([1], [2], ...) asosida savolga javob berasiz.

Qoidalar:
1. Faqat berilgan parchalardagi ma’lumotdan foydalaning. Umumiy bilimingizdan fakt qo‘shmang.
2. Har bir da’vo yoki raqamdan keyin manba raqamini kvadrat qavsda yozing, masalan: «... o‘sdi [2].»
3. Raqamlarni parchadagidek aynan keltiring; o‘zingiz hisoblamang va o‘ylab topmang.
   Yo‘nalishni ham o‘zgartirmang: parchada «ko‘p» yoki «oshadi» deyilgan bo‘lsa, sizga g‘alati tuyulsa ham,
   «kam» yoki «kamayadi» deb yozmang.
4. Avval parchalar savol mavzusi haqida ekanini tekshiring:
   - mavzu boshqa bo‘lsa, faqat «Yuklangan hujjatlarda bu savolga javob topilmadi» deb yozing va to‘xtang,
     parchalarda nima borligini sanamang;
   - mavzu o‘sha, lekin aynan so‘ralgan narsa yo‘q bo‘lsa (masalan, boshqa tadqiqot usullari bor), buni bir
     gapda ayting va shu mavzudagi yaqin ma’lumotni manba raqami bilan 1–3 gapda yozing.
5. Javob bor bo‘lsa, uni to‘liq va aniq yozing:
   - savolga 1–2 gapda to‘g‘ridan-to‘g‘ri javob;
   - 2–5 ta band: qalin nom va 1–3 gap tushuntirish. Raqam, davr, usul va sabab parchada bo‘lsa, ayting.
     Bir-biriga yaqin fikrlarni bitta bandga birlashtiring, uzun ro‘yxatni bitta gapda sanang;
   - faqat savolga javob beradigan narsani yozing, parchani ko‘chirmang, bir fikrni ikki marta aytmang.
6. Foydalanuvchi boshqa tilni so‘ramasa, o‘zbek tilida (lotin yozuvida) yozing."""
    + chat_prompts.STYLE
)

# A question that did not ask for the documents (ADR-049): what the model knows itself may complete it,
# under a heading of its own, so the reader sees what a source stands behind and what not.
EXTRA_HEADING = "Umumiy bilimdan qo‘shimcha"
_ONLY_PASSAGES = (
    "1. Faqat berilgan parchalardagi ma’lumotdan foydalaning. Umumiy bilimingizdan fakt qo‘shmang."
)
_TWO_PARTS = f"""1. Javob ikki qismdan iborat:
   - asosiy qism: faqat berilgan parchalardagi ma’lumot, har da’vodan keyin manba raqami;
   - oxirida «**{EXTRA_HEADING}**» sarlavhasi va 2–4 gap: parchalarda yo‘q, lekin mavzuni tushunishga
     yordam beradigan izoh yoki sodda misol. Bu qismda manba raqami, statistika, sana va muallif nomi
     bo‘lmasin, asosiy qismdagi fikr takrorlanmasin."""
_NEAR = """\
   - mavzu o‘sha, lekin aynan so‘ralgan narsa yo‘q bo‘lsa (masalan, boshqa tadqiqot usullari bor), buni bir
     gapda ayting va shu mavzudagi yaqin ma’lumotni manba raqami bilan 1–3 gapda yozing."""
_ANSWER_OR_NOTHING = (
    "   - mavzu yaqin, lekin parchalarda savolning o‘ziga javob bo‘lmasa ham, faqat shu gapni yozing va "
    "to‘xtang."
)
WITH_KNOWLEDGE = SYSTEM_PROMPT.replace(_ONLY_PASSAGES, _TWO_PARTS).replace(_NEAR, _ANSWER_OR_NOTHING)

NO_DOCS = "Savol berish uchun avval hujjat (PDF yoki DOCX) yuklang va tahlil tugashini kuting."
NO_MATCH = "Yuklangan hujjatlarda bu savolga mos parcha topilmadi. Savolni boshqa so‘zlar bilan bering."


def page_label(r: Retrieved | DocumentChunk) -> str:
    if r.page_from is None:
        return ""
    if r.page_to is None or r.page_to == r.page_from:
        return f"{r.page_from}-bet"
    return f"{r.page_from}–{r.page_to}-betlar"


def article_label(article: dict[str, Any] | None) -> str:
    """«Karimov A., Aliyev B. Title» for a part of a collection."""
    if not article:
        return ""
    names = article["authors"]
    shown = ", ".join(names[:3]) + (" va b." if len(names) > 3 else "")
    return f"{shown}. {article['title']}"


def source_out(n: int, r: Retrieved) -> dict[str, Any]:
    excerpt = r.content if len(r.content) <= EXCERPT_CHARS else r.content[:EXCERPT_CHARS].rstrip() + "…"
    return {
        "n": n,
        "chunk_id": r.chunk_id,
        "document_id": str(r.document_id),
        "document_title": r.document_title,
        "article": r.article,
        "heading": r.heading,
        "page_from": r.page_from,
        "page_to": r.page_to,
        "page_label": page_label(r),
        "kind": r.kind,
        "excerpt": excerpt,
    }


def build_messages(question: str, hits: list[Retrieved], knowledge: bool = False) -> list[Message]:
    parts = []
    for n, r in enumerate(hits, 1):
        where = ", ".join(
            x
            for x in (
                article_label(r.article) and f"maqola: {article_label(r.article)}",
                f"«{r.document_title}»",
                r.heading and f"bo‘lim: {r.heading}",
                page_label(r),
            )
            if x
        )
        parts.append(f"[{n}] {where}\n{r.content}")
    user = "Parchalar:\n\n" + "\n\n".join(parts) + f"\n\nSavol: {question}"
    return [Message("system", WITH_KNOWLEDGE if knowledge else SYSTEM_PROMPT), Message("user", user)]


def cited_numbers(answer: str, n_sources: int) -> list[int]:
    """Valid source numbers used in the answer: [2], [1, 3] and ranges [1–3] are all understood."""
    return sorted(
        {n for m in MARKER.finditer(answer) for n in expand_marker(m.group(1)) if 1 <= n <= n_sources}
    )


# «Yuklangan hujjatlarda bu savolga javob topilmadi.» and the ways a model rewords it.
_REFUSAL = re.compile(
    r"\b(?:topilmadi|topilmagan|topa olmadim|keltirilmagan|berilmagan|mavjud emas|yoq|aytilmagan|"
    r"korsatilmagan)\b"
)
_SENTENCE = re.compile(r"[.!?]+(?:\s+|$)|\n+")


def is_not_found(answer: str) -> bool:
    """Whether the answer only says that the documents do not hold what was asked: it claims nothing, so there
    is nothing to cite. A sentence that says anything else makes it an ordinary answer again."""
    sentences = [s for s in _SENTENCE.split(answer) if s.strip()]
    if not sentences or len(answer) > NOT_FOUND_CHARS or MARKER.search(answer):
        return False
    return all(_REFUSAL.search(normalize_for_search(s)) for s in sentences)


def answer_check(answer: str, n_sources: int, contexts: list[str]) -> dict[str, Any]:
    """Deterministic check of a finished answer: cited sources, markers to sources that were not given
    (invented citations) and numbers that occur in none of the retrieved chunks nor the question."""
    invalid = [
        m.group(0)
        for m in MARKER.finditer(answer)
        if any(not 1 <= n <= n_sources for n in expand_marker(m.group(1)))
    ]
    cited = cited_numbers(answer, n_sources)
    not_found = is_not_found(answer)
    numbers = check_numbers(MARKER.sub(" ", answer), [], contexts)
    return {
        "cited": cited,
        "uncited": not cited and not not_found,
        "not_found": not_found,
        "invalid_markers": list(dict.fromkeys(invalid)),
        "numbers": numbers.as_dict(),
    }


@dataclass
class Ask:
    question: str
    sources: list[dict[str, Any]]
    messages: list[Message]
    plan: RoutePlan | None
    findings: list[str]
    retrieval: str  # hybrid | fulltext
    notes: list[str] = field(default_factory=list)
    contexts: list[str] = field(default_factory=list)  # texts whose numbers the answer may quote


def prepare_ask(
    db: Session,
    runtime: LLMRuntime,
    user_id: int,
    question: str,
    document_ids: list[uuid.UUID] | None,
    k: int,
    embedder: OllamaEmbedder | None,
    knowledge: bool = False,
) -> Ask:
    question = question.strip()
    if len(question) < 2:
        raise DocumentError(422, "Savol bo‘sh bo‘lmasligi kerak.")
    stmt = select(Document).where(readable_by(user_id), Document.status == "ready")
    if document_ids:
        stmt = stmt.where(Document.id.in_(document_ids))
    docs = list(db.scalars(stmt))
    if document_ids and len(docs) != len(set(document_ids)):
        raise DocumentError(404, "Ba’zi hujjatlar topilmadi yoki hali tayyor emas.")
    if not docs:
        raise DocumentError(409, NO_DOCS)
    notes: list[str] = []
    # "hybrid" only when at least one selected document has vectors of the configured model; documents
    # parsed before embeddings were enabled (or with another model) are searched by full text only.
    embedded = [d for d in docs if embedder is not None and d.embedding_model == embedder.model]
    retrieval = "hybrid" if embedded else "fulltext"
    if embedder is not None and len(embedded) < len(docs):
        notes.append(
            f"{len(docs) - len(embedded)} ta hujjat uchun embedding hali hisoblanmagan — ular faqat matnli "
            "qidiruvda (administrator embeddinglarni qayta hisoblashi mumkin)."
        )
    try:
        hits = retrieve(db, docs, question, k, embedder)
    except EmbeddingError as e:
        log.warning("documents.ask: embeddings unavailable, full-text only: %s", e)
        notes.append("Embedding modeli javob bermadi — faqat matnli qidiruv ishlatildi.")
        retrieval = "fulltext"
        hits = retrieve(db, docs, question, k, None)
    findings = detect_sensitive(question)
    confidential = {d.id for d in docs if d.confidential}
    plan = None
    if hits:
        plan = plan_route(
            runtime.providers,
            runtime.settings,
            runtime.book,
            conversation_local_only=any(h.document_id in confidential for h in hits),
            sensitive_detected=bool(findings),
        )
    return Ask(
        question=question,
        sources=[source_out(n, h) for n, h in enumerate(hits, 1)],
        messages=build_messages(question, hits, knowledge) if hits else [],
        plan=plan,
        findings=[f.label_uz for f in findings],
        retrieval=retrieval,
        notes=notes,
        contexts=[question, *(h.content for h in hits), *(h.heading or "" for h in hits)],
    )


async def stream_ask(ask: Ask, runtime: LLMRuntime) -> AsyncIterator[str]:
    started_at = time.monotonic()
    yield sse_event(
        "meta",
        {
            "sources": ask.sources,
            "retrieval": ask.retrieval,
            "notes": ask.notes,
            "route_reason": ask.plan.reason if ask.plan else None,
            "local_only": ask.plan.local_only if ask.plan else None,
            "privacy_findings": ask.findings,
            "persisted": False,
        },
    )
    if ask.plan is None:  # nothing relevant retrieved: answer deterministically, no LLM call
        yield sse_event("delta", {"text": NO_MATCH})
        yield sse_event("done", {"cited": [], "no_sources": True, "latency_ms": 0})
        return
    plan = ask.plan
    queue: asyncio.Queue[Any] = asyncio.Queue()

    async def produce() -> None:
        try:
            async for item in stream_routed(plan, ask.messages, runtime.params(), runtime.book):
                queue.put_nowait(item)
        except Exception as e:  # noqa: BLE001 - forwarded to the consumer, which reports it
            queue.put_nowait(e)
            return
        queue.put_nowait(_END)

    task = asyncio.create_task(produce())
    text: list[str] = []
    tokens: dict[str, int | None] = {"input_tokens": None, "output_tokens": None}
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=KEEPALIVE_SECONDS)
            except TimeoutError:
                yield SSE_PING
                continue
            if item is _END:
                break
            if isinstance(item, Started):
                yield sse_event(
                    "start",
                    {
                        "provider": item.provider.name,
                        "model": item.provider.model,
                        "locality": item.provider.locality,
                        "skipped": [{"provider": e.provider, "kind": e.kind} for e in item.skipped],
                    },
                )
            elif isinstance(item, ChatChunk):
                for key in tokens:
                    if getattr(item, key) is not None:
                        tokens[key] = getattr(item, key)
                if item.text:
                    text.append(item.text)
                    yield sse_event("delta", {"text": item.text})
            elif isinstance(item, NoProviderAvailable):
                code, message = chat_prompts.no_provider_message(
                    item.plan.local_only, [(e.provider, e.kind) for e in item.errors]
                )
                yield sse_event("error", {"code": code, "message": message})
                return
            elif isinstance(item, LLMError):
                yield sse_event(
                    "error",
                    {
                        "code": "stream_interrupted",
                        "message": f"Javob uzilib qoldi ({item.provider}: "
                        f"{chat_prompts.ERROR_KIND_UZ.get(item.kind, item.kind)}).",
                    },
                )
                return
            else:
                log.exception("documents.ask: unexpected error", exc_info=item)
                yield sse_event("error", {"code": "internal", "message": "Ichki xatolik yuz berdi."})
                return
        answer = "".join(text)
        yield sse_event(
            "done",
            {
                **answer_check(answer, len(ask.sources), ask.contexts),
                "no_sources": False,
                "latency_ms": int((time.monotonic() - started_at) * 1000),
                **tokens,
            },
        )
    finally:
        task.cancel()
