"""AI analysis assistant: question → validated tool plan → real computation → interpretation → number check.

The LLM never produces a number of its own (rule 10):
1. It only *chooses* a tool and parameters (JSON). The plan is validated against the tool registry and the
   dataset's columns; one repair round is allowed.
2. The numbers come from `runs.execute` (statsmodels/linearmodels), stored as an AnalysisRun.
3. The LLM explains the stored result. Every number in its text is checked against the result
   (`numbers.check_numbers`), and its sentences about test verdicts and coefficient significance are compared
   with the result (`claims.check_claims`; also: two verdicts for one H0, a period unit other than the data's
   time unit from `periods.detect_period`, a Johansen conclusion stated without the warning that undermines
   it, the Engle–Granger/DiD/FEVD/VAR claims and negative p-values of `claims.py` — the time unit and the
   warnings are also given to the model next to the result). If the check finds a problem, the concrete list
   (with a correction for each finding) is sent back to the model once (N-3, `app.research.rewrite`:
   `rewrite` event, then the new text); the rewrite is kept only when it has no more problems than the draft.
   The final text and its check are what the user sees and what is stored; problems that remain are reported,
   never hidden.
In a conversation (ADR-030) the planner also gets the previous turns (`Prepared.context`: question, tool,
parameters — never a computed number; the interpretation step does not see them) and may, when
`Prepared.allow_clarify` is set, ask back once instead of guessing (`clarify` event; no run is stored).
Privacy (ADR-009): a confidential dataset or sensitive data in the question makes every call local-only.
Tools stay usable without any LLM (manual /api/analysis/runs).
"""

import asyncio
import difflib
import json
import logging
import math
import re
import textwrap
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from typing import Any

import pandas as pd

from app.analysis import dynamics, runs
from app.analysis.claims import check_claims, undermining_notes, warning_notes
from app.analysis.did import DidParams, param_problem
from app.analysis.followup import (
    CLARIFY_RULE,
    ClarifyError,
    PriorTurn,
    answered_question,
    clean_clarify,
    context_block,
    data_allows_uz,
    forecast_choice,
    last_was_clarification,
    prior_turns,
)
from app.analysis.numbers import check_numbers, nearest, readable, scale_words, tidy_scales
from app.analysis.periods import Period, analysed_columns, detect_period
from app.analysis.profitability import ProfitabilityParams
from app.analysis.profitability import param_problem as profitability_problem
from app.analysis.structure import Structure, describe_uz, detect_structure, is_log_column
from app.analysis.timeseries import granger_level_unit_roots
from app.analysis.tools import TOOLS
from app.analysis.types import AnalysisResult, result_numbers
from app.analysis.vector_ar import level_unit_roots
from app.chat import prompts as chat_prompts
from app.chat.sse import sse_event
from app.datasets.column_labels import (
    chosen_labels,
    column_labels,
    columns_for_prompt,
    labels_for_prompt,
    regression_roles,
    used_columns,
)
from app.datasets.service import get_owned, load_frame
from app.db.models import AnalysisRun, Dataset
from app.db.session import get_sessionmaker
from app.llm.complete import complete
from app.llm.privacy import detect_sensitive
from app.llm.relay import relay
from app.llm.router import NoProviderAvailable, RoutePlan, Started, plan_route
from app.llm.runtime import LLMRuntime
from app.llm.types import ChatChunk, LLMError, Message
from app.research.rewrite import problem_count, problems, rewrite_messages, strip_preamble

__all__ = [
    "Prepared",
    "PriorTurn",
    "prepare",
    "prior_turns",
    "stream_ask",
]  # conversation interface (ADR-030)

log = logging.getLogger(__name__)
KEEPALIVE_SECONDS = 15.0
MULTI_SERIES = ("var", "irf", "fevd", "cointegration")
VAR_FAMILY = ("var", "irf", "fevd")  # fitted VAR: non-stationary levels are differenced (D4)
PERIOD_TOOLS = ("forecast", "unit_root", "granger", *MULTI_SERIES)
PLAN_MAX_TOKENS = 400
MAX_TABLE_ROWS = 40
HISTORY_TAIL = 15
COLUMN_FIELDS = (
    "y",
    "x",
    "columns",
    "entity",
    "time",
    "value",
    "impulse",
    "response",
    "treated",
    "post",
    "controls",
    "revenue",
    "costs",
    "group",
    "area",
    "output",
    "fixed_costs",
)

PLAN_PROMPT = """Siz EconoAI tahlil rejalashtiruvchisisiz. Foydalanuvchi savoli uchun quyidagi vositalardan
BITTASINI tanlab, parametrlarini belgilaysiz. Hisob-kitobni o‘zingiz qilmaysiz.

Vositalar:
{tools}

Ma’lumotlar to‘plami: «{title}», {rows} qator. Ustunlar (nom: tur, bo‘sh qiymatlar soni — ma’nosi, agar
manbada berilgan bo‘lsa):
{columns}
{structure}
Nomi ln_ yoki log_ bilan boshlanadigan ustun allaqachon logarifmlangan: unga log_y=true qo‘ymang.
Regressiyada y — ta’siri o‘rganilayotgan natija, x — ta’sir qiluvchi omil. «A B ga qanday ta’sir
qiladi?» savolida y = B, x = [A]; ustunni savoldagi ko‘rsatkich nomi bo‘yicha tanlang.

Javobni FAQAT bitta JSON obyekt sifatida yozing, boshqa matnsiz:
{{"tool": "<vosita nomi>", "params": {{...}}}}
Ustun nomlarini aynan yuqoridagidek yozing. Savolga hech bir vosita mos kelmasa:
{{"tool": null, "reason": "<qisqa sabab>"}}"""

REPAIR_PROMPT = "Reja noto‘g‘ri: {error} Tuzatilgan JSON obyektni qaytaring (faqat JSON)."

