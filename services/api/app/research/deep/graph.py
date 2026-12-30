"""The deep research StateGraph (ADR-016).

plan → search → write → synthesize → check ⇄ revise (≤ MAX_REVISIONS rounds) → assemble

- plan: the LLM splits the question into 2–4 sub-questions (JSON, validated, one repair request);
- search: academic search for the subject itself and per sub-question; only works with abstracts that mention
  the subject (`evidence.fits`, ADR-040), the closest to the sub-question and the place first; deduplicated
  across sub-questions by DOI or title+year; global numbering [1..n]; at most `per_sub` works per
  sub-question. For a region of Uzbekistan the program also reads official figures (SIAT);
- write: one section per sub-question, citing only that sub-question's sources;
- synthesize: introduction and conclusion from the section drafts (they must cite too);
- check: `check_review` per part (markers, uncited paragraphs, numbers against the sources' abstracts,
  rule 10) plus markers to sources the part was not given;
- revise: only failing parts, with the concrete problems; a revision with more problems than before is
  dropped;
- assemble: the result JSON. A paragraph that still cites nothing after the last revision is removed from
  the part (rule 11: every claim is tied to a source) and named in `removed_paragraphs` and a warning; a
  part that still fails for another reason keeps `ok: false` — never reported as verified.

The LLM never produces numbers that are reported as facts: numbers in the text are only checked against the
sources and flagged when they do not occur there.
"""

import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith.run_helpers import tracing_context
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.connectors.types import Work
from app.llm.complete import Completion, complete
from app.llm.router import NoProviderAvailable
from app.llm.runtime import LLMRuntime
from app.llm.types import LLMError, Message
from app.references.review import (
    HEADING_LINE,
    LIST_ITEM,
    MARKER,
    MIN_PARAGRAPH_CHARS,
    Source,
    is_citation_only,
    preview,
)
from app.research.deep import evidence as ev
from app.research.deep import prompts as P
from app.research.deep.checks import check_part, context_texts, to_sources
from app.research.streaming import read_timeout_of, timeout_message
from app.search import query_builder as qb

log = logging.getLogger(__name__)

SearchFn = Callable[[str], Awaitable[list[Work]]]
CoreSearchFn = Callable[[str, list[str]], Awaitable[list[Work]]]  # (English query, Uzbek names)
FiguresFn = Callable[[str, str, list[ev.Region]], Awaitable[dict[str, Any] | None]]
ProgressFn = Callable[[dict[str, Any]], None]

NODES = ("plan", "search", "write", "synthesize", "check", "revise", "assemble")
INTRO_HEADING, CONCLUSION_HEADING = "Kirish", "Xulosa"


@dataclass(frozen=True)
class Limits:
    min_sub: int = 2
    max_sub: int = 4
    per_sub: int = 5
    max_revisions: int = 2
    plan_tokens: int = 600
    section_tokens: int = 900
    synthesis_tokens: int = 900


@dataclass
class Deps:
    runtime: LLMRuntime
    search: SearchFn
    limits: Limits = field(default_factory=Limits)
    core: CoreSearchFn | None = None  # the subject itself, in the sources of Uzbekistan too
    figures: FiguresFn | None = None  # official figures of the regions named in the question
    tick: Callable[[], None] = lambda: None  # called after every LLM call / search (worker heartbeat)


