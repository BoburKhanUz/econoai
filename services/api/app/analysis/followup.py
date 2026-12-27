"""Follow-up questions and clarifying questions for the analysis planner (ADR-030).

- `PriorTurn` / `prior_turns`: the last analysis turns of a conversation, as the planner needs them: the
  question, the tool and its parameters. No computed value and no interpretation text is taken from a run, so
  an old number can never reach the new answer (rule 10).
- `context_block`: those turns as a short prompt block, placed before the new question.
- `clean_clarify`: code-side check of a clarifying question the model wants to ask.
- `data_allows_uz`: what the attached data can answer, for the «not applicable» message.
"""

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.forecast import MIN_OBS as FORECAST_MIN_OBS
from app.analysis.numbers import check_numbers
from app.analysis.structure import _TIME_NAME, Structure, is_log_column
from app.analysis.tools import TOOLS
from app.datasets.column_labels import column_labels
from app.db.models import AnalysisRun, ChatMessage

MAX_PRIOR_TURNS = 3
MAX_PRIOR_QUESTION = 300
MAX_CLARIFY_QUESTION = 200
MAX_CLARIFY_OPTION = 120
MIN_OPTIONS, MAX_OPTIONS = 2, 4
MAX_LISTED_COLUMNS = 6
NUMERIC_TYPES = ("integer", "numeric")

CLARIFY_RULE = """

Savolda qaysi ko‘rsatkich kerakligi aytilmagan bo‘lsa (masalan, faqat «prognoz qiling») yoki aytilgan nom bir
nechta ustunga teng mos kelsa, ustunni o‘zingiz tanlamang: vosita o‘rniga aniqlashtiruvchi savol qaytaring:
{"clarify": {"question": "<qisqa savol>",
"options": ["A ustuni B ga qanday ta’sir qiladi?", "C ustunini prognoz qiling"]}}
Variantlar 2–4 ta, har biri haqiqiy ustun nomi yozilgan to‘liq savol. Savol umumiy ko‘rinishni (tavsif,
foyda) so‘rasa yoki bitta talqin aniqroq bo‘lsa, so‘ramang: vositani tanlang."""

CONTEXT_HEAD = "Suhbatdagi oldingi tahlillar (oxirgisi — eng yangi):"
CONTEXT_RULE = (
    "Yangi savol ularga ishora qilsa («buni», «xuddi shuni», «endi») yoki aniqlashtiruvchi savolga javob "
    "bo‘lsa, yetishmagan vosita, ustun va parametrlarni oxirgi mos tahlildan oling. Yangi savolda ochiq "
    "aytilgani ustun; yangi savol o‘zi to‘liq bo‘lsa, oldingilarini hisobga olmang."
)


@dataclass
class PriorTurn:
    """One earlier analysis turn. `tool` None means the assistant answered with a clarifying question, whose
    text is then the `summary`."""

    question: str
    tool: str | None
    params: dict[str, Any] | None
    summary: str

    @property
    def clarification(self) -> bool:
        return self.tool is None and bool(self.summary)


def is_clarifying_text(text: str) -> bool:
    """A saved answer without a run is a clarifying question or an interpretation whose run was deleted;
    `clean_clarify` guarantees the first is short and ends with «?»."""
    t = text.strip()
    return t.endswith("?") and len(t) <= MAX_CLARIFY_QUESTION


def prior_turns(db: Session, conversation_messages: Iterable[ChatMessage]) -> list[PriorTurn]:
    """The last `MAX_PRIOR_TURNS` analysis turns (oldest first) of a conversation's messages.

    Skipped: ordinary chat turns, failed turns, turns whose run was deleted, a still unanswered question.
    """
    pairs: list[tuple[ChatMessage, ChatMessage]] = []
    asked: ChatMessage | None = None
    for m in sorted(conversation_messages, key=lambda m: m.id):
        if m.role == "user":
            asked = m
        elif m.role == "assistant" and asked is not None:
            clarify = (
                m.status == "complete" and asked.dataset_id is not None and is_clarifying_text(m.content)
            )
            if m.analysis_run_id is not None or clarify:
                pairs.append((asked, m))
            asked = None
    pairs = pairs[-MAX_PRIOR_TURNS:]
    ids = [a.analysis_run_id for _, a in pairs if a.analysis_run_id is not None]
    found = (
        db.execute(
            select(AnalysisRun.id, AnalysisRun.tool, AnalysisRun.params).where(AnalysisRun.id.in_(ids))
        ).all()
        if ids
        else []
    )
    by_id = {i: (tool, params) for i, tool, params in found}
    out = []
    for user, answer in pairs:
        if answer.analysis_run_id is None:
            out.append(PriorTurn(user.content, None, None, answer.content.strip()))
        elif answer.analysis_run_id in by_id:
            tool, params = by_id[answer.analysis_run_id]
            out.append(PriorTurn(user.content, tool, dict(params or {}), ""))
    return out