INTERPRET_HEAD = """Siz EconoAI ekonometrik natija sharhlovchisisiz. Sizga dastur HISOBLAGAN natija
JSON ko‘rinishida beriladi. Uni iqtisodchi uchun tushuntirasiz.

Qoidalar:
"""
# Rules that apply to every result. Each rule is one paragraph per line («\n» starts an example line); the
# prompt wraps them (`interpret_system`).
_BASE_RULES = [
    "Faqat natijadagi raqamlarni keltiring. Yangi raqam hisoblamang va o‘ylab topmang: farq, nisbat, "
    "o‘rtacha yoki foiz o‘zgarishini ham o‘zingiz hisoblamang.",
    "Raqamni natijadagidek yoki yaxlitlab (2–4 xona) keltiring. «192.97 milliard» kabi yozilgan qiymatni "
    "aynan shunday ko‘chiring; so‘zsiz raqamga «ming», «million», «milliard» qo‘shmang.",
    "Statistik ahamiyatni p-qiymat bo‘yicha (0.05 darajasida) tushuntiring.",
    "Korrelyatsiya yoki regressiya sababiyatni isbotlamaydi — buni hisobga oling.",
    "Natijadagi ogohlantirishlar (notes) bo‘lsa, ularni eslating.",
    "Foydalanuvchi boshqa tilni so‘ramasa, o‘zbek tilida (lotin), 4–8 jumlada yozing.",
    "Oddiy matn yozing: LaTeX ($...$, \\ln, \\text, \\mathrm, \\times) va formulalar ishlatmang. Juda "
    "kichik p-qiymatni natijadagidek (masalan 3.50e-24) yoki «p < 0.001» deb yozing.\n"
    "Noto‘g‘ri: $p = 1.18\\text{e-}16$, $t-1$. To‘g‘ri: p = 1.18e-16, x(t-1).",
    "Statistik test xulosasini H0 orqali yozing: H0 matnini natijadagi «H0: …» izohidan aynan oling, so‘ng "
    "p < 0.05 bo‘lsa «H0 rad etildi», aks holda «H0 rad etilmadi» deb yozing. «Isbotlaydi» so‘zini "
    "ishlatmang: test H0 ni faqat rad etadi yoki rad eta olmaydi. Granger sababiyat — bashorat ma’nosidagi "
    "bog‘liqlik. Bitta H0 uchun bitta xulosa yozing («rad etildi» yoki «rad etilmadi», ikkalasini emas); "
    "«H0: …» dan keyin gipotezaning o‘zini yozing, xulosani emas.",
    "Natijada jadvali yoki izohi bo‘lmagan testni eslatmang: faqat natijadagi testlar haqida yozing.",
]
# Rules that apply only when the result has the part they speak about. The small local model copied example
# sentences of rules that did not apply (Breusch–Pagan and Jarque–Bera «results» in IRF and VAR texts,
# 2026-12-25), so a rule and its example are sent only with a result they fit.
RULE_PREFERRED = (
    "Natijada `preferred_model` bor (panel: Hausman testi bo‘yicha tanlangan model): asosiy xulosani shu "
    "modelning koeffitsiyentlariga tayaning; pooled va boshqa modellarni faqat solishtirish uchun eslating."
)
RULE_DIAGNOSTICS = (
    "Diagnostika testining (Breusch–Pagan, Jarque–Bera, Ljung–Box) xulosasini `diagnostics` jadvalining "
    "`conclusion` ustunidan aynan ko‘chiring va «ya’ni …» deb o‘z so‘zingiz bilan qayta ifodalamang.\n"
    "Noto‘g‘ri: «H0 rad etilmadi, ya’ni gomoskedastiklik va normallik aniqlanmadi.»\n"
    "To‘g‘ri: «Breusch–Pagan: H0 rad etilmadi: geteroskedastiklik aniqlanmadi. Jarque–Bera: H0 rad "
    "etilmadi: normallikdan chetlanish aniqlanmadi.»"
)
RULE_COEFFICIENTS = (
    "p ≥ 0.05 bo‘lgan koeffitsiyentni «ta’sir qiladi», «oshiradi» yoki «ahamiyatli» demang: «5% darajada "
    "ahamiyatsiz» deb yozing. Bu yakuniy xulosa gapiga ham tegishli («ijobiy bog‘liqlikni ko‘rsatadi» ham "
    "demang)."
)
# Real model, 2026-12-27, an OLS coefficient: «investitsiya oshishi YaIM ning oshishiga olib keladi».
RULE_NOT_CAUSAL = (
    "Koeffitsiyent yoki korrelyatsiya — bog‘liqlik, sabab emas: «olib keladi», «sabab bo‘ladi», «natijasida "
    "oshadi» demang.\nNoto‘g‘ri: «A ning oshishi B ning oshishiga olib keladi.»\n"
    "To‘g‘ri: «A yuqori bo‘lgan yillarda B ham yuqori; bu bog‘liqlik, sabab-oqibat isboti emas.»"
)
RULE_ADF = (
    "ADF testida H0: qatorda birlik ildiz bor (statsionar emas); p < 0.05 bo‘lsa H0 rad etiladi: qator "
    "statsionar.\nNoto‘g‘ri: «H0: birlik ildiz rad etilmadi, bu natija H0 rad etildi degan xulosani beradi.»"
)
RULE_PERIOD = (
    "Davrlarni xabardagi «Vaqt birligi» bo‘yicha ataing (yillik ma’lumotda lag, IRF qadami va prognoz davri "
    "— «yil»; «oy», «chorak» demang)."
)
RULE_IRF = (
    "IRF qadamini ahamiyatli deb faqat `irf_summary` jadvalining `significant_steps` ustunida bo‘lsa yozing."
)
# 2026-12-25/26 real-model texts on the PR #76 tools (docs/audit/2026-12-26-claims-new-tools.md): FEVD shares
# quoted for the wrong shock/series pair or period, significance of Engle–Granger regression coefficients that
# have no standard errors, a DiD pre-trend verdict opposite to the table.
RULE_FEVD = (
    "FEVD jadvalida `response` — prognoz xatosi tushuntiriladigan qator, `impulse` — zarba, `horizon` — "
    "davr. «X zarbasi Y ning … ulushini tushuntiradi» deb yozsangiz, ulushni response = Y, impulse = X va "
    "o‘sha davr qatoridan oling; 1-davr — zarba davri. `share` — 0 dan 1 gacha kasr: foiz deb yozsangiz, "
    "100 ga ko‘paytiring.\nNoto‘g‘ri: «0.006917% ulushi». To‘g‘ri: «0.69%» yoki «0.006917 ulush»."
)
RULE_ENGLE_GRANGER = (
    "Kointegratsiya regressiyasi (`cointegrating_regression`) koeffitsiyentlarining standart xatosi va "
    "p-qiymati yo‘q: ularni «ahamiyatli» yoki «ahamiyatsiz» demang. Kointegratsiya xulosasini "
    "`engle_granger` jadvalining `conclusion` ustunidan oling (birinchi qator — asosiy yo‘nalish)."
)
RULE_DID = (
    "Parallel trendlar testi (`pre_trend`) xulosasini uning `conclusion` ustunidan aynan ko‘chiring; test "
    "H0 ni rad etgan bo‘lsa, «parallel trendlar bajarilgan» demang. δ ning ishorasi va p-qiymatini "
    "`did_coef` va `did_p_value` dan oling."
)
RULE_PROFITABILITY = (
    "Foyda, rentabellik, 1 gektar va 1 birlik hisobiga ko‘rsatkichlarni jadvaldan aynan oling: ularni "
    "o‘zingiz qayta hisoblamang va qo‘shmang. `*_pct` ustunlari allaqachon foizda: «%» qo‘shib "
    "yozing, 100 ga ko‘paytirmang. Foyda "
    "manfiy bo‘lsa — bu zarar: «zarar» deb yozing, «foyda keltirdi» demang. Tavsiyani faqat natijadagi "
    "raqamlarga bog‘lang (qaysi mahsulot yoki davr zarar ko‘rgan, qaysi xarajat moddasi ulushi katta); "
    "natijada yo‘q narx, hosildorlik yoki me’yorni o‘ylab topmang."
)
# Profitability is arithmetic, not a test: the statistical rules are left out (real model, 2026-12-26 probe b:
# three of four texts invented «H0 … rad etildi», one copied the LaTeX rule's example «p = 1.18e-16»).
_PROFIT_BASE_RULES = [_BASE_RULES[0], _BASE_RULES[1], _BASE_RULES[4], _BASE_RULES[5]]
RULE_PROFIT_PLAIN = (
    "Oddiy matn yozing: LaTeX, formulalar va $ belgisi ishlatmang. Bu natijada statistik test yo‘q: H0, "
    "p-qiymat, «ahamiyatli» yoki «rad etildi» deb yozmang."
)
RULE_PROFIT_MEASURES = (
    "Har bir raqamni o‘z ko‘rsatkichi bilan yozing: `costs` — xarajat, `revenue` — daromad, `price` — narx, "
    "`profit` — foyda; `*_per_ha` — 1 gektar hisobiga, `unit_cost`, `price`, `profit_per_unit` — 1 birlik "
    "(tonna, dona) hisobiga. Narxni xarajat, 1 birlik qiymatini 1 gektar qiymati deb yozmang."
)
RULE_WARNINGS = (
    "Xabardagi «OGOHLANTIRISHLAR» ni albatta eslating. Ogohlantirish xulosani cheklasa, xulosani qat’iy "
    "yozmang: cheklovni o‘sha gapda ayting."
)
RULE_WIDTH = 108
ADF_TABLES = {"adf", "stationarity"}


