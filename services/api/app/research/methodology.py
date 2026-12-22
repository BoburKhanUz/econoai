"""Methodology (A5), research questions and hypotheses (A6), and deterministic hypothesis tests.

- The LLM only *chooses*: method ids from `methods_kb.METHODS`, research questions as text, and hypotheses as
  (y, x_main, controls, expected sign, tool). Method descriptions and references come from the curated table;
  H0/H1 wording and tool parameters are assembled by code and validated against the dataset's columns
  (`assistant.validate_plan`), with one repair round.
- A hypothesis is tested by running the real tool (`runs.execute`) and reading the coefficient of `x_main`:
  the verdict (supported / opposite sign / not significant) is computed here, never by the model (rule 10).
Privacy (ADR-009): a confidential dataset or sensitive data in the question makes the LLM call local-only.
"""

import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analysis import runs
from app.analysis.assistant import PlanError, validate_plan
from app.analysis.numbers import check_numbers
from app.analysis.panel import HAUSMAN_ALPHA
from app.analysis.types import AnalysisResult
from app.chat.sse import sse_event
from app.datasets.column_labels import column_labels, columns_for_prompt
from app.datasets.service import get_owned
from app.db.models import Dataset
from app.llm.privacy import detect_sensitive
from app.llm.runtime import LLMRuntime
from app.llm.types import GenerationParams, Message
from app.research.methods_kb import METHODS, catalog_for_prompt
from app.research.streaming import TextSink, error_event, stream_text

log = logging.getLogger(__name__)
HYPOTHESIS_TOOLS = ("ols", "panel")
MAX_METHODS, MAX_QUESTIONS, MAX_HYPOTHESES = 4, 5, 5
PLAN_MAX_TOKENS = 1200
Sign = Literal["+", "-"]

PROMPT = """Siz iqtisodiy tadqiqot metodologiyasi bo‘yicha maslahatchisiz. Tadqiqotchining savoli uchun
usul tanlaysiz, tadqiqot savollari va tekshiriladigan gipotezalarni shakllantirasiz. Hisob-kitob qilmaysiz.

Usullar katalogi (faqat shu id lardan tanlang):
{catalog}

{dataset}

Javobni FAQAT bitta JSON obyekt sifatida yozing, boshqa matnsiz:
{{"methods": [{{"id": "<katalogdagi id>", "why": "<nega mos — 1–2 gap>"}}],
 "research_questions": ["<savol>"],
 "hypotheses": [{{"statement": "<gipoteza matni>", "y": "<natija o‘zgaruvchisi>", "x_main": "<asosiy omil>",
   "controls": ["<nazorat o‘zgaruvchisi>"], "expected_sign": "+" yoki "-", "tool": "ols" yoki "panel",
   "entity": "<panel obyekt ustuni yoki null>", "time": "<panel vaqt ustuni yoki null>"}}]}}
Qoidalar:
1. 1–3 ta usul, 2–4 ta tadqiqot savoli, 2–4 ta gipoteza. Matnlar o‘zbek tilida (lotin yozuvida).
2. Raqam, natija yoki manba o‘ylab topmang — gipoteza kutilayotgan yo‘nalishni aytadi, natijani emas.
3. {columns_rule}"""

WITH_DATASET = """Ma’lumotlar to‘plami: «{title}», {rows} qator.
Ustunlar (nom: tur — ma’nosi, agar manbada berilgan bo‘lsa):
{columns}"""
NO_DATASET = "Ma’lumotlar to‘plami berilmagan."
COLUMNS_RULE = (
    "y, x_main, controls, entity va time — aynan yuqoridagi ustun nomlari. Hudud/firma va yil bo‘yicha "
    "takrorlanadigan jadval uchun tool «panel» va entity/time ni yozing, aks holda «ols»."
)
NO_COLUMNS_RULE = "y va x_main — o‘zgaruvchilarning qisqa o‘zbekcha nomi; tool, entity, time — null."
REPAIR_PROMPT = "Javobda xato bor: {error} Tuzatilgan JSON obyektni qaytaring (faqat JSON)."


class MethodologyError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class MethodologyIn(BaseModel):
    question: str = Field(min_length=10, max_length=1000)
    dataset_id: uuid.UUID | None = None


class HypothesisSpec(BaseModel):
    statement: str = Field(min_length=3, max_length=500)
    y: str = Field(min_length=1, max_length=200)
    x_main: str = Field(min_length=1, max_length=200)
    controls: list[str] = Field(default_factory=list, max_length=19)
    expected_sign: Sign
    tool: Literal["ols", "panel"]
    entity: str | None = None
    time: str | None = None
    time_effects: bool = False


class HypothesisTestIn(HypothesisSpec):
    dataset_id: uuid.UUID
    alpha: Literal[0.01, 0.05, 0.1] = 0.05