def last_was_clarification(context: Sequence[PriorTurn] | None) -> bool:
    return bool(context) and context[-1].clarification


# --- context block --------------------------------------------------------------------------------


def _compact_params(tool: str, params: dict[str, Any], names: set[str], column_fields: Iterable[str]) -> dict:
    """The parameters worth repeating: no defaults, no nulls, and only columns this dataset has (the earlier
    turn may have used another file)."""
    props = TOOLS[tool].params.model_json_schema().get("properties", {}) if tool in TOOLS else {}
    out: dict[str, Any] = {}
    # in the order of the tool's signature (stored JSON has its own key order)
    for key in [k for k in props if k in params]:
        value = params[key]
        if key in column_fields:
            if isinstance(value, list):
                value = [c for c in value if c in names]
            elif value not in names:
                continue
        if value is None or value == [] or ("default" in props[key] and props[key]["default"] == value):
            continue
        out[key] = value
    return out


def context_block(context: Sequence[PriorTurn], names: set[str], column_fields: Iterable[str]) -> str:
    lines = [CONTEXT_HEAD]
    for i, t in enumerate(context[-MAX_PRIOR_TURNS:], 1):
        q = " ".join(t.question.split())[:MAX_PRIOR_QUESTION]
        if t.tool is not None:
            plan = {"tool": t.tool, "params": _compact_params(t.tool, t.params or {}, names, column_fields)}
            lines.append(f"{i}. «{q}» → {json.dumps(plan, ensure_ascii=False)}")
        elif t.summary:
            asked = " ".join(t.summary.split())[:MAX_CLARIFY_QUESTION]
            lines.append(f"{i}. «{q}» → aniqlashtiruvchi savol berildi: «{asked}»")
    return "\n".join([*lines, CONTEXT_RULE]) if len(lines) > 1 else ""


# --- clarifying question --------------------------------------------------------------------------


class ClarifyError(ValueError):
    pass


def _norm(text: str) -> str:
    text = re.sub(r"[‘’ʻʼ`´]", "'", text.casefold())
    return " ".join(re.sub(r"[_\s]+", " ", text).split())


def _mention_terms(ds: Any, tool_labels: dict[str, str]) -> list[tuple[str, tuple[str, str]]]:
    """(normalized phrase, what it refers to), longest first so that «Investitsiya_aholi_boshiga» is not also
    read as «Investitsiya»."""
    terms = [(_norm(c["name"]), ("column", c["name"])) for c in ds.columns]
    terms += [(_norm(v.split(",")[0]), ("column", k)) for k, v in column_labels(ds).items()]
    for tool, label in tool_labels.items():
        terms += [(_norm(label.split("(")[0]), ("tool", tool)), (_norm(tool), ("tool", tool))]
    return sorted((t for t in terms if t[0]), key=lambda t: -len(t[0]))


def _mentions(text: str, terms: list[tuple[str, tuple[str, str]]]) -> frozenset[tuple[str, str]]:
    rest, found = _norm(text), set()
    for phrase, ref in terms:
        # a longer name may carry an Uzbek suffix («Investitsiyani»); a short one («x») must stand alone
        end = "" if len(phrase) >= 4 else r"(?!\w)"
        rest, n = re.subn(rf"(?<!\w){re.escape(phrase)}{end}", "\0", rest)
        if n:
            found.add(ref)
    return frozenset(found)


_NOT_LATIN = re.compile(r"[\u0370-\u03ff\u0400-\u052f\u0590-\u06ff\u4e00-\u9fff]")