def interpret_rules(r: AnalysisResult | None = None, period: Period | None = None) -> list[str]:
    """The interpretation rules for this result (all of them when `r` is None)."""
    names = {t.name for t in r.tables} if r is not None else None
    if r is not None and r.tool == "profitability":
        rules = [*_PROFIT_BASE_RULES, RULE_PROFIT_PLAIN, RULE_PROFITABILITY, RULE_PROFIT_MEASURES]
        if warning_notes(r):
            rules.append(RULE_WARNINGS)
        return rules
    rules = list(_BASE_RULES)
    if r is None or r.summary.get("preferred_model"):
        rules.append(RULE_PREFERRED)
    if names is None or "diagnostics" in names:
        rules.append(RULE_DIAGNOSTICS)
    if names is None or any("coefficients" in n for n in names):
        rules.append(RULE_COEFFICIENTS)
    if r is None or r.tool in {"ols", "panel", "correlation"}:
        rules.append(RULE_NOT_CAUSAL)
    if names is None or names & ADF_TABLES:
        rules.append(RULE_ADF)
    if r is None or period is not None:
        rules.append(RULE_PERIOD)
    if r is None or r.tool == "irf":
        rules.append(RULE_IRF)
    for tool, rule in (
        ("fevd", RULE_FEVD),
        ("engle_granger", RULE_ENGLE_GRANGER),
        ("did", RULE_DID),
        ("profitability", RULE_PROFITABILITY),
    ):
        if r is None or r.tool == tool:
            rules.append(rule)
    if r is None or warning_notes(r):
        rules.append(RULE_WARNINGS)
    return rules


def interpret_system(r: AnalysisResult | None = None, period: Period | None = None) -> str:
    lines: list[str] = []
    for i, rule in enumerate(interpret_rules(r, period), 1):
        for k, part in enumerate(rule.split("\n")):
            first = f"{i}. " if k == 0 else "   "
            lines += textwrap.wrap(part, RULE_WIDTH, initial_indent=first, subsequent_indent="   ")
    return INTERPRET_HEAD + "\n".join(lines)


INTERPRET_PROMPT = interpret_system()  # every rule (reference; a result gets only the rules that fit it)

TOOL_LABELS_UZ = {
    "describe": "tavsifiy statistika",
    "dynamics": "ko‘rsatkich dinamikasi",
    "correlation": "korrelyatsiya",
    "ols": "OLS regressiya",
    "panel": "panel regressiya (FE/RE)",
    "forecast": "prognoz (ARIMA/ETS)",
    "unit_root": "birlik ildiz testi (ADF)",
    "granger": "Granger sababiyat testi",
    "var": "VAR modeli",
    "irf": "impuls javob funksiyalari (IRF)",
    "cointegration": "Johansen kointegratsiya testi",
    "fevd": "prognoz xatosi dispersiyasi dekompozitsiyasi (FEVD)",
    "engle_granger": "Engle–Granger kointegratsiya testi",
    "did": "farqlar farqi (difference-in-differences)",
    "profitability": "foyda va rentabellik tahlili",
}


class PlanError(Exception):
    pass


def _type_of(prop: dict[str, Any]) -> str:
    if "enum" in prop:
        return "|".join(json.dumps(v) for v in prop["enum"])
    if prop.get("type") == "array":
        return f"list[{_type_of(prop.get('items', {}))}]"
    if "anyOf" in prop:
        return "|".join(_type_of(p) for p in prop["anyOf"])
    return str(prop.get("type", "any"))


def tool_signatures() -> str:
    lines = []
    for t in (t for t in TOOLS.values() if t.planned):
        schema = t.params.model_json_schema()
        required = set(schema.get("required", []))
        args = []
        for name, prop in schema.get("properties", {}).items():
            a = f"{name}: {_type_of(prop)}"
            if name not in required:
                a += f" = {json.dumps(prop.get('default'))}"
            args.append(a)
        lines.append(f"- {t.name}({', '.join(args)}) — {t.description}")
    return "\n".join(lines)


def plan_messages(
    ds: Dataset,
    question: str,
    structure: Structure | None = None,
    context: list[PriorTurn] | None = None,
    allow_clarify: bool = False,
) -> list[Message]:
    cols = columns_for_prompt(ds, missing=True)
    hint = describe_uz(structure) if structure else ""
    system = PLAN_PROMPT.format(
        tools=tool_signatures(), title=ds.title, rows=ds.rows, columns=cols, structure=hint
    )
    if allow_clarify:
        system += CLARIFY_RULE
    user = f"Savol: {question}"
    if context:
        block = context_block(context, {c["name"] for c in ds.columns}, COLUMN_FIELDS)
        if block:
            user = f"{block}\n\n{user}"
    return [Message("system", system), Message("user", user)]


def parse_plan(text: str, allow_clarify: bool = False) -> dict[str, Any]:
    cleaned = re.sub(r"```(?:json)?", "", text or "")
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        raise PlanError("JSON obyekt topilmadi.")
    try:
        data = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as e:
        raise PlanError(f"JSON o‘qilmadi ({e.msg}).") from e
    if allow_clarify and isinstance(data, dict) and data.get("clarify") and data.get("tool") is None:
        return {"tool": None, "clarify": data["clarify"]}
    if not isinstance(data, dict) or "tool" not in data:
        raise PlanError("«tool» maydoni yo‘q.")
    return data


