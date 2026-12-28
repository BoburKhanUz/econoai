"""Values and change of indicators over time (ADR-033).

«Hozir inflyatsiya qancha?», «2024-yilda ish haqi qancha bo‘lgan?» and «... solishtir» are not statistical
questions, and the planner had no tool for them. Real model, 2026-12-28: it answered the first with a
forecast, and the second as «prognoz 4404168, 95% ishonch chegarasi 3799614 dan 5179326 gacha», where the
«interval» was the values of 2023 and 2025. The number check cannot see that: every number was in the result.
So such a question about data the program chose itself is recognised by rule, and the sentences are written
here from the computed values, without a language model.
"""

import re
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from app.analysis.frame import require_columns
from app.analysis.numbers import readable, scale_words
from app.analysis.types import AnalysisError, AnalysisResult, Series, Table, clean_float, result_numbers
from app.datasources.auto_match import mentions_region

MAX_SERIES = 6


class DynamicsParams(BaseModel):
    columns: list[str] = Field(min_length=1, max_length=MAX_SERIES)
    time: str
    periods: list[int] = Field(default_factory=list, max_length=10, description="years asked about")
    same_unit: bool = Field(default=False, description="the columns can share one chart axis")


def _label(v: Any) -> Any:
    if isinstance(v, pd.Timestamp):
        return v.year if (v.month, v.day) in ((1, 1), (12, 31)) else str(v.date())
    f = clean_float(v)
    return int(f) if f is not None and f.is_integer() else str(v)


def _change(value: float, base: float) -> list[float | None]:
    """[absolute, percent]; a percentage of a base that is zero or negative means nothing."""
    return [value - base, 100 * (value - base) / base if base > 0 else None]


def dynamics(df: pd.DataFrame, p: DynamicsParams) -> AnalysisResult:
    require_columns(df, [p.time, *p.columns])
    d = df[[p.time, *p.columns]].dropna(subset=[p.time]).sort_values(p.time)
    if d[p.time].duplicated().any():
        raise AnalysisError(f"«{p.time}» ustunida davrlar takrorlanadi: har davrga bitta qator kerak.")
    summary_rows, period_rows, series, notes = [], [], [], []
    for c in p.columns:
        if not pd.api.types.is_numeric_dtype(d[c]):
            raise AnalysisError(f"«{c}» ustuni sonli emas.")
        s = d[[p.time, c]].dropna()
        if s.empty:
            raise AnalysisError(f"«{c}» ustunida qiymat yo‘q.")
        t = [_label(v) for v in s[p.time]]
        v = [float(x) for x in s[c]]
        lo, hi = v.index(min(v)), v.index(max(v))
        summary_rows.append([c, t[0], v[0], t[-1], v[-1], *_change(v[-1], v[0]), t[lo], v[lo], t[hi], v[hi]])
        asked = [x for x in p.periods if x in t]
        for x in p.periods:
            if x not in t:
                notes.append(f"«{c}» uchun {x}-yil qiymati yo‘q (mavjud davr: {t[0]}–{t[-1]}).")
        for x in asked or [t[-1]]:
            i = t.index(x)
            previous = [t[i - 1], v[i - 1], *_change(v[i], v[i - 1])] if i else [None] * 4
            period_rows.append([c, x, v[i], *previous])
        series.append(Series(name=c, x=t, y=v))
    first = ["first_period", "first_value", "last_period", "last_value", "change", "change_pct"]
    return AnalysisResult(
        tool="dynamics",
        tables=[
            Table(
                name="period_values",
                columns=[
                    "column",
                    "period",
                    "period_value",
                    "previous_period",
                    "previous",
                    "change",
                    "change_pct",
                ],
                rows=period_rows,
            ),
            Table(
                name="dynamics",
                columns=["column", *first, "min_period", "min", "max_period", "max"],
                rows=summary_rows,
            ),
        ],
        series=series,
        notes=notes,
        n_obs=len(d),
    )


def quoted(r: AnalysisResult) -> list[float]:
    """Numbers the answer may quote: those of the result and the ratios and gaps between its columns."""
    out = result_numbers(r)
    out += [s.y[-1] / s.y[0] for s in r.series if s.y and s.y[0] and s.y[-1]]
    for i, a in enumerate(r.series):
        for b in r.series[i + 1 :]:
            other = dict(zip(b.x, b.y, strict=True))
            for x, v in zip(a.x, a.y, strict=True):
                w = other.get(x)
                if v is not None and w is not None:
                    out += [abs(v - w), *([v / w, w / v] if v > 0 and w > 0 else [])]
    return out


# --- which questions ------------------------------------------------------------------------------