class DeepResearchError(Exception):
    """A user-facing failure (Uzbek message)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class DeepState(TypedDict, total=False):
    question: str
    subject: list[str]  # names of the subject, the Uzbek one first
    statistics: dict[str, Any] | None  # official figures of the region (`evidence.regional_figures`)
    sub_questions: list[dict[str, str]]  # {question, search_text}
    sources: list[dict[str, Any]]  # {n, work (Work JSON), sub_questions: [index]}
    searches: list[dict[str, Any]]  # per sub-question: found, with_abstract, new, used [n]
    parts: list[
        dict[str, Any]
    ]  # intro, sections, conclusion: {key, kind, heading, text, allowed, check, ...}
    round: int
    warnings: list[str]
    llm: list[dict[str, str]]
    result: dict[str, Any]


# ---------------------------------------------------------------- plan parsing


class SubQuestion(BaseModel):
    question: str = Field(min_length=5, max_length=400)
    search_text: str = Field(min_length=2, max_length=200)

    @field_validator("question")
    @classmethod
    def _question(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("search_text", mode="before")
    @classmethod
    def _one(cls, v: Any) -> Any:
        """The real model also returned several queries in a list (2026-12-30): the first is used."""
        return next((x for x in v if isinstance(x, str) and x.strip()), "") if isinstance(v, list) else v

    @field_validator("search_text")
    @classmethod
    def _search_text(cls, v: str) -> str:
        cleaned = qb.clean_term(v)
        if len(cleaned) < 2:
            raise ValueError("empty search text")
        return cleaned


class Plan(BaseModel):
    subject: str = ""
    subject_en: list[str] = Field(default_factory=list)
    sub_questions: list[SubQuestion] = Field(min_length=1)

    @field_validator("subject", mode="before")
    @classmethod
    def _subject(cls, v: Any) -> str:
        return qb.clean_term(v) if isinstance(v, str) else ""

    @field_validator("subject_en", mode="before")
    @classmethod
    def _names(cls, v: Any) -> list[str]:
        """A missing or misshapen subject must not throw a good plan away."""
        items = [v] if isinstance(v, str) else v if isinstance(v, list) else []
        return [t for t in (qb.clean_term(x) for x in items if isinstance(x, str)) if t][:4]


def parse_plan(raw: str, limits: Limits) -> Plan:
    """Bare JSON or JSON in ```json fences / surrounding text. Raises ValueError with an Uzbek reason."""
    text = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("javobda JSON obyekti yo‘q")
        text = text[start : end + 1]
    try:
        plan = Plan.model_validate(json.loads(text))
    except json.JSONDecodeError as e:
        raise ValueError("JSON sintaksisi noto‘g‘ri") from e
    except ValidationError as e:
        raise ValueError("JSON tuzilishi formatga mos emas") from e
    out: list[SubQuestion] = []
    seen: set[str] = set()
    for sq in plan.sub_questions:
        key = sq.search_text.casefold()
        if key not in seen:
            seen.add(key)
            out.append(sq)
    if len(out) < limits.min_sub:
        raise ValueError(f"kamida {limits.min_sub} ta turli kichik savol kerak")
    return plan.model_copy(update={"sub_questions": out[: limits.max_sub]})


# ---------------------------------------------------------------- helpers


def work_keys(w: Work) -> list[str]:
    title = re.sub(r"\W+", " ", w.title.casefold()).strip()
    keys = [f"t:{title}|{w.year or ''}"]
    if w.doi:
        keys.insert(0, f"doi:{w.doi}")
    return keys


def unique_works(works: list[Work]) -> list[Work]:
    seen: set[str] = set()
    out = []
    for w in works:
        keys = work_keys(w)
        if seen.isdisjoint(keys):
            out.append(w)
        seen.update(keys)
    return out


def problem_count(check: dict[str, Any]) -> int:
    return (
        (5 if check.get("no_citations") else 0)
        + len(check.get("invalid_markers") or [])
        + len(check.get("paragraphs_without_citation") or [])
        + len((check.get("numbers") or {}).get("unverified") or [])
        + int(bool(check.get("truncated")))
    )


_NOISE_LINE = re.compile(r"^\s*[*_\-\u2013\u2014\u2022]+\s*$")
_ESCAPED = re.compile(r"\\([*_#`])")  # "\*1." -> "*1."
_STAR_NUMBER = re.compile(r"^([ \t]*)\*(?=\d+[.)])", re.MULTILINE)  # "*1." (footnote) -> "1."
_STAR_BULLET = re.compile(r"^([ \t]*)\*[ \t]+(?=\S)", re.MULTILINE)  # "* x" -> "- x"
_ITALIC = re.compile(r"(?<![*\w])\*(?![\s*])([^*\n]+?)(?<![\s*])\*(?![*\w])")  # *x* -> x (bold ** kept)
# "¹ Matn [4]." — a footnote line with no anchor in the text: kept as a plain sentence. Line start only, so
# "km²" or "10⁻²⁴" inside a sentence are untouched.
_FOOTNOTE_MARK = re.compile(r"^([ \t]*)[\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+[ \t]+(?=\S)", re.MULTILINE)
# "… [10]. $^{1}$" — the same as LaTeX, hanging on nothing ("R$^2$" and "$R^{2}$" have a letter before it)
_FOOTNOTE_LATEX = re.compile(r"(?<!\w)[ \t]*\$\s*\^\s*\{?\d{1,2}\}?\s*\$")
# "**Xulosa:** Matn" — an inline label at a paragraph start (bold, with a colon); dropped when it repeats the
# part's heading, which the program adds itself.
_LEAD_LABEL = re.compile(r"^([ \t]*)\*\*([^*\n]{1,60}?)\s*(?::\s*\*\*|\*\*\s*:)[ \t]*", re.MULTILINE)
_APOSTROPHES = re.compile("[\u02bb\u02bc\u2018\u2019'`]")
_SENTENCE_END = re.compile(r"[.!?\u2026][\u00bb\u201d)\]]*(?=\s|$)")