def h0_h1(y: str, x: str, sign: str) -> tuple[str, str]:
    direction, rel = ("ijobiy", ">") if sign == "+" else ("salbiy", "<")
    return (
        f"H0: «{x}» ning «{y}» ga ta’siri yo‘q (β = 0).",
        f"H1: «{x}» «{y}» ga {direction} ta’sir qiladi (β {rel} 0).",
    )


def tool_params(h: HypothesisSpec) -> dict[str, Any]:
    x = list(dict.fromkeys([h.x_main, *[c for c in h.controls if c and c != h.x_main]]))
    params: dict[str, Any] = {"y": h.y, "x": x}
    if h.tool == "panel":
        params.update(entity=h.entity or "", time=h.time or "", model="compare", time_effects=h.time_effects)
    return params


def resolve_hypothesis(h: HypothesisSpec, ds: Dataset) -> tuple[dict[str, Any], str, list[str]]:
    """Validated tool params (columns resolved), the resolved x_main and corrections. Raises PlanError."""
    if h.tool == "panel" and not (h.entity and h.time):
        raise PlanError("Panel gipoteza uchun entity va time ustunlari kerak.")
    tool, params, corrections = validate_plan({"tool": h.tool, "params": tool_params(h)}, ds)
    assert tool == h.tool
    x_main = params["x"][0]
    return params, x_main, corrections


def plan_messages(question: str, ds: Dataset | None) -> list[Message]:
    if ds is not None:
        cols = columns_for_prompt(ds, missing=False)
        dataset, rule = WITH_DATASET.format(title=ds.title, rows=ds.rows, columns=cols), COLUMNS_RULE
    else:
        dataset, rule = NO_DATASET, NO_COLUMNS_RULE
    system = PROMPT.format(catalog=catalog_for_prompt(), dataset=dataset, columns_rule=rule)
    return [Message("system", system), Message("user", f"Tadqiqot savoli: {question}")]


def _texts(v: Any, limit: int, chars: int) -> list[str]:
    if not isinstance(v, list):
        return []
    out = [" ".join(str(s).split())[:chars] for s in v if isinstance(s, str) and s.strip()]
    return list(dict.fromkeys(out))[:limit]


def _spec_key(item: dict[str, Any]) -> tuple:
    """Hypotheses with the same variables, model and sign test the same thing, whatever the wording."""
    spec = item.get("spec") or {}
    return (
        item["y"],
        item["x_main"],
        tuple(sorted(spec.get("controls") or [])),
        item.get("tool"),
        bool(spec.get("time_effects")),
        item["expected_sign"],
    )


def validate_answer(data: dict[str, Any], ds: Dataset | None) -> dict[str, Any]:
    """Turns the model's JSON into the response body. Raises PlanError when nothing usable is left."""
    dropped: list[str] = []
    methods: list[dict[str, Any]] = []
    for m in data.get("methods") or []:
        mid = m.get("id") if isinstance(m, dict) else m
        if not isinstance(mid, str) or mid not in METHODS:
            dropped.append(f"Katalogda yo‘q usul: {mid}")
            continue
        if any(x["id"] == mid for x in methods):
            continue
        why = " ".join(str(m.get("why") or "").split())[:400] if isinstance(m, dict) else ""
        methods.append({**METHODS[mid].as_dict(), "why": why})
    questions = _texts(data.get("research_questions"), MAX_QUESTIONS, 300)

    hypotheses: list[dict[str, Any]] = []
    errors: list[str] = []
    for raw in data.get("hypotheses") or []:
        if not isinstance(raw, dict):
            continue
        if ds is None:
            raw = {**raw, "tool": "ols", "entity": None, "time": None}
        try:
            h = HypothesisSpec.model_validate({**raw, "controls": raw.get("controls") or []})
        except ValueError:
            errors.append(f"Gipoteza maydonlari to‘liq emas: {str(raw.get('statement'))[:60]}")
            continue
        item: dict[str, Any] = {"statement": " ".join(h.statement.split()), "expected_sign": h.expected_sign}
        if ds is None:
            item.update(y=h.y, x_main=h.x_main, testable=False, tool=None, params=None, spec=None)
        else:
            try:
                params, x_main, corrections = resolve_hypothesis(h, ds)
            except PlanError as e:
                errors.append(f"«{h.statement[:60]}»: {e}")
                continue
            spec = h.model_copy(
                update={
                    "y": params["y"],
                    "x_main": x_main,
                    "controls": params["x"][1:],
                    "entity": params.get("entity"),
                    "time": params.get("time"),
                }
            )
            item.update(
                y=params["y"],
                x_main=x_main,
                testable=True,
                tool=h.tool,
                params=params,
                corrections=corrections,
                spec=spec.model_dump(),
            )
        item["h0"], item["h1"] = h0_h1(item["y"], item["x_main"], h.expected_sign)
        key = _spec_key(item)
        if any(_spec_key(x) == key for x in hypotheses):
            errors.append(f"Takroriy gipoteza (bir xil o‘zgaruvchilar va ishora): «{item['statement'][:60]}»")
            continue
        hypotheses.append(item)
        if len(hypotheses) >= MAX_HYPOTHESES:
            break
    if not methods and not hypotheses:
        raise PlanError("Katalogdagi usul ham, to‘g‘ri gipoteza ham yo‘q. " + " ".join(errors[:3]))
    if ds is not None and not hypotheses and errors:
        raise PlanError(" ".join(errors[:3]))
    for i, h in enumerate(hypotheses, start=1):
        h["n"] = i
    return {
        "methods": methods,
        "research_questions": questions,
        "hypotheses": hypotheses,
        "dropped": dropped + errors,
    }


