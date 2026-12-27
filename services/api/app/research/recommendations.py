"""Evidence-based recommendations (B10) from a computed analysis run and saved literature.

The LLM writes recommendations only from (a) the stored result of a real computation, cited as [R], and
(b) numbered saved works, cited as [n]. The code then checks the text (rules 10 and 11):
- every [n] points to a given source; every substantive paragraph or list item carries [R] or [n];
- every number occurs in the computed result, the sources' metadata/abstracts or the question;
- no sentence contradicts the computed test verdicts or coefficient significance (`analysis.claims`, N-5).
A failing draft is sent back to the model once with the concrete problems (`research.rewrite`, N-3).
Privacy (ADR-009): a confidential dataset or sensitive data in the question makes the LLM call local-only.
"""

import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analysis import runs
from app.analysis.assistant import TOOL_LABELS_UZ, result_for_prompt
from app.analysis.assistant import context_texts as result_context_texts
from app.analysis.claims import check_claims
from app.analysis.numbers import check_numbers
from app.analysis.types import AnalysisResult, result_numbers
from app.chat.sse import sse_event
from app.datasets.column_labels import column_labels, labels_for_prompt, regression_roles, used_columns
from app.db.models import Dataset
from app.llm.privacy import detect_sensitive
from app.llm.runtime import LLMRuntime
from app.llm.types import Message
from app.references import review
from app.research.rewrite import Checked, write_checked

MAX_WORKS = 10
MIN_UNIT_CHARS = 60
RESULT_MARKER = re.compile(r"\[R\]")
LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+")

SYSTEM = """Siz iqtisodiy siyosat bo‘yicha dalilga asoslangan tavsiyalar yozasiz
(o‘zbek tilida, lotin yozuvida).
Sizga dastur HISOBLAGAN tahlil natijasi (JSON) va, bo‘lsa, raqamlangan ilmiy manbalar beriladi.
Qoidalar:
1. Har bir da’vo va tavsiyani dalilga bog‘lang: hisob natijasiga asoslansa — [R], manbaga asoslansa — [1]
   yoki [2, 3]. Ro‘yxatda yo‘q raqamni ishlatmang. Har bir xatboshi va ro‘yxat bandida kamida bitta havola,
   «Asosiy xulosa» va «Cheklovlar» xatboshilarida ham (hisob natijasining cheklovi — [R]).
   Kirish yoki tuzilishni tavsiflovchi gap ham tekshiriladi. Noto‘g‘ri (dalilsiz alohida xatboshi):
   «Quyida hisob natijalari asosida hududlarda investitsiyalar bo‘yicha tavsiyalar ko‘rib chiqiladi.»
   To‘g‘ri: bunday gapni yozmang yoki uni keyingi dalilli xatboshining boshiga qo‘shing.
2. Raqamlarni faqat natijadan yoki manba annotatsiyasidan, aynan o‘sha ko‘rinishda (yoki 2–4 xonagacha
   yaxlitlab) keltiring. Farq, nisbat yoki foizni o‘zingiz hisoblamang. Juda kichik p-qiymatni
   natijadagidek (masalan 3.50e-24) yoki «p < 0.001» deb yozing.
3. Statistik ahamiyatsiz (p ≥ 0.05) natijaga tayangan tavsiyani kuchli da’vo sifatida yozmang. Bunday
   koeffitsiyentni «ijobiy ta’sir kuzatiladi», «oshiradi» yoki «ahamiyatli» demang: belgisini aytib,
   «5% darajada ahamiyatsiz — ta’sir tasdiqlanmadi» deb yozing. Noto‘g‘ri (p = 0.21): «Investitsiyalarning
   YHMga ijobiy ta’siri kuzatiladi [R].» To‘g‘ri: «Investitsiya koeffitsiyenti musbat, lekin 5% darajada
   ahamiyatsiz (p = 0.21) — ta’sir tasdiqlanmadi [R].» Test xulosasini H0 orqali, natijadagi «H0: …»
   izohidan aynan olib yozing.
   Korrelyatsiya yoki regressiya sababiyatni isbotlamaydi — tavsiyalarni shunga mos ehtiyotkor yozing.
4. Tuzilishi: «## Asosiy xulosa» (1 xatboshi); «## Tavsiyalar» — 3–5 ta raqamlangan band, har birida
   amaliy chora, uning asosi va kutilayotgan ta’sir yo‘nalishi; «## Cheklovlar» (1 xatboshi).
5. O‘zingizdan fakt, raqam, muallif yoki manba qo‘shmang. Adabiyotlar ro‘yxatini yozmang.
6. Oddiy matn yozing: LaTeX ($...$, \\mathrm, \\text, \\times) va formulalar ishlatmang.
   Noto‘g‘ri: $p = 3.50\\mathrm{e}-24$. To‘g‘ri: p = 3.50e-24.
7. Natijada `preferred_model` bo‘lsa (panel: Hausman testi bo‘yicha tanlangan model), xulosa va tavsiyalarni
   shu modelning koeffitsiyentiga tayaning; pooled yoki boshqa modelni asosiy dalil sifatida ishlatmang."""