def _norm(s: str) -> str:
    return re.sub(r"[\W_]+", "", _APOSTROPHES.sub("", s).casefold())


def _is_title(line: str, heading: str) -> bool:
    """A model-written title line: the program adds the heading itself (prompt rule 6)."""
    s = line.strip()
    if re.match(r"^#{1,6}\s", s) or re.fullmatch(r"\*\*[^*]+\*\*:?", s):
        return True
    if heading and _norm(s.strip("*#: ")) == _norm(heading):
        return True
    # Every paragraph must cite (rule 3), so a short first line without a marker or a full stop is a title.
    return len(s) < 150 and not MARKER.search(s) and not re.search(r"[.!?:;,]$", s)


def clean_text(text: str, heading: str = "") -> str:
    """Strip code fences, a repeated title line and stray Markdown (lone '*' or '---', escapes, *italic*),
    anchorless footnote marks (¹ ²), an inline label that repeats the heading ("**Xulosa:** …") and lines
    that are only citation markers ("[1]\n[2]…", a makeshift reference list the prompt forbids: rule 6)."""
    t = _ESCAPED.sub(r"\1", text.strip())
    t = _ITALIC.sub(r"\1", t)
    t = _STAR_BULLET.sub(r"\1- ", _STAR_NUMBER.sub(r"\1", t))
    t = _FOOTNOTE_LATEX.sub("", _FOOTNOTE_MARK.sub(r"\1", t))
    if heading:
        t = _LEAD_LABEL.sub(lambda m: m.group(1) if _norm(m.group(2)) == _norm(heading) else m.group(0), t)
    m = re.fullmatch(r"```[a-zA-Z]*\s*(.*?)\s*```", t, re.DOTALL)
    lines = [
        ln
        for ln in (m.group(1) if m else t).split("\n")
        if not _NOISE_LINE.match(ln) and not is_citation_only(ln)
    ]
    while lines and not lines[0].strip():
        lines.pop(0)
    if len(lines) > 1 and _is_title(lines[0], heading):
        lines.pop(0)
    return re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", "\n".join(lines)).strip()


def is_truncated(c: Completion, max_tokens: int) -> bool:
    """The answer hit the output-token limit, so its last sentence is probably cut off."""
    return c.output_tokens is not None and c.output_tokens >= max_tokens


def cut_incomplete(text: str) -> str:
    """Drop an unfinished last sentence (kept whole when no sentence end is found)."""
    t = text.rstrip()
    ends = list(_SENTENCE_END.finditer(t))
    if not ends or ends[-1].end() == len(t):
        return t
    return t[: ends[-1].end()]


def checked(
    part: dict[str, Any], n_sources: int, contexts: list[str], sources: list[Source] | None = None
) -> dict[str, Any]:
    check = check_part(part["text"], part["allowed"], n_sources, contexts, sources)
    if part.get("truncated"):
        check["truncated"] = True
        check["ok"] = False
    return check