def _resolve_column(name: str, names: set[str]) -> str | None:
    """Exact name, else a unique case-insensitive or close spelling match (e.g. inflatsiya → inflyatsiya)."""
    if name in names:
        return name
    lower = [n for n in names if n.lower() == name.lower()]
    if len(lower) == 1:
        return lower[0]
    close = difflib.get_close_matches(name, sorted(names), n=2, cutoff=0.8)
    if len(close) == 2 and _ratio(name, close[0]) == _ratio(name, close[1]):
        return None  # ambiguous: let the LLM (or the user) choose
    return close[0] if close else None


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def validate_plan(plan: dict[str, Any], ds: Dataset) -> tuple[str, dict[str, Any], list[str]]:
    """Returns (tool, params with defaults, column corrections). Raises PlanError the LLM can act on."""
    tool = plan.get("tool")
    params = plan.get("params") or {}
    if not isinstance(params, dict):
        raise PlanError("«params» obyekt bo‘lishi kerak.")
    names = {c["name"] for c in ds.columns}
    corrections: list[str] = []
    missing: list[str] = []

    def fix(v: Any) -> Any:
        if not isinstance(v, str):
            return v
        resolved = _resolve_column(v, names)
        if resolved is None:
            missing.append(v)
            return v
        if resolved != v:
            corrections.append(f"{v} → {resolved}")
        return resolved

    params = dict(params)
    if tool == "profitability":
        _coerce_column_lists(params)
    for f in COLUMN_FIELDS:
        if isinstance(params.get(f), list):
            params[f] = [fix(v) for v in params[f]]
        elif f in params:
            params[f] = fix(params[f])
    if tool == "profitability":
        corrections += _fixed_costs_into_costs(params)
    try:
        clean = runs.validate_params(str(tool), params)
    except runs.RunError as e:
        raise PlanError(e.detail) from e
    if missing:
        raise PlanError(
            f"Bunday ustun yo‘q: {', '.join(missing)}. Mavjud ustunlar: {', '.join(sorted(names))}."
        )
    problem = tool_rule_problem(str(tool), clean)
    if problem:
        raise PlanError(problem)
    return str(tool), clean, corrections


def _coerce_column_lists(params: dict[str, Any]) -> None:
    """Real model, 2026-12-26 profitability probe (p2): «fixed_costs» sent as one name or null, not a list."""
    for f in ("costs", "fixed_costs"):
        v = params.get(f)
        if v is None and f == "fixed_costs":
            params[f] = []
        elif isinstance(v, str):
            params[f] = [v] if v else []


def _fixed_costs_into_costs(params: dict[str, Any]) -> list[str]:
    """A fixed cost is a cost (probe p3: «ijara» in fixed_costs, missing from costs): add it, and say so."""
    costs = params.get("costs")
    fixed = params.get("fixed_costs")
    if not isinstance(costs, list) or not isinstance(fixed, list):
        return []
    extra = [c for c in fixed if isinstance(c, str) and c not in costs and c != params.get("revenue")]
    params["costs"] = [*costs, *extra]
    return [f"doimiy xarajat «{c}» xarajatlar ro‘yxatiga qo‘shildi" for c in extra]


def tool_rule_problem(tool: str, params: dict[str, Any]) -> str | None:
    """Rules between parameters that the schema cannot express, as a message the LLM can act on."""
    if tool in ("granger", "engle_granger") and params.get("y") == params.get("x"):
        return "x va y turli ustunlar bo‘lishi kerak."
    if tool == "irf":
        cols = params.get("columns") or []
        for f in ("impulse", "response"):
            if params.get(f) and params[f] not in cols:
                return f"«{f}» = «{params[f]}» tanlangan qatorlar (columns) orasida bo‘lishi kerak."
    if tool == "did":
        return param_problem(DidParams.model_validate(params))
    if tool == "profitability":
        return profitability_problem(ProfitabilityParams.model_validate(params))
    return None


def adjust_plan(
    tool: str,
    params: dict[str, Any],
    structure: Structure | None,
    frame: pd.DataFrame | None = None,
    question: str = "",
) -> tuple[str, dict[str, Any], list[str]]:
    """Deterministic fixes of a validated LLM plan, each reported to the user (P0-2 findings D1–D3).

    D1: no log_y on a column that is already a logarithm (ln_/log_) — that would be log(log(y)).
    D2: a forecast, unit root, Granger, VAR, IRF, FEVD, Johansen or Engle–Granger test without a time column
        gets the dataset's unique time column (else rows are taken in file order); the time column is not used
        as a series.
    D3: OLS on panel data becomes the panel tool (model «compare» still reports pooled OLS next to FE/RE).
    D4: a Granger test on levels of a series that ADF finds non-stationary is run on first differences
        (needs the data `frame`; skipped when differences would be too short for the chosen lags). The same
        rule applies to VAR, IRF and FEVD (any non-stationary series → the whole system in first differences).
        The Johansen and Engle–Granger tests are never differenced: they are tests for levels.
    D5: difference-in-differences on panel data without an entity or time column gets the dataset's entity
        (standard errors clustered by it) and time column (period means, parallel trends check).
    D6: profitability with a volume column (harvest, tonnes, pieces) as revenue gets the dataset's one
        money-income column (tushum, daromad, sotuv) as revenue; the volume becomes the output column.
    D7: profitability with only some of the cost columns gets the other ones too, unless the question names
        a cost: a profit without all costs is too high.
    """
    params = dict(params)
    notes: list[str] = []
    s = structure or Structure()
    if tool == "ols" and params.get("log_y") and is_log_column(str(params.get("y", ""))):
        params["log_y"] = False
        notes.append(f"«{params['y']}» allaqachon logarifm — log(y) qo‘llanmadi")
    if (
        tool in ("unit_root", *MULTI_SERIES)
        and s.series
        and s.time in params.get("columns", [])
        and len(params["columns"]) > (2 if tool in MULTI_SERIES else 1)
    ):
        params["columns"] = [c for c in params["columns"] if c != s.time]
        notes.append(f"vaqt ustuni «{s.time}» test qilinadigan qatorlardan olib tashlandi")
    series_cols = [params.get("value"), params.get("y"), params.get("x"), *params.get("columns", [])]
    if (
        tool in ("forecast", "unit_root", "granger", "engle_granger", *MULTI_SERIES)
        and not params.get("time")
        and s.series
        and s.time not in series_cols
    ):
        params["time"] = s.time
        notes.append(f"vaqt ustuni «{s.time}» qo‘yildi")
    if (
        tool == "ols"
        and s.panel
        and not params.get("log_y")
        and s.entity not in [params.get("y"), *params.get("x", [])]
        and s.time not in [params.get("y"), *params.get("x", [])]
    ):
        tool = "panel"
        panel = {"y": params["y"], "x": params["x"], "entity": s.entity, "time": s.time, "model": "compare"}
        params = runs.validate_params("panel", panel)
        notes.append(
            f"panel ma’lumot (obyekt «{s.entity}», vaqt «{s.time}»): OLS o‘rniga panel regressiya "
            "(pooled OLS, FE va RE taqqoslanadi)"
        )
    if tool == "did" and s.panel:
        used = [params.get("y"), params.get("treated"), params.get("post"), *params.get("controls", [])]
        for f, col, what in (("entity", s.entity, "obyekt"), ("time", s.time, "vaqt")):
            if not params.get(f) and col and col not in used and col not in params.values():
                params[f] = col
                notes.append(f"{what} ustuni «{col}» qo‘yildi (farqlar farqi, panel ma’lumot)")
    if tool == "profitability" and frame is not None:
        notes += _revenue_not_output(params, frame)
        notes += _missing_costs(params, frame, question)
    if tool == "granger" and not params.get("differences") and frame is not None:
        roots = granger_level_unit_roots(
            frame, params["y"], params["x"], params.get("time"), params["max_lag"]
        )
        if roots:
            params["differences"] = True
            listed = ", ".join(f"«{c}» ADF p = {pv:.3f}" for c, pv in roots.items())
            notes.append(
                f"darajada nostatsionar qator ({listed}): Granger testi birinchi farqlar bilan hisoblandi"
            )
    if tool in VAR_FAMILY and not params.get("differences") and frame is not None:
        roots = level_unit_roots(frame, params["columns"], params.get("time"), params.get("lags"))
        if roots:
            params["differences"] = True
            listed = ", ".join(f"«{c}» ADF p = {pv:.3f}" for c, pv in roots.items())
            notes.append(
                f"darajada nostatsionar qator ({listed}): VAR birinchi farqlar bilan hisoblandi "
                "(uzoq muddatli bog‘liqlik uchun — kointegratsiya testi)"
            )
    return tool, params, notes