class RecommendationsError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class RecommendationsIn(BaseModel):
    run_id: int
    work_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_WORKS)
    question: str = Field(default="", max_length=1000)


@dataclass
class Prepared:
    run_id: int
    tool: str
    params: dict[str, Any]
    run_question: str | None
    result: AnalysisResult
    dataset: Dataset
    question: str
    sources: list[review.Source]
    local_only: bool
    sensitive: bool
    findings: list[str]


def prepare(db: Session, user_id: int, body: RecommendationsIn) -> Prepared:
    try:
        run = runs.get_owned_run(db, user_id, body.run_id)
    except runs.RunError as e:
        raise RecommendationsError(e.status, e.detail) from e
    if run.result is None:
        raise RecommendationsError(
            422, "Bu tahlilda natija yo‘q — tavsiya faqat hisoblangan natijadan yoziladi."
        )
    ds = db.get(Dataset, run.dataset_id)
    db.expunge(ds)
    try:
        sources = review.load_sources(db, user_id, list(dict.fromkeys(body.work_ids)))
    except review.ReviewError as e:
        raise RecommendationsError(e.status, e.detail) from e
    question = body.question.strip()
    findings = detect_sensitive(question) if question else []
    return Prepared(
        run_id=run.id,
        tool=run.tool,
        params=run.params,
        run_question=run.question,
        result=AnalysisResult.model_validate(run.result),
        dataset=ds,
        question=question,
        sources=sources,
        local_only=bool(ds.confidential or findings),
        sensitive=bool(findings),
        findings=[f.label_uz for f in findings],
    )


def messages(p: Prepared) -> list[Message]:
    label = TOOL_LABELS_UZ.get(p.tool, p.tool)
    labels = column_labels(p.dataset)
    parts = []
    if p.question:
        parts.append(f"Masala: {p.question}")
    if p.run_question:
        parts.append(f"Tahlil savoli yoki gipotezasi: {p.run_question}")
    parts.append(
        f"[R] — hisoblangan natija ({label}, «{p.dataset.title}»):\n"
        + result_for_prompt(p.tool, p.params, p.result, labels)
    )
    for block in (labels_for_prompt(labels, used_columns(p.params)), regression_roles(p.params, labels)):
        if block:
            parts.append(block)
    if p.sources:
        parts.append("Manbalar:\n\n" + "\n\n".join(review.source_line(s) for s in p.sources))
    else:
        parts.append("Ilmiy manbalar berilmagan — faqat [R] ga tayaning.")
    parts.append("Shu dalillar asosida tavsiyalar yozing.")
    return [Message("system", SYSTEM), Message("user", "\n\n".join(parts))]