def clean_clarify(
    raw: Any, ds: Any, tool_labels: dict[str, str], contexts: Iterable[str] = ()
) -> dict[str, Any]:
    """{"question", "options"} ready to show, or ClarifyError with a message the model can act on."""
    if not isinstance(raw, dict):
        raise ClarifyError("«clarify» obyekt bo‘lishi kerak.")
    question, options = raw.get("question"), raw.get("options")
    if not isinstance(question, str) or not question.strip():
        raise ClarifyError("«clarify.question» matni yo‘q.")
    question = " ".join(question.split())
    # real model: «…bilmoqchisiz? Iltimos, … aniqlang.» — keep the question itself
    question = question[: question.rfind("?") + 1] if "?" in question else question.rstrip(" .:;!") + "?"
    if len(question) > MAX_CLARIFY_QUESTION:
        raise ClarifyError(f"Aniqlashtiruvchi savol {MAX_CLARIFY_QUESTION} belgidan oshmasin.")
    if not isinstance(options, list) or not all(isinstance(o, str) and o.strip() for o in options):
        raise ClarifyError("«clarify.options» matnlar ro‘yxati bo‘lishi kerak.")
    options = list({_norm(o): " ".join(o.split()) for o in reversed(options)}.values())[::-1]
    if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
        raise ClarifyError(f"Variantlar {MIN_OPTIONS}–{MAX_OPTIONS} ta har xil bo‘lishi kerak.")
    if any(len(o) > MAX_CLARIFY_OPTION for o in options):
        raise ClarifyError(f"Har bir variant {MAX_CLARIFY_OPTION} belgidan oshmasin.")
    if any(_NOT_LATIN.search(re.sub(r"[«»]", "", t)) for t in (question, *options)):
        if not any(_NOT_LATIN.search(c["name"]) for c in ds.columns):
            raise ClarifyError("Savol va variantlarni o‘zbek tilida (lotin) yozing.")
    terms = _mention_terms(ds, tool_labels)
    readings = [_mentions(o, terms) for o in options]
    for o, r in zip(options, readings, strict=True):
        if not r:
            raise ClarifyError(f"«{o}» variantida mavjud ustun yoki tahlil vositasi nomi yo‘q.")
    if len(set(readings)) < MIN_OPTIONS:
        raise ClarifyError("Variantlar bir xil tahlilni bildiradi: so‘ramang, vositani tanlang.")
    names = [c["name"] for c in ds.columns]
    invented = check_numbers(" ".join([question, *options]), [], [*names, *contexts]).unverified
    if invented:
        raise ClarifyError(f"Savolda berilmagan raqam bor: {', '.join(invented)}.")
    return {"question": question, "options": options}


# Words that carry no indicator name, as stems (Uzbek suffixes follow). Used only to be sure that a question
# names nothing: one unknown word is enough to leave the model's choice alone.
_GENERIC_STEMS = (
    "prognoz|bashorat|taxmin|kelajak|kelgusi|kelasi|kelayotgan|keyingi|yaqin|oldinda|chorak|davr|muddat|"
    "to'rt|besh|olti|yetti|sakkiz|to'qqiz|necha|qancha|qanday|qanaqa|qil|bering|berib|tuzing|tuzib|eting|"
    "ko'rsating|ko'rsatib|hisobla|chiqar|o'zgar|kerak|iltimos|ma'lumot|ushbu|ko'rsatkich|qiymat|dinamika|"
    "tendensiya"
)
# short words only with case endings: «oyga» is generic, «oylik» (a wage) is not
_GENERIC_SHORT = "yil|yillik|oy|bir|ikki|uch|o'n|fayl|jadval"
_GENERIC = re.compile(
    rf"(?:{_GENERIC_STEMS})[\w']*|(?:{_GENERIC_SHORT})(?:lar)?(?:i|ni|ga|da|dan|ning)?"
    r"|bu|shu|shuni|buni|va|ham|endi|menga|bizga|uchun|bo'yicha|\d+"
)


def _indicators(ds: Any, time: str | None) -> list[str]:
    """Numeric columns without the time column (also when the structure is unknown: an integer «yil»)."""
    return [
        c["name"]
        for c in ds.columns
        if c.get("type") in NUMERIC_TYPES
        and c["name"] != time
        and not (c["type"] == "integer" and _TIME_NAME.search(c["name"]))
    ]


def _says(word: str, part: str) -> bool:
    """`word` of the question is `part` of a name, possibly with a suffix; a short part must stand alone
    («yilga» does not name a column «y»)."""
    return word == part or (len(part) >= 3 and word.startswith(part))


def _words(text: str) -> list[str]:
    return re.findall(r"[\w']+", _norm(text))


def answered_question(
    question: str, context: Sequence[PriorTurn] | None, ds: Any
) -> tuple[str, list[PriorTurn]]:
    """(question, context) for the planner when the user answers a clarifying question.

    An answer that only names columns («Aholi») is joined to the question it completes: alone it was planned
    as «no tool fits» by the real model, although the clarification was in the context block. Any other text
    is a question of its own and stays as it is.
    """
    turns = list(context or [])
    if not last_was_clarification(turns):
        return question, turns
    labels = column_labels(ds)
    parts = {w for c in ds.columns for w in _words(f"{c['name']} {labels.get(c['name'], '')}")}
    words = _words(question)
    named = [w for w in words if any(_says(w, p) for p in parts)]
    if not named or any(w not in named and not _GENERIC.fullmatch(w) for w in words):
        return question, turns
    first = " ".join(turns[-1].question.split()).rstrip(" .?!:")
    if _norm(question).startswith(_norm(first)):  # an option that repeats the question
        return question, turns[:-1]
    return f"{first}: {question}", turns[:-1]