_REVENUE_NAME = re.compile(r"tushum|daromad|sotuv|sotish|revenue|sales|income|выручк|доход", re.IGNORECASE)
_VOLUME_NAME = re.compile(
    r"hosil|hajm|tonna|(?:^|_)(?:t|kg|ts|dona)$|miqdor|soni|output|yield|volume|quantity|урожай|объем|объём",
    re.IGNORECASE,
)


def _revenue_not_output(params: dict[str, Any], frame: pd.DataFrame) -> list[str]:
    """D6. Real model, 2026-12-26 profitability probe (p1, p4): «hosil_t» (harvest, tonnes) was planned as
    revenue next to the «tushum» column, so «profit» would have been tonnes minus so‘m."""
    revenue = str(params.get("revenue") or "")
    if not _VOLUME_NAME.search(revenue) or _REVENUE_NAME.search(revenue):
        return []
    taken = {revenue, *params.get("costs", []), params.get("group"), params.get("time"), params.get("area")}
    money = [
        str(c)
        for c in frame.columns
        if _REVENUE_NAME.search(str(c)) and str(c) not in taken and pd.api.types.is_numeric_dtype(frame[c])
    ]
    if len(money) != 1:
        return []
    params["revenue"] = money[0]
    note = f"«{revenue}» hajm ustuniga o‘xshaydi, daromad emas: daromad — «{money[0]}»"
    if not params.get("output"):
        params["output"] = revenue
        note += f", «{revenue}» — ishlab chiqarish hajmi"
    return [note]


_COST_NAME = re.compile(
    r"xarajat|harajat|tannarx|ish_?haqi|oylik|maosh|ijara|yoqilg|yonilg|urug|o[‘’'`]?g[‘’'`]?it|kimyo|dori|material|"
    r"xom_?ashyo|amortizats|elektr|energiya|transport|ta[‘’'`]?mir|soliq|kredit|foiz_?to|"
    r"cost|expens|wage|salar|rent$|fuel|seed|fertili|затрат|расход|зарплат|аренд",
    re.IGNORECASE,
)


def _missing_costs(params: dict[str, Any], frame: pd.DataFrame, question: str) -> list[str]:
    """D7. Real model, 2026-12-27 («Qaysi ekin zarar ko‘rgan?»): two of the five cost columns were planned,
    so the profit was too high and the loss-making crop looked profitable."""
    if _COST_NAME.search(question):
        return []
    costs = list(params.get("costs", []))
    taken = {*costs, *(params.get(k) for k in ("revenue", "group", "time", "area", "output"))}
    missing = [
        str(c)
        for c in frame.columns
        if str(c) not in taken
        and _COST_NAME.search(str(c))
        and not re.search(r"jami|umumiy|total|итого|всего", str(c), re.IGNORECASE)
        and pd.api.types.is_numeric_dtype(frame[c])
    ]
    # a total («jami_xarajat») already holds its parts
    if not missing or any(
        re.search(r"jami|umumiy|total|tannarx|итого|всего", c, re.IGNORECASE) for c in costs
    ):
        return []
    params["costs"] = [*costs, *missing]
    return [f"qolgan xarajat ustunlari ham qo‘shildi: {', '.join(f'«{c}»' for c in missing)}"]


def _frame_structure(ds: Dataset) -> tuple[Structure, pd.DataFrame | None]:
    try:
        frame = load_frame(ds)
        return detect_structure(frame, ds.columns), frame
    except Exception:  # a hint only: planning works without it
        log.warning("dataset structure detection failed", exc_info=True)
        return Structure(), None


def _round(v: Any) -> Any:
    """Numbers for the prompt: 6 significant digits, never a precision the result does not have.

    `float(f"{179144.25:.6g}")` is 179144.0: the model copied «179144.0» and the number check rightly
    flagged it (0.25 off at one decimal). A value that rounds to a whole number is therefore sent as an int,
    and from 1e5 up every integer digit is kept (6 significant digits would turn 1234567.8 into 1234570).
    """
    if isinstance(v, float) and math.isfinite(v):
        if abs(v) >= 1e5:
            return int(round(v))
        r = float(f"{v:.6g}")
        return int(r) if r.is_integer() and r != v else r
    if isinstance(v, list):
        return [_round(x) for x in v]
    return v


def result_for_prompt(
    tool: str, params: dict[str, Any], r: AnalysisResult, labels: dict[str, str] | None = None
) -> str:
    """The result as JSON. Values from a billion up are written out («192.97 milliard»): the local model
    made «1929.70 milliard» and «192968702558 milliard» of 192968702558 (real run, 2026-12-27).
    Data that is already in thousands, millions or billions keeps its digits: «1.85 milliard mlrd so‘m» helps
    nobody."""
    in_units = scale_words((labels or {}).get(c) or c for c in used_columns(params))

    def shown(v: Any) -> Any:
        if isinstance(v, list):
            return [shown(x) for x in v]
        if isinstance(v, int | float) and not isinstance(v, bool) and not in_units and (text := readable(v)):
            return text
        return _round(v)

    payload: dict[str, Any] = {
        "tool": tool,
        "params": params,
        "n_obs": r.n_obs,
        "dropped_rows": r.dropped_rows,
        "summary": {k: shown(v) for k, v in r.summary.items()},
        "tables": [
            {
                "name": t.name,
                "columns": t.columns,
                "rows": [shown(row) for row in t.rows[:MAX_TABLE_ROWS]],
                **({"truncated_rows": len(t.rows) - MAX_TABLE_ROWS} if len(t.rows) > MAX_TABLE_ROWS else {}),
            }
            for t in r.tables
        ],
        "notes": r.notes,
    }
    hist = next((s for s in r.series if s.name == "history"), None)
    if hist is not None:
        payload["history_tail"] = [
            [x, shown(y)] for x, y in list(zip(hist.x, hist.y, strict=True))[-HISTORY_TAIL:]
        ]
    return json.dumps(payload, ensure_ascii=False)