def drop_uncited(text: str) -> tuple[str, list[str]]:
    """Remove the units `check_review` counts as uncited paragraphs (a paragraph, or a list item, of at least
    MIN_PARAGRAPH_CHARS with no [n] marker), grouped exactly as `citation_units` groups them. Heading lines
    and short lines stay. Returns the new text and a preview of every removed unit."""
    removed: list[str] = []
    blocks: list[str] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        units: list[list[str]] = []
        current: list[str] | None = None
        for line in block.split("\n"):
            if not line.strip():
                continue
            if HEADING_LINE.match(line):
                units.append([line])
                current = None
                continue
            if current is None or LIST_ITEM.match(line):
                current = []
                units.append(current)
            current.append(line)
        kept: list[str] = []
        for unit in units:
            joined = " ".join(" ".join(ln.strip() for ln in unit).split())
            is_heading = len(unit) == 1 and HEADING_LINE.match(unit[0])
            if not is_heading and len(joined) >= MIN_PARAGRAPH_CHARS and not MARKER.search(joined):
                removed.append(preview(joined))
            else:
                kept.extend(unit)
        if kept:
            blocks.append("\n".join(kept))
    return "\n\n".join(blocks), removed


REMOVED_WARNING = (
    "«{heading}» qismidan manbaga bog‘lanmagan {count} ta xatboshi olib tashlandi: "
    "qayta yozishdan keyin ham ularda iqtibos yo‘q edi."
)


def without_uncited(
    part: dict[str, Any], n_sources: int, contexts: list[str], sources: list[Source] | None = None
) -> dict[str, Any]:
    """The part with its still-uncited paragraphs removed (after the last revision). Kept as it is when it
    has none, or when nothing citing would remain (then it stays marked as failing)."""
    if not part["check"].get("paragraphs_without_citation"):
        return part
    text, removed = drop_uncited(part["text"])
    if not removed or not text.strip():
        return part
    candidate = {**part, "text": text}
    check = checked(candidate, n_sources, contexts, sources)
    if check.get("no_citations"):
        return part
    return {**candidate, "check": check, "removed_paragraphs": removed}


def needs_revision(state: DeepState, limits: Limits) -> bool:
    failing = any(not p["check"]["ok"] for p in state.get("parts", []))
    return failing and state.get("round", 0) < limits.max_revisions


def next_node(node: str, state: DeepState, limits: Limits) -> str | None:
    if node == "check":
        return "revise" if needs_revision(state, limits) else "assemble"
    return {
        "plan": "search",
        "search": "write",
        "write": "synthesize",
        "synthesize": "check",
        "revise": "check",
    }.get(node)


def _add_llm(state: DeepState, c: Completion) -> list[dict[str, str]]:
    item = {"provider": c.provider, "model": c.model, "locality": c.locality}
    used = list(state.get("llm", []))
    if item not in used:
        used.append(item)
    return used


# ---------------------------------------------------------------- graph


