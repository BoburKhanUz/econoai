"""Practice problems for a class: the conditions are given numbers, the solution is computed (ADR-041).

A problem is a list of given values and a list of steps with formulas over them («(xarajat - somon) / hosil»).
Whoever wrote it, the bank of this program or a language model, the arithmetic is done here with fractions and
the solution is written from the computed values. A formula is read by the small parser below: numbers, names,
+ - * / ^ and brackets. Nothing is executed. Units are followed through the formulas, so «so‘m» plus «tonna»
or a price given in tonnes is found out as an error.
"""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from app.analysis.market_expr import FormulaError, is_rounded, number

MAX_POWER = 60
MAX_FORMULA = 300
# A result below zero makes sense only for these: a loss, a change, a difference.
_MAY_BE_NEGATIVE = re.compile(
    r"foyda|zarar|farq|o[‘’'`ʻ]?zgar|ta[’'‘`ʼ]?sir|rentabel|o[‘’'`ʻ]?sish|qoldiq|saldo|elastik|egiluvchan",
    re.I,
)


def show(x: Fraction) -> str:
    """Two decimals (an exact short decimal as it is) and a decimal comma, as in Uzbek textbooks."""
    if is_rounded(x) and abs(x) >= Fraction(1, 100):
        x = Fraction(round(x * 100), 100)
    return number(x).replace(".", ",")


# --- units ---------------------------------------------------------------------------------------

_SAME_UNIT = {
    "tonna": "t",
    "gektar": "ga",
    "sentner": "s",
    "ts": "s",
    "foiz": "%",
    "so'm": "so‘m",
    "som": "so‘m",
    "sum": "so‘m",
    "litr": "l",
}


@dataclass(frozen=True)
class Unit:
    """Powers of the basic units. `scaled`: a number took part («/ 10» turns quintals into tonnes), so the
    unit of the result cannot be told any more and is not compared."""

    powers: tuple[tuple[str, int], ...] = ()
    scaled: bool = False

    def times(self, o: "Unit", sign: int = 1) -> "Unit":
        c = Counter(dict(self.powers))
        for k, n in o.powers:
            c[k] += sign * n
        return Unit(tuple(sorted((k, n) for k, n in c.items() if n)), self.scaled or o.scaled)

    def same(self, o: "Unit") -> bool:
        return self.scaled or o.scaled or self.powers == o.powers

    def text(self) -> str:
        """«mln so'm/t»; empty when there is no unit."""

        def side(sign: int) -> str:
            return "·".join(k if n * sign == 1 else f"{k}^{n * sign}" for k, n in self.powers if n * sign > 0)

        return f"{side(1) or '1'}/{side(-1)}" if side(-1) else side(1)


def read_unit(text: str) -> Unit:
    """«mln so‘m/t», «kg/bosh», «ming so‘m», «%» (no dimension)."""
    clean = re.sub(r"[‘’`ʻʼ]", "'", text.lower()).strip(" .")
    out = Unit()
    for i, part in enumerate(clean.split("/")):
        for atom in re.split(r"[*·×]", part):
            words = [re.sub(r"[^\w'%]", "", w) for w in atom.split() if w not in ("1", "bir")]
            name = " ".join(_SAME_UNIT.get(w, w) for w in words if w)
            if name and name not in ("%", "marta", "koeffitsient", "koeffitsiyent"):
                out = out.times(Unit(((name, 1),)), -1 if i else 1)
    return out


# --- formulas ------------------------------------------------------------------------------------

Node = tuple  # ("num", Fraction) | ("name", str) | (op, left, right) | ("neg", node)
_TOKEN = re.compile(r"\s*(?:(\d+(?:[.,]\d+)?)|([A-Za-z_][A-Za-z_0-9]*)|(\*\*|[-+*/^()×·÷−:]))")
_OPS = {"×": "*", "·": "*", "÷": "/", ":": "/", "−": "-", "**": "^"}


def parse(text: str) -> Node:
    if len(text) > MAX_FORMULA:
        raise FormulaError("formula too long")
    toks: list[tuple[str, str]] = []
    pos, text = 0, text.rstrip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if m is None:
            raise FormulaError(f"unknown symbol {text[pos]!r}")
        num, name, op = m.groups()
        toks.append(("num", num) if num else ("name", name) if name else ("op", _OPS.get(op, op)))
        pos = m.end()
    node, rest = _sum(toks)
    if rest:
        raise FormulaError("extra symbols")
    return node


Tokens = list[tuple[str, str]]


def _sum(t: Tokens) -> tuple[Node, Tokens]:
    left, t = _product(t)
    while t and t[0] in (("op", "+"), ("op", "-")):
        op = t[0][1]
        right, t = _product(t[1:])
        left = (op, left, right)
    return left, t