def guidance_for_prompt(r: AnalysisResult, period: Period | None = None) -> str:
    """Time unit and warnings, stated apart from the result JSON so that the model does not miss them
    (2026-12-24 probe: annual IRF steps called «oy»/«chorak»; Johansen equilibrium stated despite the
    stationarity warning)."""
    parts: list[str] = []
    if period is not None:
        others = ", ".join(f"«{u}»" for u in ("oy", "chorak", "hafta") if u != period.unit)
        parts.append(
            f"Vaqt birligi: {period.describe()}. Lag, IRF qadamlari va prognoz davrlarini "
            f"«{period.unit}» deb ataing (masalan «1-{period.unit}da», «2 {period.unit}dan keyin»); "
            f"{others} demang."
            + (
                f" IRF da 0-qadam — zarba sodir bo‘lgan {period.unit}, 1-qadam — 1 {period.unit}dan keyin."
                if r.tool == "irf"
                else ""
            )
        )
    warnings = warning_notes(r)
    if warnings:
        lines = [f"- {n}" for n in warnings]
        if undermining_notes(r):
            lines.append(
                "- Shu sababli kointegratsiya yoki «uzoq muddatli muvozanat mavjud» deb qat’iy xulosa "
                "qilmang: statsionar qator rangni sun’iy oshirishi mumkinligini va xulosa ishonchsizligini "
                "yozing."
            )
        head = "OGOHLANTIRISHLAR (sharhda albatta eslating, xulosani ular bilan cheklang):"
        parts.append("\n".join([head, *lines]))
    return "\n\n".join(parts)


def interpret_messages(
    question: str | None,
    tool: str,
    params: dict[str, Any],
    r: AnalysisResult,
    labels: dict[str, str] | None = None,
    period: Period | None = None,
) -> list[Message]:
    q = question or f"{TOOL_LABELS_UZ.get(tool, tool)} natijasini sharhlang."
    user = f"Savol: {q}\n\nHisoblangan natija (JSON):\n{result_for_prompt(tool, params, r, labels)}"
    for block in (
        labels_for_prompt(labels or {}, used_columns(params)),
        regression_roles(params, labels or {}),
        guidance_for_prompt(r, period),
    ):
        if block:
            user += f"\n\n{block}"
    return [Message("system", interpret_system(r, period)), Message("user", user)]


def _period(ds: Dataset, tool: str, params: dict[str, Any]) -> Period | None:
    """Time unit of the data a time-series result was computed on (None when unknown or not a time series)."""
    if tool not in PERIOD_TOOLS or not params.get("time"):
        return None
    try:
        return detect_period(load_frame(ds), params["time"], analysed_columns(params))
    except Exception:  # a hint and a check only: the interpretation works without it
        log.warning("time unit detection failed", exc_info=True)
        return None


def context_texts(question: str | None, params: dict[str, Any], r: AnalysisResult, ds: Dataset) -> list[str]:
    """Texts whose numbers the interpretation may legitimately repeat (not computed by the LLM)."""
    texts = [question or "", json.dumps(params, ensure_ascii=False), *r.notes]
    texts += [str(v) for v in r.summary.values() if isinstance(v, str)]
    texts += [c["name"] for c in ds.columns]
    texts += list(column_labels(ds).values())  # indicator names/units shown to the LLM (source metadata)
    texts += [str(row[0]) for t in r.tables for row in t.rows if row and isinstance(row[0], str)]
    texts += [str(x) for s in r.series for x in s.x]  # period labels (history_tail years) shown to the LLM
    return texts


@dataclass
class Prepared:
    dataset_id: Any
    user_id: int
    question: str | None
    local_only: bool
    sensitive: bool
    findings: list[str]
    tool: str | None = None
    params: dict[str, Any] | None = None
    run_id: int | None = None
    notes: list[str] = field(default_factory=list)
    # Conversation turns, set by the caller (ADR-030). The defaults keep a stand-alone question as it was.
    context: list[PriorTurn] | None = None  # see `prior_turns`
    allow_clarify: bool = False  # never two in a row: ignored right after a clarifying question


def prepare(
    db, user_id: int, dataset_id, question: str | None, tool: str | None, params: dict | None
) -> Prepared:
    """Synchronous checks before streaming (404/422 as plain HTTP errors)."""
    ds = get_owned(db, user_id, dataset_id)
    q = (question or "").strip() or None
    if q is None and tool is None:
        raise runs.RunError(422, "Savol yoki tahlil vositasini kiriting.")
    if tool is not None:
        runs.validate_params(tool, params or {})
    findings = detect_sensitive(q or "")
    return Prepared(
        dataset_id=ds.id,
        user_id=user_id,
        question=q,
        local_only=bool(ds.confidential or findings),
        sensitive=bool(findings),
        findings=[f.label_uz for f in findings],
        tool=tool,
        params=params,
    )


def _with_db(fn, *args):
    def call():
        with get_sessionmaker()() as db:
            return fn(db, *args)

    return asyncio.to_thread(call)


def _execute(db, p: Prepared, tool: str, params: dict[str, Any]) -> dict[str, Any]:
    ds = db.get(Dataset, p.dataset_id)
    run = runs.execute(db, p.user_id, ds, tool, params, origin="assistant", question=p.question)
    return runs.run_out(run)


def _dataset(db, dataset_id) -> Dataset:
    ds = db.get(Dataset, dataset_id)
    db.expunge(ds)
    return ds


def _save_interpretation(db, run_id: int, text: str, meta: dict[str, Any]) -> None:
    run = db.get(AnalysisRun, run_id)
    run.interpretation, run.interpretation_meta = text, meta
    db.commit()


def _error(code: str, message: str) -> str:
    return sse_event("error", {"code": code, "message": message})


def _no_provider(e: NoProviderAvailable, manual_hint: bool) -> str:
    code, message = chat_prompts.no_provider_message(
        e.plan.local_only, [(x.provider, x.kind) for x in e.errors]
    )
    message = message.replace("Bu suhbat maxfiy", "Ma’lumotlar to‘plami yoki savol maxfiy")
    if manual_hint:
        message += " Tahlil vositalarini AI’siz, qo‘lda ishga tushirishingiz mumkin."
    return _error(code, message)


