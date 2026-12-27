"""Verify that every number in an LLM interpretation comes from a computed result (rule 10).

A number in the text is *verified* when it equals, after the rounding the text itself shows, one of:
- a number of the result (`result_numbers`), as is or ×100 (shown as a percentage);
- a number written in the question, the parameters, column names or the result's own text (model name, notes);
- a conventional significance level (0.001, 0.01, 0.05, 0.1) or a small whole number 0–10 (counts, ordinals).
Signs are ignored (comparison is on absolute values), so a sign mistake is not caught here — the number
itself still exists in the result; `impossible_probabilities` finds the one sign mistake that is always wrong,
a p-value written negative (or above 1). Anything else (e.g. a difference or ratio the LLM computed itself, or
an invented value) is reported as *unverified* and shown to the user as such.

A scale word after the number belongs to it: «192.97 milliard» is 192 970 000 000 and is compared as such.
The number without the word counts only when the data itself is in that unit («mlrd so‘m» in a label, the
question, …).
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

_NUM = re.compile(
    r"(?<![\w.,])(?:"
    r"\d+(?:[.,]\d+)?[eE][-+\u2212]?\d+"  # scientific: 1.99e-97 (p-values)
    r"|\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?"  # 12 345,6
    r"|\d+(?:[.,]\d+)*"
    r")(?![\w])",
    re.UNICODE,
)
_SCI = re.compile(r"^(\d+)(?:[.,](\d+))?[eE]([-+\u2212]?\d+)$")
# "3.50 × 10^-24", "3.50 \times 10^{-24}" (LaTeX), "3,5·10^-4", "3.5 x 10^(-4)", "3.5×10⁻²⁴" (superscript):
# one number in scientific notation. The exponent is required, so "2 x 10" stays two numbers.
_SUPERSCRIPT = str.maketrans(
    "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207b\u207a", "0123456789-+"
)
_SCI_TIMES = re.compile(
    r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:×|\*|·|\u22c5|\\times|\\cdot|[xX\u0445])\s*10\s*"
    r"(?:\^\s*\{?\s*\(?\s*([-+\u2212]?\d+)\s*\)?\s*\}?"
    r"|([\u207b\u207a]?[\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+))"
)
# LaTeX the local model writes despite the prompt (N-1, seen with gemma4:e4b):
# "$1.18\text{e-}16$", "$3.50124\mathrm{e}-24$" -> one number in e-notation;
# "3{,}5" (decimal comma) -> "3,5"; "12\,345" (thin-space thousands) -> "12 345".
_LATEX_E = re.compile(
    r"(\d)\s*\\(?:mathrm|text|textrm|rm|mathit|operatorname)\s*\{\s*([eE])\s*([-+\u2212]?)\s*\}"
    r"\s*\{?\s*([-+\u2212]?)\s*\}?\s*\{?\s*(\d+)\s*\}?"
)
_LATEX_DEC_COMMA = re.compile(r"(\d)\{,\}(\d)")
_LATEX_THIN = re.compile(r"(\d)\\[,;:! ](?=\d{3}(?!\d))")
# Real model, 2026-12-27 forecast of GDP in dollars: «192968702558 milliard» for 192968702558 — a billion
# times too much, and the number check passed it, because it read only the digits.
_SCALES = {
    1e3: r"ming|тыс(?:яч)?|thousands?",
    1e6: r"million|mln|миллион|млн",
    1e9: r"milliard|mlrd|миллиард|млрд|billions?|bn",
    1e12: r"trillion|trln|триллион|трлн",
}
_SCALE = re.compile("|".join(f"({words})" for words in _SCALES.values()), re.IGNORECASE)
_SCALE_AFTER = re.compile(rf"[ \u00a0\u202f]*(?:{_SCALE.pattern})[^\W\d_]*", re.IGNORECASE)
_SCALE_WORD = re.compile(rf"(?<![^\W\d_])(?:{_SCALE.pattern})", re.IGNORECASE)
_SCALE_TWICE = re.compile(rf"(?<![^\W\d_])({'|'.join(_SCALES.values())})(?:\s+\1)+", re.IGNORECASE)
RAW_IN_UNIT_MAX = 1e9  # «192968702558 milliard» is a mistake even where the data is in billions
CONVENTIONAL = (0.001, 0.01, 0.05, 0.1)
SMALL_INT_MAX = 10


@dataclass(frozen=True)
class Number:
    token: str
    candidates: tuple[tuple[float, int], ...]  # (value, decimals shown); >1 when the separator is ambiguous
    scale: float = 1.0  # of the word after it («192.97 milliard» -> 1e9); not applied to `candidates`
    scale_text: str = ""  # that word as written, with the space before it


def _parse(token: str) -> tuple[tuple[float, int], ...]:
    sci = _SCI.match(token)
    if sci:
        whole, frac, exp = sci.group(1), sci.group(2) or "", int(sci.group(3).replace("\u2212", "-"))
        return ((float(f"{whole}.{frac or 0}e{exp}"), len(frac) - exp),)
    t = re.sub(r"[ \u00a0\u202f]", "", token)
    if "," in t and "." in t:
        dec = "," if t.rfind(",") > t.rfind(".") else "."
        other = "." if dec == "," else ","
        t = t.replace(other, "")
        if t.count(dec) != 1:
            return ()
        whole, frac = t.split(dec)
        return ((float(f"{whole}.{frac}"), len(frac)),)
    for sep in (",", "."):
        n = t.count(sep)
        if n == 0:
            continue
        parts = t.split(sep)
        if n == 1:
            whole, frac = parts
            out = [(float(f"{whole}.{frac}"), len(frac))]
            if sep == "," and len(frac) == 3 and whole != "0":  # "1,234" may mean one thousand …
                out.append((float(whole + frac), 0))
            return tuple(out)
        if sep == "," and all(len(p) == 3 for p in parts[1:]) and len(parts[0]) <= 3:
            return ((float("".join(parts)), 0),)
        return ()  # "1.2.3", dates, ARIMA orders like "1,1,0": not a single number
    return ((float(t), 0),)


def normalize_latex(text: str) -> str:
    """Rewrite LaTeX number notation as plain text (only digits/signs/separators; words are left alone)."""
    text = _LATEX_E.sub(lambda m: f"{m.group(1)}e{m.group(3) or m.group(4)}{m.group(5)}", text)
    text = _LATEX_DEC_COMMA.sub(r"\1,\2", text)
    return _LATEX_THIN.sub(r"\1 ", text)


def _scale_of(m: re.Match[str]) -> float:
    return next(size for size, word in zip(_SCALES, m.groups(), strict=True) if word)


def scale_words(texts: Iterable[str]) -> set[float]:
    """The scales named in the texts: «YaIM, mlrd so‘m» -> {1e9}."""
    return {_scale_of(m) for t in texts for m in _SCALE_WORD.finditer(t or "")}


def tidy_scales(text: str) -> str:
    """«215.64 milliard milliard» -> «215.64 milliard» (real model, 2026-12-27): twice is a slip."""
    return _SCALE_TWICE.sub(r"\1", text)


def readable(v: float) -> str | None:
    """«192.97 milliard» for 192968702558; None below a billion and where words do not help."""
    for size, word in ((1e12, "trillion"), (1e9, "milliard")):
        if size <= abs(v) < 1e15:
            return f"{v / size:.2f} {word}"
    return None


def extract_numbers(text: str) -> list[Number]:
    text = normalize_latex(text or "")
    found: list[tuple[int, Number]] = []
    for m in _SCI_TIMES.finditer(text):
        exponent = m.group(2) or m.group(3).translate(_SUPERSCRIPT)
        cands = _parse(f"{m.group(1)}e{exponent}")
        if cands:
            found.append((m.start(), Number(m.group(0), cands)))
    # Blank the "a × 10^b" spans so their parts are not read again as separate numbers.
    rest = _SCI_TIMES.sub(lambda m: " " * len(m.group(0)), text)
    for m in _NUM.finditer(rest):
        cands = _parse(m.group(0))
        if cands:
            scale, end = 1.0, m.end()
            while word := _SCALE_AFTER.match(rest, end):  # «5 ming milliard» is 5 trillion
                scale, end = scale * _scale_of(word), word.end()
            found.append((m.start(), Number(m.group(0), cands, scale, rest[m.end() : end])))
    return [n for _, n in sorted(found, key=lambda x: x[0])]


def _matches_scaled(n: Number, allowed: Iterable[float]) -> bool:
    allowed = [abs(a) for a in allowed]
    return any(
        abs(v * n.scale - a) <= 0.5 * 10 ** (-d) * n.scale * (1 + 1e-6)
        for v, d in n.candidates
        for a in allowed
    )


def _matches(value: float, decimals: int, allowed: Iterable[float]) -> bool:
    # Half a unit of the last shown digit, plus a relative margin for float error. (An absolute 1e-9 margin
    # made every tiny number match every other tiny number, e.g. p = 4.2e-24 "verified" by p = 3.5e-24.)
    tol = 0.5 * 10 ** (-decimals) * (1 + 1e-6)
    for a in allowed:
        a = abs(a)
        if abs(value - a) <= tol or abs(value - a * 100) <= tol:
            return True
    return False


@dataclass
class NumberCheck:
    checked: int = 0
    verified: list[str] = field(default_factory=list)
    unverified: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"checked": self.checked, "verified": self.verified, "unverified": self.unverified}


def allowed_from_texts(texts: Iterable[str]) -> list[float]:
    numbers = [n for t in texts for n in extract_numbers(t)]
    return [v for n in numbers for v, _ in n.candidates] + [
        v * n.scale for n in numbers if n.scale != 1 for v, _ in n.candidates
    ]


def check_numbers(
    text: str, result_values: Iterable[float], context_texts: Iterable[str] = ()
) -> NumberCheck:
    context_texts = list(context_texts)
    allowed = [*result_values, *allowed_from_texts(context_texts), *CONVENTIONAL]
    units = scale_words(context_texts)
    report = NumberCheck()
    for n in extract_numbers(text):
        report.checked += 1
        ok = any(
            (d == 0 and v == int(v) and 0 <= v <= SMALL_INT_MAX) or _matches(v, d, allowed)
            for v, d in n.candidates
        )
        token = n.token
        if n.scale != 1:
            in_unit = n.scale in units and all(v < RAW_IN_UNIT_MAX for v, _ in n.candidates)
            ok = _matches_scaled(n, allowed) or (ok and in_unit)
            token += n.scale_text
        bucket = report.verified if ok else report.unverified
        if token not in bucket:  # each distinct number listed once; `checked` counts every occurrence
            bucket.append(token)
    return report


NEAREST_MAX_REL = 0.05


def nearest(token: str, result_values: Iterable[float]) -> float | None:
    """The result value an unverified number most likely stands for (a rounding slip such as «2.80e-119» for
    2.80598e-119 — the model truncated instead of rounding; 2026-12-24/25 VAR probes), or None when no value
    is within 5%. Only a hint for the rewrite request: the number stays unverified."""
    best: tuple[float, float] | None = None
    for n in extract_numbers(token):
        # «192.90 milliard» is near 192 968 702 558; so is «192968702558 milliard», whose word is the mistake.
        for v in {c * k for c, _ in n.candidates for k in (1, n.scale)}:
            if v == 0:
                continue
            for a in result_values:
                a = abs(a)
                if a == 0:
                    continue
                rel = abs(v - a) / a
                if rel <= NEAREST_MAX_REL and (best is None or rel < best[0]):
                    best = (rel, a)
    return best[1] if best else None


# --- probabilities that cannot be (a negative p-value, p > 1) -----------------------------------------------
# Real model, 2026-12-25 VAR run (docs/audit/logs/2026-12-25-interpret-checks/after-var-1.json): «… o'tgan 1
# yilgi qiymati ham -0.00953993 darajasida ahamiyatli bog'liqlikni ko'rsatadi» and «… -0.019285 darajasida
# ahamiyatli bo'ladi» — both are p-values of the result, written with a minus. The number check passed them
# (signs are ignored). A number is an impossible probability when
# - it is written as a p-value («p = -0.0095», «p-qiymati -0.0095», «p < 1.3») and is negative or above 1; or
# - it is written with a minus, its absolute value is one of the result's p-values (`p_values`) at the shown
#   rounding, and no value of the result (`signed_values`) is that negative number (so a negative coefficient
#   that happens to equal a p-value is not flagged).
# A minus counts only as a sign: attached to the number and not after a letter, digit or «)» («x(t-1)»,
# «2010-2015», «0.1-0.3»; «testi – 0.907» is a dash). The second rule needs at least two significant digits
# («-0.1» may be a rounded difference that happens to round like a p-value).
_MINUS = "-\u2212\u2013"
MIN_SIGNIFICANT = 2
_SIGNED_NUM = re.compile(
    r"(?<![\w.,)])([" + _MINUS + r"])((?:\d+(?:[.,]\d+)?[eE][-+\u2212]?\d+)|\d+(?:[.,]\d+)?)(?![\w.,]?\d)"
)
_P_PREFIX = re.compile(
    r"(?<![\w'’‘ʻ])p(?:\s*[-\u2013]?\s*(?:qiymat|value)\w*)?\s*(?:=|<|>|≤|≥|<=|>=|:)?\s*$", re.IGNORECASE
)
_P_WRITTEN = re.compile(
    r"(?<![\w'’‘ʻ])p(?:\s*[-\u2013]?\s*(?:qiymat|value)\w*)?\s*(?:=|<|>|≤|≥|<=|>=|:)?\s*"
    r"((?:\d+(?:[.,]\d+)?[eE][-+\u2212]?\d+)|\d+(?:[.,]\d+)?)(?![\w.,]?\d)(?!\s*%)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ImpossibleProbability:
    token: str  # as written, with its sign
    reason: str  # "negative" | "above_one"
    value: float  # the absolute value (the p-value the text most likely meant, for "negative")


def _significant_digits(token: str) -> int:
    mantissa = re.split(r"[eE]", token)[0]
    return len(re.sub(r"[.,]", "", mantissa).lstrip("0"))


def shown_matches(token: str, values: Iterable[float]) -> bool:
    return any(_matches(v, d, values) for v, d in _parse(token))


def impossible_probabilities(
    text: str, p_values: Iterable[float], signed_values: Iterable[float]
) -> list[ImpossibleProbability]:
    text = normalize_latex(text or "")
    p_values = [abs(v) for v in p_values]
    signed = list(signed_values)
    negatives = [-v for v in signed if v < 0]  # absolute values that the result has as negative numbers
    out: list[ImpossibleProbability] = []
    seen: set[str] = set()
    for m in _SIGNED_NUM.finditer(text):
        token = m.group(2)
        before = text[max(0, m.start() - 30) : m.start()]
        as_p = bool(_P_PREFIX.search(before))
        if not as_p and (
            _significant_digits(token) < MIN_SIGNIFICANT
            or not shown_matches(token, p_values)
            or shown_matches(token, negatives)
        ):
            continue
        written = m.group(0).strip()
        if written not in seen:
            seen.add(written)
            value = _parse(token)[0][0] if _parse(token) else 0.0
            out.append(ImpossibleProbability(written, "negative", value))
    for m in _P_WRITTEN.finditer(text):
        cands = _parse(m.group(1))
        if cands and all(v > 1 for v, _ in cands) and m.group(1) not in seen:
            seen.add(m.group(1))
            out.append(ImpossibleProbability(m.group(1), "above_one", cands[0][0]))
    return out


# --- a fraction written as a percentage ---------------------------------------------------------------------
# Real model, 2026-12-26 after-run, fevd2 (docs/audit/logs/2026-12-26-claims-new-tools/after-fevd2.json):
# «… 10-yilda esa 0.006917% ulushi investitsiya zarbasidan tushuntiriladi». The FEVD share is the fraction
# 0.006917, i.e. 0.69%; the text wrote the fraction with a percent sign. The number check passed it
# (0.006917 is a number of the result). A number is a fraction written as a percentage when
# - it is followed by «%» or «foiz» and is above 0 and at most 1;
# - it equals, at the shown rounding, one of the result's fractions (`fractions`: shares, R²);
# - it equals no other number of the result (`values`) as is or ×100 — e.g. a variable measured in percent,
#   or the right percentage of another share — and no number of the question or labels (`context_values`);
# - it shows at least two significant digits and is not a conventional level («1%», «0.1%»).
FRACTION_MIN_SIGNIFICANT = 2
_PERCENT_NUM = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)(?![\w.,]?\d)\s*(?:%|foiz)", re.IGNORECASE)
_PERCENT_LEVELS = tuple(level * 100 for level in CONVENTIONAL)  # 0.1, 1, 5, 10 (%)


@dataclass(frozen=True)
class FractionAsPercent:
    token: str  # the number as written, without the percent sign
    fraction: float  # the result's fraction it stands for


def fractions_as_percent(
    text: str, fractions: Iterable[float], values: Iterable[float], context_values: Iterable[float] = ()
) -> list[FractionAsPercent]:
    text = normalize_latex(text or "")
    fractions = [abs(f) for f in fractions if 0 < abs(f) <= 1]
    if not fractions:
        return []
    # The other numbers of the result: every value that is not one of the fractions (a share also appears in
    # the summary table and the chart series, so all copies are dropped).
    exact = set(fractions)
    remaining = [abs(v) for v in values if abs(v) not in exact]
    scaled = [v * 100 for v in values]
    context = [abs(v) for v in context_values]
    out: list[FractionAsPercent] = []
    seen: set[str] = set()
    for m in _PERCENT_NUM.finditer(text):
        token = m.group(1)
        if token in seen or _significant_digits(token) < FRACTION_MIN_SIGNIFICANT:
            continue
        for value, decimals in _parse(token):
            if not 0 < value <= 1 or any(abs(value - level) < 1e-12 for level in _PERCENT_LEVELS):
                continue
            tol = 0.5 * 10 ** (-decimals) * (1 + 1e-6)
            hit = next((f for f in fractions if abs(value - f) <= tol), None)
            if hit is None:
                continue
            if any(abs(value - a) <= tol for a in (*remaining, *scaled, *context)):
                continue  # the same digits mean something else in the result or the question: not judged
            seen.add(token)
            out.append(FractionAsPercent(token, hit))
            break
    return out