def build_graph(deps: Deps):
    limits = deps.limits

    async def llm(messages: list[Message], max_tokens: int) -> Completion:
        try:
            result = await complete(
                deps.runtime,
                messages,
                local_only=False,
                sensitive_detected=False,
                max_output_tokens=max_tokens,
            )
        except NoProviderAvailable as e:
            if read_timeout_of(e.errors):
                seconds = deps.runtime.settings.llm_read_timeout_seconds
                raise DeepResearchError("llm_timeout", timeout_message(seconds, "Chuqur tadqiqot")) from e
            raise DeepResearchError(
                "no_provider", "Til modeli hozir mavjud emas. Birozdan keyin qayta urinib ko‘ring."
            ) from e
        except LLMError as e:
            raise DeepResearchError(
                "llm_interrupted", f"Til modeli javobi uzilib qoldi ({e.provider}). Qayta urinib ko‘ring."
            ) from e
        deps.tick()
        return result

    def sources_of(state: DeepState) -> list[Source]:
        return to_sources(state.get("sources", []))

    def contexts(state: DeepState) -> list[str]:
        return context_texts(state["question"], state.get("sub_questions", []), sources_of(state))

    def part_messages(state: DeepState, part: dict[str, Any]) -> list[Message]:
        sources = sources_of(state)
        if part["kind"] == "section":
            allowed = set(part["allowed"])
            given = [s for s in sources if s.n in allowed]
            places = {s["n"]: s["place"] for s in state["sources"] if s.get("place")}
            return P.section_messages(state["question"], part["heading"], given, places)
        sections = [(p["heading"], p["text"]) for p in state["parts"] if p["kind"] == "section"]
        return P.synthesis_messages(part["kind"], state["question"], sections, sources)

    async def plan(state: DeepState) -> DeepState:
        messages = P.plan_messages(state["question"])
        first = await llm(messages, limits.plan_tokens)
        used = _add_llm(state, first)
        try:
            made = parse_plan(first.text, limits)
        except ValueError as e:
            log.info("deep_research: plan repair (%s)", e)
            second = await llm([*messages, *P.plan_repair(first.text, str(e))], limits.plan_tokens)
            used = _add_llm({"llm": used}, second)
            try:
                made = parse_plan(second.text, limits)
            except ValueError as e2:
                raise DeepResearchError(
                    "plan_failed",
                    "Model savolni kichik savollarga bo‘la olmadi. "
                    "Savolni aniqroq yozib qayta urinib ko‘ring.",
                ) from e2
        # The Uzbek name first: `subject[0]` is also what the local sources and the figures are asked for.
        names = [made.subject, *made.subject_en] if made.subject else []
        return {
            "sub_questions": [sq.model_dump() for sq in made.sub_questions],
            "subject": names,
            "llm": used,
        }

    async def search(state: DeepState) -> DeepState:
        question = state["question"]
        warnings = list(state.get("warnings", []))
        subject = state.get("subject", [])
        english, wrong = ev.known_subject(subject[0], subject[1:]) if subject else ([], None)
        names_en = ev.subject_names(english)
        names = ev.subject_names([*subject[:1], *english])
        regions = ev.regions_in(question)
        national = bool(regions) or ev.about_uzbekistan(question)
        filtering = ev.usable(names)
        if not filtering:
            warnings.append(P.NOT_FILTERED)

        def keep(works: list[Work]) -> list[Work]:
            readable = [w for w in works if (w.abstract or "").strip()]
            return [w for w in readable if ev.fits(w, names)] if filtering else readable

        common: list[Work] = []
        if deps.core is not None and filtering:
            for text in ev.core_queries(names_en, regions, national):
                common += keep(await deps.core(text, names[:1]))
                deps.tick()

        sources: list[dict[str, Any]] = []
        index: dict[str, int] = {}
        searches: list[dict[str, Any]] = []

        def number_of(w: Work) -> int | None:
            return next((index[k] for k in work_keys(w) if k in index), None)

        def times_used(w: Work) -> int:
            n = number_of(w)
            return len(sources[n - 1]["sub_questions"]) if n else 0

        for i, sq in enumerate(state["sub_questions"]):
            text = ev.with_subject(sq["search_text"], names_en, wrong) if filtering else sq["search_text"]
            works = await deps.search(text)
            deps.tick()
            candidates = unique_works([*keep(works), *common])
            if filtering:
                candidates = ev.choose(
                    candidates,
                    names=names,
                    search_text=text,
                    regions=regions,
                    national=national,
                    used=times_used,
                    limit=limits.per_sub,
                )
            used: list[int] = []
            new = 0
            for w in candidates[: limits.per_sub]:
                n = number_of(w)
                if n is None:
                    n = len(sources) + 1
                    item = {"n": n, "work": w.model_dump(mode="json"), "sub_questions": [i]}
                    if place := ev.place_label(w, regions):
                        item["place"] = place
                    sources.append(item)
                    new += 1
                elif n in used:
                    continue
                else:
                    sources[n - 1]["sub_questions"].append(i)
                for k in work_keys(w):
                    index.setdefault(k, n)
                used.append(n)
            searches.append(
                {
                    "search_text": text,
                    "found": len(works),
                    "with_abstract": sum(1 for w in works if (w.abstract or "").strip()),
                    "relevant": len(keep(works)) if filtering else None,
                    "new": new,
                    "used": sorted(used),
                }
            )
            if not used:
                warnings.append(
                    f"«{sq['question']}» bo‘yicha annotatsiyasi bor manba topilmadi — bu bo‘lim yozilmadi."
                )
        if not sources:
            raise DeepResearchError(
                "no_sources",
                "Ilmiy bazalarda savol mavzusiga mos, annotatsiyasi bor manba topilmadi yoki qidiruv "
                "manbalari javob bermadi. Savolni boshqacha yozib ko‘ring.",
            )
        statistics = None
        if regions and deps.figures is not None:
            statistics = await deps.figures(question, names[0] if names else "", regions)
            deps.tick()
        if regions:
            # First, because it decides how the whole report is to be read.
            warnings = [*P.region_notes(regions, sources, statistics is not None), *warnings]
        return {"sources": sources, "searches": searches, "warnings": warnings, "statistics": statistics}

    async def write(state: DeepState) -> DeepState:
        parts: list[dict[str, Any]] = []
        used = list(state.get("llm", []))
        for i, (sq, found) in enumerate(zip(state["sub_questions"], state["searches"], strict=True)):
            if not found["used"]:
                continue
            part = {
                "key": f"s{i + 1}",
                "kind": "section",
                "heading": sq["question"],
                "search_text": sq["search_text"],
                "allowed": found["used"],
                "text": "",
                "revisions": 0,
            }
            c = await llm(part_messages(state, part), limits.section_tokens)
            used = _add_llm({"llm": used}, c)
            part["text"] = clean_text(c.text, part["heading"])
            part["truncated"] = is_truncated(c, limits.section_tokens)
            parts.append(part)
        return {"parts": parts, "llm": used}

    async def synthesize(state: DeepState) -> DeepState:
        everything = [s["n"] for s in state["sources"]]
        used = list(state.get("llm", []))
        out: dict[str, dict[str, Any]] = {}
        for kind, heading in (("intro", INTRO_HEADING), ("conclusion", CONCLUSION_HEADING)):
            part = {"key": kind, "kind": kind, "heading": heading, "allowed": everything, "revisions": 0}
            c = await llm(part_messages(state, part), limits.synthesis_tokens)
            used = _add_llm({"llm": used}, c)
            part["text"] = clean_text(c.text, heading)
            part["truncated"] = is_truncated(c, limits.synthesis_tokens)
            out[kind] = part
        return {"parts": [out["intro"], *state["parts"], out["conclusion"]], "llm": used}

    async def check(state: DeepState) -> DeepState:
        n, ctx, srcs = len(state["sources"]), contexts(state), sources_of(state)
        parts = [{**p, "check": checked(p, n, ctx, srcs)} for p in state["parts"]]
        return {"parts": parts, "round": state.get("round", 0)}

    async def revise(state: DeepState) -> DeepState:
        n, ctx, srcs = len(state["sources"]), contexts(state), sources_of(state)
        used = list(state.get("llm", []))
        parts = []
        for p in state["parts"]:
            if p["check"]["ok"]:
                parts.append(p)
                continue
            found = P.problems(p["check"], p["allowed"])
            messages = P.revise_messages(part_messages(state, p), p["text"], found)
            max_tokens = limits.section_tokens if p["kind"] == "section" else limits.synthesis_tokens
            c = await llm(messages, max_tokens)
            used = _add_llm({"llm": used}, c)
            text = clean_text(c.text, p["heading"])
            candidate = {**p, "text": text, "truncated": is_truncated(c, max_tokens)}
            new_check = checked(candidate, n, ctx, srcs)
            p = {**p, "revisions": p["revisions"] + 1}
            if candidate["text"] and problem_count(new_check) <= problem_count(p["check"]):
                p.update(text=candidate["text"], truncated=candidate["truncated"], check=new_check)
            else:
                p["rejected_revisions"] = p.get("rejected_revisions", 0) + 1
            parts.append(p)
        return {"parts": parts, "round": state.get("round", 0) + 1, "llm": used}

    async def assemble(state: DeepState) -> DeepState:
        n, ctx, srcs = len(state["sources"]), contexts(state), sources_of(state)
        parts = [without_uncited(p, n, ctx, srcs) for p in state["parts"]]
        return {"result": assemble_result({**state, "parts": parts})}

    g = StateGraph(DeepState)
    for name, fn in (
        ("plan", plan),
        ("search", search),
        ("write", write),
        ("synthesize", synthesize),
        ("check", check),
        ("revise", revise),
        ("assemble", assemble),
    ):
        g.add_node(name, fn)
    g.add_edge(START, "plan")
    g.add_edge("plan", "search")
    g.add_edge("search", "write")
    g.add_edge("write", "synthesize")
    g.add_edge("synthesize", "check")
    g.add_conditional_edges(
        "check",
        lambda s: "revise" if needs_revision(s, limits) else "assemble",
        {"revise": "revise", "assemble": "assemble"},
    )
    g.add_edge("revise", "check")
    g.add_edge("assemble", END)
    return g.compile()