async def _plan(
    runtime: LLMRuntime,
    p: Prepared,
    ds: Dataset,
    structure: Structure | None = None,
    frame: pd.DataFrame | None = None,
) -> tuple[str | None, dict | None, dict]:
    """LLM plan with one repair round. Returns (tool, params, info); tool None = not applicable, or a
    clarifying question in info["clarify"]."""
    allow_clarify = p.allow_clarify and not last_was_clarification(p.context)
    question, context = answered_question(p.question or "", p.context, ds)
    messages = plan_messages(ds, question, structure, context, allow_clarify)
    info: dict[str, Any] = {"attempts": 0}
    last_error = ""
    for _ in range(2):
        info["attempts"] += 1
        c = await complete(
            runtime,
            messages,
            local_only=p.local_only,
            sensitive_detected=p.sensitive,
            max_output_tokens=PLAN_MAX_TOKENS,
            temperature=0.0,
        )
        info.update(provider=c.provider, model=c.model, locality=c.locality)
        try:
            plan = parse_plan(c.text, allow_clarify)
            if plan.get("clarify"):
                info["clarify"] = _clarify(plan["clarify"], ds, p, structure)
                return None, None, info
            if plan.get("tool") is None:
                info["reason"] = str(plan.get("reason") or "")[:300]
                return None, None, info
            tool, params, corrections = validate_plan(plan, ds)
            if tool == "forecast" and allow_clarify and not any(t.tool for t in p.context or []):
                time_column = params.get("time") or (structure.time if structure else None)
                choice = forecast_choice(p.question or "", ds, params["value"], time_column)
                if choice:
                    info["clarify"] = choice
                    return None, None, info
            if corrections:
                info["column_corrections"] = corrections
            tool, params, adjustments = adjust_plan(tool, params, structure, frame, p.question or "")
            if adjustments:
                info["adjustments"] = adjustments
            return tool, params, info
        except PlanError as e:
            last_error = str(e)
            messages = [
                *messages,
                Message("assistant", c.text[:2000]),
                Message("user", REPAIR_PROMPT.format(error=last_error)),
            ]
    raise PlanError(last_error)


def _clarify(raw: Any, ds: Dataset, p: Prepared, structure: Structure | None) -> dict[str, Any]:
    known = [p.question or "", describe_uz(structure) if structure else ""]
    known += [t.question for t in p.context or []]
    try:
        return clean_clarify(raw, ds, TOOL_LABELS_UZ, known)
    except ClarifyError as e:
        raise PlanError(str(e)) from e


async def _relay(plan: RoutePlan, messages: list[Message], runtime: LLMRuntime) -> AsyncIterator[Any]:
    """Routed stream with keep-alive pings (see app.llm.relay)."""
    async for item in relay(plan, messages, runtime, KEEPALIVE_SECONDS):
        yield item


def _lookup(p: Prepared, ds: Dataset, structure: Structure, frame: Any) -> dict[str, Any] | None:
    """«2024-yilda qancha edi?» about yearly data the program chose for the question: no plan is needed."""
    labels = chosen_labels(ds)
    if frame is None or not structure.series or not labels:
        return None
    columns = [str(c) for c in frame.columns if c != structure.time]
    if set(columns) != set(labels):
        return None
    last = frame[structure.time].dropna().max()
    last = int(last) if pd.api.types.is_number(last) else None
    return dynamics.lookup_params(
        p.question, columns, structure.time, last, {c: unit for c, (_, unit) in labels.items()}
    )


async def _tell_dynamics(
    p: Prepared, run: dict[str, Any], r: AnalysisResult, ds: Dataset
) -> AsyncIterator[str]:
    """The values in sentences written by the program: no language model, so nothing to misread."""
    started = time.monotonic()
    labels = chosen_labels(ds)
    names, units = {c: n for c, (n, _) in labels.items()}, {c: u for c, (_, u) in labels.items()}
    text = dynamics.answer(r, run["params"], names, units, p.question or "")
    check = {
        **check_numbers(text, dynamics.quoted(r), context_texts(p.question, run["params"], r, ds)).as_dict(),
        "claims": None,
    }
    yield sse_event("delta", {"text": text})
    meta = {
        "provider": None,
        "model": None,
        "locality": None,
        "local_only": p.local_only,
        "check": check,
        "rewrites": 0,
        "latency_ms": int((time.monotonic() - started) * 1000),
    }
    await _with_db(_save_interpretation, run["id"], text, meta)
    yield sse_event(
        "done", {"run_id": run["id"], "text": text, "check": check, "latency_ms": meta["latency_ms"]}
    )