def prepare(db: Session, user_id: int, body: MethodologyIn) -> tuple[Dataset | None, bool, list[str]]:
    ds = None
    if body.dataset_id is not None:
        ds = get_owned(db, user_id, body.dataset_id)
        db.expunge(ds)
    findings = [f.label_uz for f in detect_sensitive(body.question)]
    return ds, bool(findings), findings


# SSE error code -> HTTP status of the non-streaming endpoint (same failures, same Uzbek messages)
ERROR_STATUS = {"llm_timeout": 504, "stream_interrupted": 502, "plan_invalid": 502, "internal": 500}
PLAN_PARAMS = GenerationParams(max_output_tokens=PLAN_MAX_TOKENS, temperature=0.0)
PRIVACY_REASON = "Ma’lumotlar to‘plami yoki savol maxfiy"


def _finish(
    body: dict[str, Any], question: str, ds: Dataset | None, local_only: bool, findings: list[str]
) -> dict[str, Any]:
    text = " ".join(
        [m["why"] for m in body["methods"]]
        + body["research_questions"]
        + [h["statement"] for h in body["hypotheses"]]
    )
    contexts = [question, *(c["name"] for c in (ds.columns if ds is not None else []))]
    contexts += list(column_labels(ds).values()) if ds is not None else []
    body.update(
        check=check_numbers(text, [], contexts).as_dict(),
        dataset={"id": str(ds.id), "title": ds.title} if ds is not None else None,
        local_only=local_only,
        privacy_findings=findings,
    )
    return body


async def stream_suggest(
    runtime: LLMRuntime, question: str, ds: Dataset | None, sensitive: bool, findings: list[str]
) -> AsyncIterator[str]:
    """Methodology as SSE: meta, stage {stage, attempt}, start, delta, done {<result>, latency_ms} / error.

    The model's JSON streams as `delta` events (the client shows progress, not the raw text); every token and
    the 15 s keep-alive ping reach the client, so a slow CPU answer is no longer cut by the web proxy's
    300 s header timeout (R-1). The answer is validated after each attempt, with one repair round."""
    t0 = time.monotonic()
    local_only = bool(sensitive or (ds is not None and ds.confidential))
    yield sse_event(
        "meta",
        {
            "dataset": {"id": str(ds.id), "title": ds.title} if ds is not None else None,
            "local_only": local_only,
            "privacy_findings": findings,
        },
    )
    messages = plan_messages(question, ds)
    last_error = ""
    for attempt in (1, 2):
        yield sse_event("stage", {"stage": "plan" if attempt == 1 else "repair", "attempt": attempt})
        sink = TextSink()
        async for ev in stream_text(
            runtime,
            messages,
            sink,
            sensitive=sensitive,
            local_only=local_only,
            what="Metodologiya",
            privacy_reason=PRIVACY_REASON,
            params=PLAN_PARAMS,
        ):
            yield ev
        if not sink.ok:  # stream_text has sent the error event
            return
        try:
            body = validate_answer(parse_object(sink.text), ds)
        except PlanError as e:
            last_error = str(e)
            log.info("research.methodology: attempt %d rejected: %s", attempt, last_error)
            messages = [
                *messages,
                Message("assistant", sink.text[:3000]),
                Message("user", REPAIR_PROMPT.format(error=last_error)),
            ]
            continue
        body = _finish(body, question, ds, local_only, findings)
        body["llm"] = {**sink.llm(), "attempts": attempt}
        body["latency_ms"] = round((time.monotonic() - t0) * 1000)
        yield sse_event("done", body)
        return
    yield error_event("plan_invalid", f"Model javobidan metodologiya rejasini ajratib bo‘lmadi: {last_error}")


