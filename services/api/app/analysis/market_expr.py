"""Demand and supply formulas as exact rational functions of one variable (ADR-035).

A formula from the user's text («100 - 4P», «20 + 0,5P», «240/P», «50 - P^2») is read by a small parser of
its own: numbers, the variable, + - * / ^ and brackets. Nothing is executed and nothing is guessed: whatever
the parser does not know makes the formula unreadable. Coefficients are fractions, so 1/3 stays 1/3.
"""

import re
from dataclasses import dataclass
from fractions import Fraction

import numpy as np

MAX_DEGREE = 6
MAX_DIGITS = 15
Poly = tuple[Fraction, ...]  # coefficients from the constant term up; the zero polynomial is ()


class FormulaError(ValueError):
    """The text is not a formula this module understands."""


def _trim(p: list[Fraction]) -> Poly:
    while p and p[-1] == 0:
        p.pop()
    if len(p) > MAX_DEGREE + 1:
        raise FormulaError("degree too high")
    return tuple(p)


def padd(a: Poly, b: Poly, sign: int = 1) -> Poly:
    n = max(len(a), len(b))
    a, b = (p + (Fraction(0),) * (n - len(p)) for p in (a, b))
    return _trim([x + sign * y for x, y in zip(a, b, strict=True)])


def pmul(a: Poly, b: Poly) -> Poly:
    out = [Fraction(0)] * max(len(a) + len(b) - 1, 0)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            out[i + j] += x * y
    return _trim(out)


def pval(p: Poly, x: Fraction) -> Fraction:
    total = Fraction(0)
    for c in reversed(p):
        total = total * x + c
    return total


def pderiv(p: Poly) -> Poly:
    return _trim([c * i for i, c in enumerate(p)][1:])


@dataclass(frozen=True)
class Rational:
    num: Poly
    den: Poly = (Fraction(1),)

    def __post_init__(self) -> None:
        if not self.den:
            raise FormulaError("division by zero")
        if len(self.den) == 1 and self.den[0] != 1:
            object.__setattr__(self, "num", tuple(c / self.den[0] for c in self.num))
            object.__setattr__(self, "den", (Fraction(1),))

    @property
    def linear(self) -> bool:
        return len(self.den) == 1 and len(self.num) <= 2

    @property
    def constant(self) -> bool:
        return len(self.den) == 1 and len(self.num) <= 1

    def coefficients(self) -> tuple[Fraction, Fraction]:
        """a and b of a + b·x (linear formulas only)."""
        a, b = (*self.num, Fraction(0), Fraction(0))[:2]
        return a, b

    def at(self, x: Fraction) -> Fraction | None:
        d = pval(self.den, x)
        return None if d == 0 else pval(self.num, x) / d

    def slope_at(self, x: Fraction) -> Fraction | None:
        d = pval(self.den, x)
        if d == 0:
            return None
        return (pval(pderiv(self.num), x) * d - pval(self.num, x) * pval(pderiv(self.den), x)) / d**2

    def __add__(self, o: "Rational") -> "Rational":
        return Rational(padd(pmul(self.num, o.den), pmul(o.num, self.den)), pmul(self.den, o.den))

    def __sub__(self, o: "Rational") -> "Rational":
        return Rational(padd(pmul(self.num, o.den), pmul(o.num, self.den), -1), pmul(self.den, o.den))

    def __mul__(self, o: "Rational") -> "Rational":
        return Rational(pmul(self.num, o.num), pmul(self.den, o.den))

    def __truediv__(self, o: "Rational") -> "Rational":
        return Rational(pmul(self.num, o.den), pmul(self.den, o.num))


def inverse_linear(f: Rational) -> Rational:
    """x = a + b·y → y = (x − a) / b."""
    a, b = f.coefficients()
    if not f.linear or b == 0:
        raise FormulaError("only a linear formula can be inverted")
    return Rational((-a / b, 1 / b))


def roots(p: Poly) -> list[Fraction]:
    """Real roots in increasing order; a root that is a simple fraction is returned exactly."""
    if len(p) < 2:
        return []
    if len(p) == 2:
        return [-p[0] / p[1]]
    found: list[Fraction] = []
    for r in np.roots([float(c) for c in reversed(p)]):
        if abs(r.imag) > 1e-7 * max(1.0, abs(r)):
            continue
        x = Fraction(float(r.real))
        near = x.limit_denominator(10_000)
        x = near if pval(p, near) == 0 else x
        if not any(abs(x - y) <= Fraction(1, 10**6) * max(1, abs(x)) for y in found):
            found.append(x)
    return sorted(found)


# --- reading ------------------------------------------------------------------------------------

_TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:[.,]\d+)?)|(?P<var>[A-Za-z])(?![A-Za-z‘’'ʻ])|(?P<op>[-+*/^()]))")


def tokens(text: str, variable: str) -> tuple[list[str], str]:
    """The formula at the start of `text` as tokens, and the rest of the text."""
    out, pos = [], 0
    while m := _TOKEN.match(text, pos):
        if (v := m["var"]) and v.upper() != variable:
            break
        if m["num"] and len(m["num"]) > MAX_DIGITS:
            raise FormulaError("number too long")
        out.append("x" if v else (m["num"] or m["op"]).replace(",", "."))
        pos = m.end()
    return out, text[pos:]


def read_formula(text: str, variable: str) -> Rational:
    """The formula `text` starts with; words after it are allowed («100 - 4P bo‘lsa», «10 + 5P (dona)»)."""
    toks, rest = tokens(text, variable)
    tail = rest.lstrip()
    # «100 - 4Y», «100 - 4P + 2I», «5%»: something the parser does not know belongs to the formula.
    glued = bool(rest) and rest[0].isalpha() and bool(toks) and toks[-1] != "("
    letter = re.match(r"[A-Za-z](?![A-Za-z‘’'ʻ])", tail) and toks and toks[-1] in "+-*/^("
    if tail.startswith(("%", "^", "√", "=")) or glued or letter:
        raise FormulaError("unknown symbol")
    if toks and toks[-1] in ("+", "*", "/", "^"):
        raise FormulaError("unfinished formula")
    while toks and toks[-1] in ("-", "("):  # a dash or a bracket that opens the words after the formula
        toks.pop()
    while toks.count("(") > toks.count(")") and "(" in toks:  # «100 - 4P (P < 25)»
        toks = toks[: len(toks) - 1 - toks[::-1].index("(")]
    p = _Parser(toks)
    value = p.sum()
    if p.pos != len(toks):
        raise FormulaError("extra symbols")
    return value


class _Parser:
    def __init__(self, toks: list[str]) -> None:
        self.toks, self.pos = toks, 0

    def peek(self) -> str:
        return self.toks[self.pos] if self.pos < len(self.toks) else ""

    def take(self) -> str:
        t = self.peek()
        self.pos += 1
        return t

    def sum(self) -> Rational:
        sign = self.take() if self.peek() in ("+", "-") else "+"
        value = self.product()
        if sign == "-":
            value = Rational(()) - value
        while self.peek() in ("+", "-"):
            value = value + self.product() if self.take() == "+" else value - self.product()
        return value

    def product(self) -> Rational:
        value = self.power()
        divided = False
        while True:
            t = self.peek()
            if t in ("*", "/"):
                self.take()
                divided = t == "/"
                right = self.power()
                value = value / right if divided else value * right
            elif t == "x" or t == "(" or (t and t[0].isdigit()):
                if divided or t[0].isdigit():  # «100/2P» and «P 5» can be read in two ways
                    raise FormulaError("ambiguous product")
                value = value * self.power()
            else:
                return value

    def power(self) -> Rational:
        base = self.atom()
        if self.peek() != "^":
            return base
        self.take()
        negative = self.peek() == "-" and bool(self.take())
        t = self.take()
        if not t.isdigit() or int(t) > MAX_DEGREE:
            raise FormulaError("only whole powers")
        value = Rational((Fraction(1),))
        for _ in range(int(t)):
            value = value * base
        return Rational((Fraction(1),)) / value if negative else value

    def atom(self) -> Rational:
        t = self.take()
        if t == "x":
            return Rational((Fraction(0), Fraction(1)))
        if t == "(":
            value = self.sum()
            if self.take() != ")":
                raise FormulaError("bracket not closed")
            return value
        if t and t[0].isdigit():
            return Rational(_trim([Fraction(t)]))
        raise FormulaError("a number or the variable expected")


# --- writing ------------------------------------------------------------------------------------


def number(x: Fraction, places: int = 2) -> str:
    """12, 12.5 or 11.43: exact when the decimal is short, otherwise rounded to `places`."""
    exact = x.denominator == 1 or (10**4 % x.denominator == 0)
    v = float(x)
    if exact:
        text = f"{v:.4f}".rstrip("0").rstrip(".") if x.denominator != 1 else str(x.numerator)
    else:
        text = f"{v:.{places}f}" if abs(v) >= 0.1 else f"{v:.3g}"
        text = text.rstrip("0").rstrip(".") if "." in text and "e" not in text else text
    text = "0" if text in ("-0", "") else text
    whole, dot, part = text.partition(".")
    digits = whole.lstrip("-")
    if len(digits) > 4:
        whole = ("-" if whole.startswith("-") else "") + f"{int(digits):,}".replace(",", " ")
    return (whole + dot + part).replace("-", "−")


def is_rounded(x: Fraction) -> bool:
    return 10**4 % x.denominator != 0


def polynomial(p: Poly, variable: str = "P") -> str:
    parts: list[str] = []
    for i, c in enumerate(p):
        if c == 0:
            continue
        power = "" if i == 0 else variable + {1: "", 2: "²", 3: "³"}.get(i, f"^{i}")
        size = "" if abs(c) == 1 and i else number(abs(c), 4)
        sign = ("−" if c < 0 else "") if not parts else ("− " if c < 0 else "+ ")
        parts.append(f"{sign}{size}{power}")
    return " ".join(parts) or "0"


def formula(f: Rational, variable: str = "P") -> str:
    if len(f.den) == 1:
        return polynomial(f.num, variable)

    def bracket(p: Poly) -> str:
        text = polynomial(p, variable)
        return f"({text})" if sum(c != 0 for c in p) > 1 else text

    return f"{bracket(f.num)} / {bracket(f.den)}"