_APOSTROPHES = re.compile(r"[‘’ʻʼ`'´]")
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_SPAN = re.compile(
    r"(?:19|20)\d{2}\s*-?\s*(?:yildan|йилдан|dan\b)|\b(?:с|со|since|from)\s+(?:19|20)\d{2}|"
    r"(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}"
)
_WILL = re.compile(r"\b(?:boladi|osadi|oshadi|kamayadi|tushadi|болади|бўлади)\b")
_TIMES = re.compile(r"baravar|barobar|\bmarta|раз[а]?\b|times\b")
_NOW = re.compile(
    r"\b(?:hozir\w*|bugun\w*|joriy yil\w*)|сейчас|на данный момент|хозир|\b(?:now|current(?:ly)?|today)\b"
)
# A question of this kind that also asks for one of these is for the other tools and the model.
_OTHER = re.compile(
    r"prognoz|bashorat|kutil|taxmin|kelajak|kelgusi|kelasi|keyingi|\b\d{1,2}\s*yilga\b|forecast|predict|прогноз|"
    r"tasir|bogliq|sabab|nega\b|nimaga|nima uchun|korrel|regress|elast|\btest|statsionar|kointeg|granger|"
    r"\bvar\b|impuls|shok|munosabat|model|ortacha qiymat|mediana|dispers|tavsifiy|volatil|baholab|"
    r"влия|связ|завис|почему|причин|средн\w+ значен|"
    r"будет|следующ|\bwill\b|next year|"
    r"effect|affect|impact|relat|caus|\bwhy\b|depend|\bmean\b|average of"
)
_ASKS = re.compile(
    r"qancha|\bnech|hozir|solishtir|taqqosla|qiyosla|\bfarq|ozgar|dinamika|tendens|\bosgan|\boshgan|kama[yj]|"
    r"tushgan|kotarilgan|pasaygan|\beng (?:yuqori|past|katta|kichik|kop|kam)|korsat|qanday (?:edi|bolgan)|"
    r"\boxirgi \d|\bsonggi \d|последни\w+ \d|\blast \d|"
    r"сколько|\bкак(?:ой|ая|ова|ов)\b|сравн|измен|динамик|вырос|снизил|сейчас|қанча|солиштир|ўзгар|"
    r"how (?:much|many|has|did)|what (?:is|was)|compar|chang|trend|current"
)


def lookup_params(
    question: str, columns: list[str], time: str | None, last: int | None, units: dict[str, str]
) -> dict[str, Any] | None:
    """Parameters for `dynamics` when the question only asks what the values are or how they changed."""
    q = _APOSTROPHES.sub("", question.lower())
    if time is None or last is None or not 1 <= len(columns) <= MAX_SERIES:
        return None
    if _OTHER.search(q) or not _ASKS.search(q):
        return None
    # «2015 yildan beri», «с 2015 года», «2015–2020 yillarda»: the span of the table, not a year asked about
    years = [int(y) for y in dict.fromkeys(_YEAR.findall(_SPAN.sub(" ", q)))]
    if any(y > last for y in years) or (_WILL.search(q) and not years and not _NOW.search(q)):
        return None  # a year that has not come yet: a forecast
    same = len({units.get(c) for c in columns}) == 1 and all(units.get(c) for c in columns)
    return {"columns": columns, "time": time, "periods": years[:10], "same_unit": same}


# --- the answer -----------------------------------------------------------------------------------


def _is_percent(unit: str) -> bool:
    return bool(re.search(r"foiz|%|percent", unit, re.IGNORECASE))


def _fmt(v: float, unit: str) -> str:
    if _is_percent(unit):
        return f"{_plain(v, 1 if abs(v) >= 1 else 2)}%"
    words = None if scale_words([unit]) else readable(v)
    text = words or _plain(v, 0 if abs(v) >= 1000 else 2)
    short = unit.split(",")[-1].strip().removeprefix("joriy ")
    return f"{text} {short}".strip()


def _plain(v: float, digits: int) -> str:
    text = f"{v:,.{digits}f}".replace(",", "\u00a0")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _when(period: Any) -> str:
    return f"{period}-yilda" if isinstance(period, int) else f"{period} davrida"


def _versus(row: list[Any], unit: str) -> str:
    _, _, value, before, base, change, pct = row
    if before is None:
        return ""
    if _fmt(value, unit) == _fmt(base, unit):
        return f" Bu {_when(before)}gi bilan {'bir xil' if value == base else 'deyarli bir xil'}."
    than = f" Bu {_when(before)}gidan ({_fmt(base, unit)})"
    if _is_percent(unit):
        gap = _plain(abs(change), 1 if abs(change) >= 0.1 else 2)
        return f"{than} {gap} foiz bandiga {'yuqori' if change > 0 else 'past'}."
    share = f" {_plain(abs(pct), 1)}%" if pct is not None else ""
    return f"{than}{share} {'ko‘p' if change > 0 else 'kam'}."