async def suggest(
    runtime: LLMRuntime, question: str, ds: Dataset | None, sensitive: bool, findings: list[str]
) -> dict[str, Any]:
    """Non-streaming form of `stream_suggest` (scripts and API clients): the `done` body, or
    MethodologyError with the stream's Uzbek message. Behind the web proxy use the stream: a CPU answer can
    take longer than the proxy waits for headers."""
    async for raw in stream_suggest(runtime, question, ds, sensitive, findings):
        if not raw.startswith("event: "):
            continue  # keep-alive ping
        head, data = raw.split("\n", 1)
        event = head.removeprefix("event: ")
        if event == "done":
            body = json.loads(data.removeprefix("data: "))
            body.pop("latency_ms", None)
            return body
        if event == "error":
            err = json.loads(data.removeprefix("data: "))
            raise MethodologyError(ERROR_STATUS.get(err["code"], 503), err["message"])
    raise MethodologyError(500, "Ichki xatolik yuz berdi.")


def parse_object(text: str) -> dict[str, Any]:
    """The first-to-last brace JSON object of the reply (```json fences allowed). Raises PlanError."""
    cleaned = re.sub(r"```(?:json)?", "", text or "")
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        raise PlanError("JSON obyekt topilmadi.")
    try:
        data = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as e:
        raise PlanError(f"JSON o‘qilmadi ({e.msg}).") from e
    if not isinstance(data, dict):
        raise PlanError("JSON obyekt topilmadi.")
    return data


# --- deterministic hypothesis test ---------------------------------------------------------------------


def _fmt(v: float) -> str:
    return f"{v:.3e}" if v != 0 and abs(v) < 1e-3 else f"{v:.4g}"


def verdict(result: dict[str, Any], tool: str, term: str, sign: str, alpha: float) -> dict[str, Any]:
    r = AnalysisResult.model_validate(result)
    tables = {t.name: t for t in r.tables}
    model, model_reason = None, None
    if tool == "ols":
        table = tables.get("coefficients")
    else:
        hp = r.summary.get("hausman_p")
        if isinstance(hp, int | float) and "coefficients_fe" in tables and "coefficients_re" in tables:
            model = "fe" if hp < HAUSMAN_ALPHA else "re"
            model_reason = f"Hausman testi p = {_fmt(hp)} " + (
                "< 0.05 — fixed effects tanlandi." if model == "fe" else "≥ 0.05 — random effects tanlandi."
            )
        elif "coefficients_fe" in tables:
            model, model_reason = "fe", "Hausman testi hisoblanmadi — fixed effects natijasi olindi."
        else:
            model = next(
                (n.removeprefix("coefficients_") for n in tables if n.startswith("coefficients_")), None
            )
        table = tables.get(f"coefficients_{model}") if model else None
    row = None
    if table is not None:
        cols = table.columns
        row = next((dict(zip(cols, x, strict=True)) for x in table.rows if x and x[0] == term), None)
    base = {"term": term, "expected_sign": sign, "alpha": alpha, "model": model, "model_reason": model_reason}
    if row is None or row.get("coef") is None or row.get("p_value") is None:
        return {
            **base,
            "status": "not_estimated",
            "label": "Baholanmadi",
            "coef": None,
            "p_value": None,
            "explanation": f"«{term}» koeffitsiyenti natijada topilmadi.",
        }
    coef, p = float(row["coef"]), float(row["p_value"])
    matches = (coef > 0) if sign == "+" else (coef < 0)
    if p < alpha and matches:
        status, label = "supported", "Gipoteza qo‘llab-quvvatlandi"
    elif p < alpha:
        status, label = "opposite", "Rad etildi: ta’sir teskari ishorali va ahamiyatli"
    else:
        status, label = "not_significant", "Tasdiqlanmadi: ta’sir statistik ahamiyatsiz"
    explanation = (
        f"«{term}» koeffitsiyenti {_fmt(coef)}, p = {_fmt(p)} (ikki tomonlama), "
        f"ahamiyatlilik darajasi {alpha}. "
        f"Kutilgan ishora: {sign}. {label}."
    )
    if model_reason:
        explanation = f"{model_reason} {explanation}"
    return {**base, "status": status, "label": label, "coef": coef, "p_value": p, "explanation": explanation}


def run_hypothesis_test(db: Session, user_id: int, body: HypothesisTestIn) -> dict[str, Any]:
    ds = get_owned(db, user_id, body.dataset_id)
    try:
        params, x_main, corrections = resolve_hypothesis(body, ds)
    except PlanError as e:
        raise MethodologyError(422, str(e)) from e
    try:
        run = runs.execute(db, user_id, ds, body.tool, params, origin="hypothesis", question=body.statement)
    except runs.RunError as e:
        raise MethodologyError(e.status, e.detail) from e
    h0, h1 = h0_h1(params["y"], x_main, body.expected_sign)
    return {
        "run": runs.run_out(run),
        "h0": h0,
        "h1": h1,
        "corrections": corrections,
        "verdict": verdict(run.result, body.tool, x_main, body.expected_sign, body.alpha),
    }
