"""Verify that every number in an LLM interpretation comes from a computed result (rule 10).

A number in the text is *verified* when it equals, after the rounding the text itself shows, one of:
- a number of the result (`result_numbers`), as is or ×100 (shown as a percentage);
- a number written in the question, the parameters, column names or the result's own text (model name, notes);
- a conventional significance level (0.001, 0.01, 0.05, 0.1) or a small whole number 0–10 (counts, ordinals).
Signs are ignored (comparison is on absolute values), so a sign mistake is not caught here — the number
itself still exists in the result. Anything else (e.g. a difference or ratio the LLM computed itself, or an
invented value) is reported as *unverified* and shown to the user as such.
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
# "3.50 × 10^-24", "3.50 \times 10^{-24}" (LaTeX), "3,5·10^-4": one number in scientific notation.
_SCI_TIMES = re.compile(
    r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:×|\*|·|\\times|\\cdot)\s*10\s*\^\s*\{?\s*([-+\u2212]?\d+)\s*\}?"
)
CONVENTIONAL = (0.001, 0.01, 0.05, 0.1)
SMALL_INT_MAX = 10


@dataclass(frozen=True)
class Number:
    token: str
    candidates: tuple[tuple[float, int], ...]  # (value, decimals shown); >1 when the separator is ambiguous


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


def extract_numbers(text: str) -> list[Number]:
    text = text or ""
    found: list[tuple[int, Number]] = []
    for m in _SCI_TIMES.finditer(text):
        cands = _parse(f"{m.group(1)}e{m.group(2)}")
        if cands:
            found.append((m.start(), Number(m.group(0), cands)))
    # Blank the "a × 10^b" spans so their parts are not read again as separate numbers.
    rest = _SCI_TIMES.sub(lambda m: " " * len(m.group(0)), text)
    for m in _NUM.finditer(rest):
        cands = _parse(m.group(0))
        if cands:
            found.append((m.start(), Number(m.group(0), cands)))
    return [n for _, n in sorted(found, key=lambda x: x[0])]


def _matches(value: float, decimals: int, allowed: Iterable[float]) -> bool:
    tol = 0.5 * 10 ** (-decimals) + 1e-9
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
    return [v for t in texts for n in extract_numbers(t) for v, _ in n.candidates]


def check_numbers(
    text: str, result_values: Iterable[float], context_texts: Iterable[str] = ()
) -> NumberCheck:
    allowed = [*result_values, *allowed_from_texts(context_texts), *CONVENTIONAL]
    report = NumberCheck()
    for n in extract_numbers(text):
        report.checked += 1
        ok = any(
            (d == 0 and v == int(v) and 0 <= v <= SMALL_INT_MAX) or _matches(v, d, allowed)
            for v, d in n.candidates
        )
        bucket = report.verified if ok else report.unverified
        if n.token not in bucket:  # each distinct number listed once; `checked` counts every occurrence
            bucket.append(n.token)
    return report