TRUNCATED_WARNING = (
    "«{heading}» qismi javob uzunligi chegarasida uzilib qoldi; matn oxirgi to‘liq gapgacha qisqartirildi."
)


def assemble_result(state: DeepState) -> dict[str, Any]:
    truncated = [p["heading"] for p in state["parts"] if p.get("truncated")]
    parts = [
        {
            "key": p["key"],
            "kind": p["kind"],
            "heading": p["heading"],
            "text": cut_incomplete(p["text"]) if p.get("truncated") else p["text"],
            "sources": p["allowed"],
            "check": p["check"],
            "revisions": p["revisions"],
            "removed_paragraphs": p.get("removed_paragraphs", []),
            **({"search_text": p["search_text"]} if p["kind"] == "section" else {}),
        }
        for p in state["parts"]
    ]
    cited = {n for p in parts for n in p["check"]["cited"]}
    failed = [p["heading"] for p in parts if not p["check"]["ok"]]
    return {
        "question": state["question"],
        "sub_questions": state["sub_questions"],
        "parts": parts,
        "sources": state["sources"],
        "statistics": state.get("statistics"),
        "text": "\n\n".join(f"## {p['heading']}\n\n{p['text']}" for p in parts),
        "check": {
            "ok": not failed,
            "failed_parts": failed,
            "revision_rounds": state.get("round", 0),
            "invalid_markers": list(dict.fromkeys(m for p in parts for m in p["check"]["invalid_markers"])),
            "unverified_numbers": list(
                dict.fromkeys(x for p in parts for x in p["check"]["numbers"]["unverified"])
            ),
            "uncited_sources": [s["n"] for s in state["sources"] if s["n"] not in cited],
        },
        "searches": [
            {**sq, **found} for sq, found in zip(state["sub_questions"], state["searches"], strict=True)
        ],
        "warnings": [
            *state.get("warnings", []),
            *(
                REMOVED_WARNING.format(heading=p["heading"], count=len(p["removed_paragraphs"]))
                for p in parts
                if p["removed_paragraphs"]
            ),
            *(TRUNCATED_WARNING.format(heading=h) for h in truncated),
        ],
        "llm": state.get("llm", []),
    }


