"""One automatic rewrite of a checked AI text (N-3), shared by the topics and recommendations assistants.

The draft streams as usual (`delta` events). The program then checks it (rule 10/11). If the check fails, the
concrete problems are sent back to the model once (`rewrite` event, then the new text as `delta` events) and
the new text is checked with the same, unchanged check. The rewrite is kept only when it has no more problems
than the draft (as in deep research, `deep/graph.py`); otherwise, or when the rewrite request fails, the draft
stays. Either way the final text and its check go into `done`, so what the user sees is always what was
checked, and a text that still fails is shown as failing (never hidden, never relabelled).
"""

import re
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

from app.chat.sse import sse_event
from app.llm.runtime import LLMRuntime
from app.llm.types import Message
from app.research.streaming import TextSink, stream_text

Check = dict[str, Any]

# A first line that only announces the rewrite, seen on the real model despite "Faqat yangi matnni
# qaytaring": "Mana, barcha qoidalarga rioya qilingan qayta yozilgan matn:". Short, ends with a colon and
# names the rewrite.
_PREAMBLE_WORDS = re.compile(r"qayta\s+yozil|tuzatil|yangi\s+matn|rewritten|revised", re.IGNORECASE)
PREAMBLE_MAX_CHARS = 160


def strip_preamble(text: str) -> str:
    """Drop a leading line that only introduces the rewritten text (it is not part of the answer)."""
    lines = text.strip().split("\n")
    first = lines[0].strip().strip("*_ ").strip()
    if (
        len(lines) > 1
        and len(first) <= PREAMBLE_MAX_CHARS
        and first.endswith(":")
        and _PREAMBLE_WORDS.search(first)
    ):
        return "\n".join(lines[1:]).strip()
    return text


def problem_count(check: Check) -> int:
    """Same weighting as deep research: a text without any citation counts as five problems."""
    return (
        (5 if check.get("no_citations") else 0)
        + len(check.get("invalid_markers") or [])
        + len(check.get("paragraphs_without_citation") or [])
        + len((check.get("numbers") or {}).get("unverified") or [])
        + len((check.get("claims") or {}).get("contradictions") or [])
    )


def problems(check: Check, n_sources: int, result_marker: bool = False) -> list[str]:
    """Concrete, deterministic list of what the check found, in Uzbek, fed back to the model."""
    evidence = "dalil belgisi ([R] yoki manba raqami)" if result_marker else "manbaga ishora"
    allowed = (
        "Faqat shu raqamlardan foydalaning: " + ", ".join(str(n) for n in range(1, n_sources + 1)) + "."
        if n_sources
        else "Manbalar berilmagan — manba raqamlarini ishlatmang."
    )
    out: list[str] = []
    if check.get("no_citations"):
        out.append(f"Matnda birorta ham {evidence} yo‘q.")
    if check.get("invalid_markers"):
        out.append("Ro‘yxatda yo‘q manbaga ishora: " + ", ".join(check["invalid_markers"]) + f". {allowed}")
    for para in check.get("paragraphs_without_citation") or []:
        out.append(
            f"Bu xatboshida {evidence} yo‘q: «{para}». Unga tayangan "
            + ("dalilni ([R] — hisob natijasi, [n] — manba)" if result_marker else "manba raqamini")
            + " qo‘shing; dalilga tayanmasa, uni dalilli xatboshiga qo‘shib yuboring yoki olib tashlang."
        )
    unverified = (check.get("numbers") or {}).get("unverified") or []
    if unverified:
        where = "hisob natijasida ham, manbalarda ham" if result_marker else "berilgan ma’lumotlarda"
        out.append(
            f"Bu raqamlar {where} yo‘q: "
            + ", ".join(unverified)
            + ". Ularni olib tashlang yoki berilgan aniq raqamni aynan o‘sha ko‘rinishda yozing."
        )
    for c in (check.get("claims") or {}).get("contradictions") or []:
        out.append(
            f"Bu gap hisob natijasiga zid: «{c['sentence']}». Unda «{c['subject']}» haqida «{c['claim']}» "
            f"deyilgan, hisob natijasida esa: {c['computed']}. Gapni hisob natijasiga mos qilib tuzating."
            + (f" {c['fix']}" if c.get("fix") else "")
        )
    return out


def rewrite_messages(base: list[Message], draft: str, found: list[str]) -> list[Message]:
    listed = "\n".join(f"- {p}" for p in found)
    return [
        *base,
        Message("assistant", draft),
        Message(
            "user",
            f"Dastur tekshiruvi matnda quyidagi kamchiliklarni topdi:\n{listed}\n\n"
            "Matnni shu kamchiliklarsiz, o‘sha qoidalar va tuzilish bo‘yicha to‘liq qayta yozing. "
            "Yuqorida keltirilgan har bir gapni tuzating yoki olib tashlang: uni aynan takrorlamang. "
            "Faqat yangi matnni qaytaring.",
        ),
    ]


@dataclass
class Checked:
    """Outcome of `write_checked`; `ok` is False when the draft itself could not be written (error sent)."""

    sink: TextSink = field(default_factory=TextSink)
    ok: bool = False
    text: str = ""
    check: Check | None = None
    first_check: Check | None = None
    rewrites: int = 0
    rewrite_kept: bool | None = None
    rewrite_error: str | None = None

    def done_fields(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "check": self.check,
            "first_check": self.first_check,
            "rewrites": self.rewrites,
            "rewrite_kept": self.rewrite_kept,
            "rewrite_error": self.rewrite_error,
        }


async def write_checked(
    runtime: LLMRuntime,
    messages: list[Message],
    check: Callable[[str], Check],
    out: Checked,
    *,
    n_sources: int,
    result_marker: bool = False,
    **stream_kw: Any,
) -> AsyncIterator[str]:
    async for ev in stream_text(runtime, messages, out.sink, **stream_kw):
        yield ev
    if not out.sink.ok:
        return
    out.ok = True
    out.text = out.sink.text
    out.check = check(out.text)
    if out.check.get("ok"):
        return
    found = problems(out.check, n_sources, result_marker)
    out.first_check = out.check
    out.rewrites = 1
    yield sse_event("rewrite", {"problems": found})
    again = TextSink()
    async for ev in stream_text(runtime, rewrite_messages(messages, out.text, found), again, **stream_kw):
        if again.error is not None:  # the rewrite failed: the draft stays, so no error event for the client
            break
        yield ev
    if not again.ok:
        out.rewrite_kept = False
        out.rewrite_error = (again.error or {}).get("message")
        return
    new_text = strip_preamble(again.text)
    new_check = check(new_text)
    if new_text.strip() and problem_count(new_check) <= problem_count(out.check):
        out.text, out.check, out.rewrite_kept = new_text, new_check, True
    else:
        out.rewrite_kept = False