async def interpret(runtime: LLMRuntime, p: Prepared, run: dict[str, Any], ds: Dataset) -> AsyncIterator[str]:
    started = time.monotonic()
    r = AnalysisResult.model_validate(run["result"])
    if run["tool"] == "dynamics":
        async for ev in _tell_dynamics(p, run, r, ds):
            yield ev
        return
    plan = plan_route(
        runtime.providers,
        runtime.settings,
        runtime.book,
        conversation_local_only=p.local_only,
        sensitive_detected=p.sensitive,
    )
    period = await asyncio.to_thread(_period, ds, run["tool"], run["params"])
    messages = interpret_messages(p.question, run["tool"], run["params"], r, column_labels(ds), period)
    text: list[str] = []
    provider = None
    async for item in _relay(plan, messages, runtime):
        if isinstance(item, str):
            yield item
        elif isinstance(item, Started):
            provider = item.provider
            yield sse_event(
                "start",
                {
                    "provider": provider.name,
                    "model": provider.model,
                    "locality": provider.locality,
                    "skipped": [{"provider": e.provider, "kind": e.kind} for e in item.skipped],
                },
            )
        elif isinstance(item, ChatChunk):
            if item.text:
                text.append(item.text)
                yield sse_event("delta", {"text": item.text})
        elif isinstance(item, NoProviderAvailable):
            yield _no_provider(item, manual_hint=False)
            return
        elif isinstance(item, LLMError):
            yield _error(
                "stream_interrupted",
                f"Sharh uzilib qoldi ({item.provider}: "
                f"{chat_prompts.ERROR_KIND_UZ.get(item.kind, item.kind)}). Hisob natijasi saqlandi.",
            )
            return
        else:
            log.exception("analysis.assistant: unexpected error", exc_info=item)
            yield _error("internal", "Ichki xatolik yuz berdi.")
            return
    answer = tidy_scales("".join(text))
    contexts = context_texts(p.question, run["params"], r, ds)
    if period is not None:
        contexts.append(period.describe())  # the years shown to the model in the time unit line
    if any("ci_low" in t.columns for t in r.tables):
        contexts.append(
            "95%"
        )  # the level of the interval columns; flagged «95» cost a rewrite of a right text
    unit_contexts = [p.question or "", *column_labels(ds).values(), *r.notes]

    def check_of(t: str) -> dict[str, Any]:
        # The number check fields stay at the top level (stored runs and clients read them there); the claim
        # check (N-2: test verdicts, H0 wording, coefficient significance) is added under "claims".
        numbers = check_numbers(t, result_numbers(r), contexts)
        claims = check_claims(t, r, period=period, contexts=unit_contexts)
        return {**numbers.as_dict(), "claims": claims.as_dict()}

    check = check_of(answer)
    rw: dict[str, Any] = {"rewrites": 0, "rewrite_kept": None, "rewrite_error": None, "first_check": None}
    if _problems_of(check):
        found = problems(_as_review_check(check), 0) + _number_hints(check, r)
        rw.update(rewrites=1, first_check=check)
        yield sse_event("rewrite", {"problems": found})
        again: list[str] = []
        failed: str | None = None
        async for item in _relay(plan, rewrite_messages(messages, answer, found), runtime):
            if isinstance(item, str):
                yield item
            elif isinstance(item, ChatChunk):
                if item.text:
                    again.append(item.text)
                    yield sse_event("delta", {"text": item.text})
            elif isinstance(item, NoProviderAvailable | LLMError | BaseException):
                # The rewrite failed: the draft stays (sent again in `done`); no error event for the client.
                failed = (
                    f"{item.provider}: {chat_prompts.ERROR_KIND_UZ.get(item.kind, item.kind)}"
                    if isinstance(item, LLMError)
                    else "til modeli javob bermadi"
                )
                if not isinstance(item, NoProviderAvailable | LLMError):
                    log.exception("analysis.assistant: unexpected rewrite error", exc_info=item)
                break
        new_text = tidy_scales(strip_preamble("".join(again))) if failed is None else ""
        new_check = check_of(new_text) if new_text.strip() else None
        if new_check is not None and _problems_of(new_check) <= _problems_of(check):
            answer, check = new_text, new_check
            rw["rewrite_kept"] = True
        else:
            rw.update(rewrite_kept=False, rewrite_error=failed)
    meta = {
        "provider": provider.name if provider else None,
        "model": provider.model if provider else None,
        "locality": provider.locality if provider else None,
        "route_reason": plan.reason,
        "local_only": plan.local_only,
        "check": check,
        **rw,
        "latency_ms": int((time.monotonic() - started) * 1000),
    }
    await _with_db(_save_interpretation, run["id"], answer, meta)
    yield sse_event(
        "done",
        {"run_id": run["id"], "text": answer, "check": check, **rw, "latency_ms": meta["latency_ms"]},
    )


def _number_hints(check: dict[str, Any], r: AnalysisResult) -> list[str]:
    """For each unverified number close to a result value: which value to write (the 2.80e-119 for
    2.80598e-119 slip survived the plain «remove or copy exactly» request on the real model)."""
    values = result_numbers(r)
    hints = []
    for token in check.get("unverified") or []:
        value = nearest(token, values)
        if value is not None:
            hints.append(
                f"«{token}» natijada yo‘q; natijadagi eng yaqin qiymat {readable(value) or _round(value)} — "
                "shu qiymatni yozing "
                "(yaxlitlasangiz, qoidaga ko‘ra yaxlitlang) yoki p-qiymat bo‘lsa «p < 0.001» deb yozing."
            )
    return hints


def _as_review_check(check: dict[str, Any]) -> dict[str, Any]:
    """The interpretation check in the shape `app.research.rewrite` reads (numbers under "numbers")."""
    return {"numbers": {"unverified": check.get("unverified") or []}, "claims": check.get("claims")}


def _problems_of(check: dict[str, Any]) -> int:
    return problem_count(_as_review_check(check))


async def stream_ask(p: Prepared, runtime: LLMRuntime) -> AsyncIterator[str]:
    started = time.monotonic()
    if any(detect_sensitive(t.question) for t in p.context or []):
        p = replace(p, local_only=True, sensitive=True)  # the earlier question is in the planner's prompt
    ds = await _with_db(_dataset, p.dataset_id)
    yield sse_event(
        "meta",
        {
            "local_only": p.local_only,
            "dataset_confidential": ds.confidential,
            "privacy_findings": p.findings,
        },
    )
    tool, params, info = p.tool, p.params, {"source": "user"}
    if tool is None:
        try:
            structure, frame = await asyncio.to_thread(_frame_structure, ds)
            lookup = _lookup(p, ds, structure, frame)
            if lookup is not None:
                tool, params, plan_info = "dynamics", lookup, {"source": "rule"}
            else:
                tool, params, plan_info = await _plan(runtime, p, ds, structure, frame)
        except NoProviderAvailable as e:
            yield _no_provider(e, manual_hint=True)
            return
        except LLMError as e:
            yield _error(
                "providers_failed",
                f"Til modeli javobi uzildi ({e.provider}: {chat_prompts.ERROR_KIND_UZ.get(e.kind, e.kind)}). "
                "Tahlil vositalarini AI’siz, qo‘lda ishga tushirishingiz mumkin.",
            )
            return
        except PlanError as e:
            yield _error(
                "plan_failed",
                f"AI mos tahlil rejasini tuza olmadi ({e}). Vositani qo‘lda tanlab ko‘ring.",
            )
            return
        clarify = plan_info.pop("clarify", None)
        if clarify is not None:
            yield sse_event("clarify", clarify)
            yield sse_event(
                "done",
                {
                    "text": clarify["question"],
                    "clarify": True,
                    "check": None,
                    "latency_ms": int((time.monotonic() - started) * 1000),
                },
            )
            return
        info = {"source": "llm", **plan_info}
        if tool is None:
            yield sse_event("plan", {"tool": None, "params": None, **info})
            yield _error(
                "not_applicable",
                f"Bu savol uchun mos tahlil vositasi topilmadi. {data_allows_uz(ds, structure)}",
            )
            return
    yield sse_event("plan", {"tool": tool, "params": params, **info})
    try:
        run = await _with_db(_execute, p, tool, params or {})
    except runs.RunError as e:
        yield _error("analysis_error", e.detail)
        return
    yield sse_event("result", {"run": run})
    async for ev in interpret(runtime, p, run, ds):
        yield ev


def prepare_interpret(db, user_id: int, run_id: int, question: str | None) -> tuple[Prepared, dict[str, Any]]:
    run = runs.get_owned_run(db, user_id, run_id)
    if run.result is None:
        raise runs.RunError(409, "Bu tahlilda sharhlanadigan natija yo‘q.")
    p = prepare(db, user_id, run.dataset_id, question or run.question, run.tool, run.params)
    return p, runs.run_out(run)


async def stream_interpret(p: Prepared, run: dict[str, Any], runtime: LLMRuntime) -> AsyncIterator[str]:
    ds = await _with_db(_dataset, p.dataset_id)
    yield sse_event(
        "meta",
        {"local_only": p.local_only, "dataset_confidential": ds.confidential, "privacy_findings": p.findings},
    )
    async for ev in interpret(runtime, p, run, ds):
        yield ev