def _comparison(r: AnalysisResult, names: dict[str, str], unit: str, period: Any) -> str:
    """The columns in one unit side by side, in the asked period or the last one that all of them have."""
    at = [dict(zip(s.x, s.y, strict=True)) for s in r.series]
    common = [x for x in r.series[0].x if all(a.get(x) is not None for a in at)]
    if not common:
        return ""
    x = period if period in common else common[-1]
    # «YaIM — Qozog‘iston» and «YaIM — O‘zbekiston»: the indicator once, then the countries
    split = {c: n.rpartition(" — ") for c, n in names.items()}
    heads = {head for head, _, _ in split.values()}
    places = len(heads) == 1 and "" not in heads
    short = {c: tail for c, (_, _, tail) in split.items()} if places else names
    head = f"{heads.pop()}, " if places else ""
    rows = sorted(((a[x], short[s.name]) for a, s in zip(at, r.series, strict=True)), reverse=True)
    text = f"{head}{_when(x)}: {'; '.join(f'{n} — {_fmt(v, unit)}' for v, n in rows)}."
    (top, top_name), (low, low_name) = rows[0], rows[-1]
    if top == low:
        return text
    than = f"{top_name}da {low_name}dagidan" if places else f"{top_name} {low_name}dan"
    if _is_percent(unit):
        gap = _plain(top - low, 1 if top - low >= 0.1 else 2)
        return f"{text} {than} {gap} foiz bandiga yuqori."
    if low > 0:
        return f"{text} {than} {_plain(top / low, 2)} marta katta."
    return text


def answer(
    r: AnalysisResult, params: dict[str, Any], names: dict[str, str], units: dict[str, str], question: str
) -> str:
    """The result in Uzbek sentences. Every number is a value of the result, rounded."""
    tables = {t.name: t.rows for t in r.tables}
    columns = [s.name for s in r.series]
    names = {c: names.get(c) or c for c in columns}
    q = _APOSTROPHES.sub("", question.lower())
    asked = params.get("periods") or []
    # The table has one national series: said in the text itself, which also goes to the Word report.
    region = len(columns) == 1 and mentions_region(question)
    parts = ["Bu butun mamlakat bo‘yicha qiymat, hudud bo‘yicha emas."] if region else []
    for s in r.series:
        gone = [str(x) for x in asked if x not in s.x]
        if gone:
            span = f"mavjud davr: {s.x[0]}–{s.x[-1]}"
            parts.append(f"{names[s.name]}: {', '.join(gone)}-yil uchun qiymat yo‘q ({span}).")
    if len(columns) > 1 and params.get("same_unit"):
        parts.append(_comparison(r, names, units.get(columns[0], ""), asked[-1] if asked else None))
    for c in columns:
        unit = units.get(c, "")
        rows = [row for row in tables["period_values"] if row[0] == c]
        lines = [f"{_when(row[1])} {_fmt(row[2], unit)}.{_versus(row, unit)}" for row in rows]
        text = f"{names[c]}: " + " ".join(lines)
        _, t0, v0, t1, v1, _, pct, tlo, vlo, thi, vhi = next(x for x in tables["dynamics"] if x[0] == c)
        if t0 != t1:
            sign = "+" if (pct or 0) >= 0 else "−"
            grown = "" if pct is None or _is_percent(unit) else f" ({sign}{_plain(abs(pct), 1)}%)"
            if _TIMES.search(q) and v0 > 0 and not _is_percent(unit):
                grown = grown.replace(")", f", ya’ni {_plain(v1 / v0, 2)} baravar)")
            text += f" {t0}–{t1}-yillarda: boshida {_fmt(v0, unit)}, oxirida {_fmt(v1, unit)}{grown}"
            for word, t, v in (("eng yuqori", thi, vhi), ("eng past", tlo, vlo)):
                if t not in (t0, t1) or "eng " in q:
                    text += f"; {word} {_when(t)} ({_fmt(v, unit)})"
            text += "."
        parts.append(text)
    if _NOW.search(q):
        last = max((s.x[-1] for s in r.series), key=str)
        parts.append(f"Rasmiy yillik ma’lumot {last}-yilgacha chiqqan; bundan yangisi bu manbada hali yo‘q.")
    return "\n\n".join(x for x in parts if x)