def _product(t: Tokens) -> tuple[Node, Tokens]:
    left, t = _power(t)
    while t and t[0] in (("op", "*"), ("op", "/")):
        op = t[0][1]
        right, t = _power(t[1:])
        left = (op, left, right)
    return left, t


def _power(t: Tokens) -> tuple[Node, Tokens]:
    base, t = _atom(t)
    if t and t[0] == ("op", "^"):
        exponent, t = _atom(t[1:])
        return ("^", base, exponent), t
    return base, t


def _atom(t: Tokens) -> tuple[Node, Tokens]:
    if not t:
        raise FormulaError("unfinished formula")
    kind, text = t[0]
    if kind == "num":
        return ("num", Fraction(text.replace(",", "."))), t[1:]
    if kind == "name":
        return ("name", text), t[1:]
    if text == "-":
        node, rest = _atom(t[1:])
        return ("neg", node), rest
    if text == "(":
        node, rest = _sum(t[1:])
        if not rest or rest[0] != ("op", ")"):
            raise FormulaError("bracket not closed")
        return node, rest[1:]
    raise FormulaError("a number or a name expected")


def names_in(node: Node) -> set[str]:
    if node[0] == "name":
        return {node[1]}
    return set().union(*(names_in(n) for n in node[1:] if isinstance(n, tuple)), set())


def evaluate(node: Node, values: dict[str, Fraction]) -> Fraction:
    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "name":
        return values[node[1]]
    if kind == "neg":
        return -evaluate(node[1], values)
    a, b = evaluate(node[1], values), evaluate(node[2], values)
    if kind == "+":
        return a + b
    if kind == "-":
        return a - b
    if kind == "*":
        return a * b
    if kind == "/":
        if b == 0:
            raise FormulaError("division by zero")
        return a / b
    if b.denominator != 1 or abs(b) > MAX_POWER or (a == 0 and b < 0):
        raise FormulaError("only whole powers")
    return a ** int(b)


def unit_of(node: Node, units: dict[str, Unit]) -> Unit:
    """Raises FormulaError when values of different kinds are added."""
    kind = node[0]
    if kind == "num":
        return Unit(scaled=True)
    if kind == "name":
        return units[node[1]]
    if kind == "neg":
        return unit_of(node[1], units)
    a, b = unit_of(node[1], units), unit_of(node[2], units)
    if kind in ("+", "-"):
        if not a.same(b):
            raise FormulaError("units differ")
        return b if a.scaled else a
    if kind == "^":
        return Unit(scaled=True)
    return a.times(b, 1 if kind == "*" else -1)


_RANK = {"+": 1, "-": 1, "*": 2, "/": 2, "neg": 3, "^": 4}
_SIGN = {"+": " + ", "-": " − ", "*": " × ", "/": " / "}


def write(node: Node, name: Callable[[str], str]) -> str:
    """The formula with every name replaced: by its words or by its number."""
    kind = node[0]
    if kind == "num":
        return show(node[1])
    if kind == "name":
        return name(node[1])
    if kind == "neg":
        return "−" + _inner(node[1], 3, name)
    if kind == "^":
        return f"{_inner(node[1], 5, name)}^{_inner(node[2], 5, name)}"
    left = _inner(node[1], _RANK[kind], name)
    right = _inner(node[2], _RANK[kind] + (kind in "-/"), name)
    return left + _SIGN[kind] + right


def _inner(node: Node, rank: int, name: Callable[[str], str]) -> str:
    text = write(node, name)
    negative = node[0] == "name" and text.startswith("−")
    return f"({text})" if _RANK.get(node[0], 9) < rank or negative else text


# --- the problem ---------------------------------------------------------------------------------


@dataclass
class Given:
    key: str
    name: str
    value: Fraction
    unit: str = ""


@dataclass
class Step:
    key: str
    name: str
    formula: str
    unit: str = ""
    asked: bool = False  # an answer of the problem, not only a step on the way


@dataclass
class Problem:
    title: str
    situation: str
    given: list[Given]
    steps: list[Step]
    kind: str = ""  # which problem of the bank
    questions: list[str] = field(default_factory=list)  # absent: made from the asked steps
    conclusion: Callable[[dict[str, Fraction]], str] | str = ""
    source: str = ""  # official figure the conditions are close to


@dataclass
class Solved:
    problem: Problem
    values: dict[str, Fraction]
    nodes: dict[str, Node]


class ProblemError(ValueError):
    """What is wrong with the problem, in Uzbek: also told to the model that wrote it."""


_LABEL = re.compile(r"\s*(?:marta|barobar|aylanish|koeffitsi[ey]+nt)\s*", re.I)


def _shares(unit: Unit, units: dict[str, Unit]) -> bool:
    known = {k for u in units.values() for k, _ in u.powers}
    return any(k in known for k, _ in unit.powers)