def progress_of(node: str, state: DeepState, completed: list[str], limits: Limits) -> dict[str, Any]:
    parts = state.get("parts", [])
    return {
        "node": node,
        "next": next_node(node, state, limits),
        "completed": completed,
        "sub_questions": [sq["question"] for sq in state.get("sub_questions", [])],
        "sources": len(state.get("sources", [])),
        "sections": sum(1 for p in parts if p["kind"] == "section"),
        "revision_round": state.get("round", 0),
        "failing_parts": sum(1 for p in parts if "check" in p and not p["check"]["ok"]),
    }


async def run_deep_research(
    question: str, deps: Deps, on_progress: ProgressFn | None = None
) -> dict[str, Any]:
    """Run the graph; `on_progress` gets a summary after every node. Raises DeepResearchError.

    LangSmith tracing is forced off: the question and sources never leave for a tracing service (ADR-016)."""
    graph = build_graph(deps)
    state: DeepState = {"question": question, "round": 0, "warnings": [], "llm": []}
    completed: list[str] = []
    with tracing_context(enabled=False):
        async for chunk in graph.astream(state, stream_mode="updates"):
            for node, update in chunk.items():
                state.update(update or {})
                completed.append(node)
                if on_progress is not None:
                    on_progress(progress_of(node, state, list(completed), deps.limits))
    return state["result"]