def forecast_choice(question: str, ds: Any, column: str, time: str | None) -> dict[str, Any] | None:
    """A clarifying question built by code when a forecast was planned for a column the user did not choose.

    The local model fills in a column even when the question names none (real model: «5 yilga prognoz
    qiling» → «ln_YHM», with the rule against it in the prompt). It fires only when the question's words are
    all either generic or part of column names, and at least two columns fit them equally; a full column name
    decides.
    """
    labels = column_labels(ds)
    numeric = _indicators(ds, time)
    columns = [c for c in numeric if not is_log_column(c)] or numeric
    asked = _words(question)
    matched: dict[str, set[str]] = {}
    known: set[str] = set()
    for c in columns:
        parts = {w for w in _words(f"{c} {labels.get(c, '')}") if not _GENERIC.fullmatch(w)}
        hits = {w for w in asked if any(_says(w, p) for p in parts)}
        if all(any(_says(w, p) for w in asked) for p in _words(c)):
            return None  # the question gives this column's full name
        matched[c] = hits
        known |= hits
    if any(w not in known and not _GENERIC.fullmatch(w) for w in asked):
        return None
    best = max((len(h) for h in matched.values()), default=0)
    fit = [c for c in columns if len(matched[c]) == best]
    if len(fit) < MIN_OPTIONS or (column not in fit and not is_log_column(column)):
        return None
    if column in fit:  # the model's own choice first
        fit = [column, *(c for c in fit if c != column)]
    base = " ".join(question.split()).rstrip(" .?!")
    options = [f"{base}: {c}" for c in fit[:MAX_OPTIONS]]
    if any(len(o) > MAX_CLARIFY_OPTION for o in options):
        return None
    return {"question": "Qaysi ko‘rsatkichni prognoz qilay?", "options": options}


# --- what the data allows ----------------------------------------------------------------------------


def _show(ds: Any, name: str) -> str:
    label = column_labels(ds).get(name)
    return f"«{label.split(',')[0]} ({name})»" if label else f"«{name}»"


def data_allows_uz(ds: Any, s: Structure | None) -> str:
    """Plain words: which columns the data has, over what time, and which questions fit it."""
    s = s or Structure()
    numeric = _indicators(ds, s.time)
    groups = [c["name"] for c in ds.columns if c.get("type") == "text"]
    listed = ", ".join(_show(ds, c) for c in numeric[:MAX_LISTED_COLUMNS])
    more = len(numeric) - MAX_LISTED_COLUMNS
    parts = []
    if numeric:
        parts.append(
            f"Bu ma’lumotdagi raqamli ko‘rsatkichlar: {listed}{f' va yana {more} ta' if more > 0 else ''}."
        )
    else:
        parts.append("Bu ma’lumotda raqamli ustun yo‘q, shuning uchun hisob-kitob qilib bo‘lmaydi.")
    if s.panel:
        parts.append(
            f"Ular {s.n_entities} ta obyekt («{s.entity}») bo‘yicha {s.n_periods} davr («{s.time}») uchun "
            "berilgan."
        )
    elif s.series:
        parts.append(f"Ular {s.n_periods} davr («{s.time}») uchun berilgan.")
    elif groups:
        parts.append(f"Guruhlash ustuni: {', '.join(_show(ds, c) for c in groups[:3])}.")
    if numeric:
        # examples on original values, not on ln_ columns, when there are any
        plain = [c for c in numeric if not is_log_column(c)] or numeric
        a = _show(ds, plain[0])
        examples = []
        if s.series and s.n_periods >= FORECAST_MIN_OBS:
            examples.append(f"{a} ni bir necha davrga prognoz qilish")
        if len(plain) > 1:
            examples.append(f"{_show(ds, plain[1])} va {a} o‘rtasidagi bog‘liqlikni baholash")
        examples.append(f"{a} ning o‘rtacha, eng kichik va eng katta qiymatini ko‘rish")
        parts.append(f"Masalan, so‘rash mumkin: {'; '.join(examples)}.")
    return " ".join(parts)