def solve(p: Problem) -> Solved:
    values: dict[str, Fraction] = {}
    units: dict[str, Unit] = {}
    names: dict[str, str] = {}
    nodes: dict[str, Node] = {}
    for g in p.given:
        if g.key in values:
            raise ProblemError(f"«{g.key}» belgisi ikki marta berilgan")
        if g.value == 0 or (g.value < 0 and not _MAY_BE_NEGATIVE.search(g.name)):
            raise ProblemError(f"«{g.name}» musbat son bo‘lishi kerak")
        values[g.key], units[g.key], names[g.key] = g.value, read_unit(g.unit), g.name
    for s in p.steps:
        if s.key in values:
            raise ProblemError(f"«{s.key}» belgisi ikki marta berilgan")
        try:
            node = parse(s.formula)
            unknown = names_in(node) - set(values)
            if unknown:
                raise ProblemError(
                    f"«{s.name}» formulasida berilmagan belgi bor: {', '.join(sorted(unknown))}"
                )
            if not names_in(node):
                raise ProblemError(f"«{s.name}» formulasida berilgan qiymatlar ishlatilmagan")
            value = evaluate(node, values)
        except FormulaError as e:
            raise ProblemError(f"«{s.name}» formulasi o‘qilmadi yoki hisoblanmadi: {s.formula}") from e
        try:
            derived = unit_of(node, units)
        except FormulaError as e:
            raise ProblemError(
                f"«{s.name}» formulasida turli birlikdagi qiymatlar qo‘shilgan yoki ayrilgan: {s.formula}"
            ) from e
        unit = read_unit(s.unit)
        if not derived.powers and not derived.scaled and unit.powers and not _shares(unit, units):
            # A ratio with a word of its own («bar», «aylanish»): a label, not a wrong unit of the problem.
            unit = Unit()
            s.unit = s.unit if _LABEL.fullmatch(s.unit) else ""
        if not derived.same(unit):
            raise ProblemError(
                f"«{s.name}» formulasi natijasi «{s.unit}» birligiga mos emas: {s.formula}. "
                f"Formuladan chiqadigan birlik: {derived.text() or 'birliksiz, bo‘sh qoldiring'}"
            )
        if value < 0 and not _MAY_BE_NEGATIVE.search(s.name):
            raise ProblemError(f"«{s.name}» manfiy chiqdi, berilgan qiymatlarni o‘zgartiring")
        values[s.key], units[s.key], names[s.key], nodes[s.key] = value, unit, s.name, node
    if not p.steps:
        raise ProblemError("yechim bosqichlari yo‘q")
    return Solved(p, values, nodes)


def unused(p: Problem) -> list[Given]:
    used = set().union(*(names_in(parse(s.formula)) for s in p.steps), set())
    return [g for g in p.given if g.key not in used]


# --- writing -------------------------------------------------------------------------------------


def _lower(name: str) -> str:
    return name[:1].lower() + name[1:] if len(name) > 1 and not name[1].isupper() else name


def _with_unit(x: Fraction, unit: str) -> str:
    return f"{show(x)}{'' if unit == '%' else ' '}{unit}".strip() if unit else show(x)


def conditions(s: Solved, n: int) -> str:
    p = s.problem
    lines = [
        f"### {n}-masala. {p.title}",
        "",
        p.situation,
        "",
        "| Ko‘rsatkich | Birlik | Qiymat |",
        "|---|---|---:|",
    ]
    lines += [f"| {g.name} | {g.unit or '—'} | {show(g.value)} |" for g in p.given]
    asked = p.questions or [x.name for x in p.steps if x.asked] or [p.steps[-1].name]
    lines += ["", "**Topish kerak:**", *(f"{i}. {q}" for i, q in enumerate(asked, 1))]
    return "\n".join(lines)


def solution(s: Solved, n: int) -> str:
    p = s.problem
    names = {x.key: x.name for x in [*p.given, *p.steps]}
    lines = [f"### {n}-masala yechimi", ""]
    for i, st in enumerate(p.steps, 1):
        node, value = s.nodes[st.key], s.values[st.key]
        words = write(node, lambda k: _lower(names[k]))
        numbers = write(node, lambda k: show(s.values[k]))
        rounded = is_rounded(value) or any(is_rounded(s.values[k]) for k in names_in(node))
        eq = "≈" if rounded else "="
        result = _with_unit(value, st.unit)
        lines.append(f"{i}. **{st.name}** = {words} = {numbers} {eq} **{result}**")
    text = p.conclusion(s.values) if callable(p.conclusion) else p.conclusion
    if text:
        lines += ["", f"**Xulosa.** {text}"]
    return "\n".join(lines)


def public(s: Solved) -> dict[str, Any]:
    p = s.problem
    return {
        "title": p.title,
        "kind": p.kind or None,
        "given": [{"name": g.name, "value": float(g.value), "unit": g.unit} for g in p.given],
        "results": [
            {"name": x.name, "value": float(s.values[x.key]), "unit": x.unit, "formula": x.formula}
            for x in p.steps
        ],
    }