def units(text: str) -> list[str]:
    """Paragraphs, with every list item counted as its own unit (each recommendation needs evidence).

    A Markdown heading line is a unit of its own, so the paragraph written right under it (no blank line) is
    still checked instead of being skipped together with the heading."""
    out: list[str] = []
    for para in re.split(r"\n\s*\n", text.strip()):
        current: list[str] = []
        for line in para.split("\n"):
            heading = bool(review.HEADING_LINE.match(line))
            if (heading or LIST_ITEM.match(line)) and current:
                out.append(" ".join(current))
                current = []
            if heading:
                out.append(line.strip())
                continue
            current.append(line.strip())
        if current:
            out.append(" ".join(current))
    return [" ".join(u.split()) for u in out if u.strip()]


def check(text: str, p: Prepared) -> dict[str, Any]:
    n = len(p.sources)
    cited: set[int] = set()
    invalid: list[str] = []
    for m in review.MARKER.finditer(text):
        nums = review.expand_marker(m.group(1))
        if any(not 1 <= k <= n for k in nums):
            invalid.append(m.group(0))
    # A line of bare markers ("[1]", "[R]") cites nothing: only markers inside prose count (rule 11).
    prose = review.without_citation_only_lines(text, RESULT_MARKER)
    for m in review.MARKER.finditer(prose):
        cited.update(k for k in review.expand_marker(m.group(1)) if 1 <= k <= n)
    uses_result = bool(RESULT_MARKER.search(prose))
    uncited = [
        u[:80] + ("…" if len(u) > 80 else "")
        for u in units(text)
        if len(u) >= MIN_UNIT_CHARS
        and not u.startswith("#")
        and not review.MARKER.search(u)
        and not RESULT_MARKER.search(u)
    ]
    contexts = [
        p.question,
        p.run_question or "",
        *result_context_texts(p.question, p.params, p.result, p.dataset),
    ]
    contexts += review.context_texts(review.PreparedReview(topic="", sources=p.sources, sensitive=False))
    stripped = RESULT_MARKER.sub(" ", review.MARKER.sub(" ", text))
    numbers = check_numbers(stripped, result_numbers(p.result), contexts)
    claims = check_claims(stripped, p.result)
    return {
        "sources": n,
        "cited": sorted(cited),
        "uses_result": uses_result,
        "uncited_sources": [k for k in range(1, n + 1) if k not in cited],
        "invalid_markers": list(dict.fromkeys(invalid)),
        "paragraphs_without_citation": uncited,
        "citation_only_lines": review.citation_only_lines(text, RESULT_MARKER),
        "numbers": numbers.as_dict(),
        "claims": claims.as_dict(),
        "no_citations": not cited and not uses_result,
        "ok": (bool(cited) or uses_result)
        and not invalid
        and not uncited
        and not numbers.unverified
        and not claims.contradictions,
    }


async def stream(p: Prepared, runtime: LLMRuntime) -> AsyncIterator[str]:
    started = time.monotonic()
    yield sse_event(
        "meta",
        {
            "run": {"id": p.run_id, "tool": p.tool, "question": p.run_question, "dataset": p.dataset.title},
            "local_only": p.local_only,
            "privacy_findings": p.findings,
            "sources": [
                {"n": s.n, "id": s.id, "title": s.reference.full_title(), "year": s.reference.year}
                for s in p.sources
            ],
        },
    )
    out = Checked()
    async for ev in write_checked(
        runtime,
        messages(p),
        lambda text: check(text, p),
        out,
        n_sources=len(p.sources),
        result_marker=True,
        sensitive=p.sensitive,
        local_only=p.local_only,
        what="Tavsiyalar",
        privacy_reason="Ma’lumotlar to‘plami yoki savol maxfiy",
    ):
        yield ev
    if not out.ok:
        return
    yield sse_event(
        "done",
        {
            "run_id": p.run_id,
            **out.done_fields(),
            "llm": out.sink.llm(),
            "latency_ms": int((time.monotonic() - started) * 1000),
        },
    )
