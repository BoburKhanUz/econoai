"""Supply and demand problems in the chat (ADR-035).

The program finds the two formulas in the message, solves the market and writes the solution itself, so no
model touches a number and the answer comes at once. The model gets the message only when this module cannot
read it, and then the user is told that the arithmetic is the model's.
"""

import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from app.analysis import market as mk
from app.analysis.market_expr import (
    FormulaError,
    Rational,
    formula,
    inverse_linear,
    is_rounded,
    number,
    polynomial,
    read_formula,
)

MAX_PRICES = 6
AP = "[‘’'`ʻʼ]?"
_DEMAND_WORD = re.compile(r"\btalab|\bdemand|\bспрос|\bталаб", re.IGNORECASE)
_SUPPLY_WORD = re.compile(r"\btaklif|\bsupply|\bпредложени|\bтаклиф", re.IGNORECASE)
_DEMAND_SUB, _SUPPLY_SUB = {"d", "talab", "demand", "т"}, {"s", "taklif", "supply"}

# «Qd =», «Q_{s} =», «Qtalab(P) =», «D(P) =», «Pd =», «Q =», «P =»
_LHS = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:(?P<var>[QPqp])\s?_?\s?(?P<sub>talab|taklif|demand|supply|[dstDST](?![A-Za-z]))?|(?P<name>[DS]))"
    r"\s*(?:\(\s*[PQpq]\s*\))?\s*=(?!=)\s*"
)
_ANY_NUMBER = r"\d+(?:[ \u00a0]\d{3})*(?:\.\d+)?"
_UNIT = rf"(?:\s*(?:pul\s+birligi\w*|birlik\w*|so{AP}m\w*|sum\w*|ming\s+so{AP}m\w*|dollar\w*|\$|USD|UZS))?"
_SET = (
    rf"(?:qilib|etib|deb)\s+(?:belgila|o{AP}rnat|qo{AP}y|ol)\w*|belgila\w*|o{AP}rnat\w*|bo{AP}l(?:sa|ganda|gan)\w*|"
    rf"teng\w*|darajasi\w*"
)
_PRICE = re.compile(
    rf"\bnarx\w*(?P<gap>[^.;:!?\n\d]{{0,60}}?)(?P<n>{_ANY_NUMBER}(?:\s*(?:,|va|yoki)\s*{_ANY_NUMBER})*)(?!\s*(?:%|foiz)){_UNIT}(?P<end>[^.;!?\n]{{0,25}})",
    re.IGNORECASE,
)
_PRICE_AFTER = re.compile(rf"(?P<n>{_ANY_NUMBER}){_UNIT}\s+narx\w*(?:da|ga|ni)\b", re.IGNORECASE)
_PRICE_END = re.compile(rf"^\s*(?:ga|da|ni|dan)?\s*(?:{_SET})", re.IGNORECASE)
_CHANGE = re.compile(rf"osh|ko{AP}tar|ort(?!iqcha)|tush|kamay|pasay|arzon|qimmat", re.IGNORECASE)
_LEVY = r"(?P<{k}>soliq|aksiz|subsidiya|dotatsiya)"
_TAX = re.compile(
    rf"(?P<a>{_ANY_NUMBER})(?!\s*(?:%|foiz)){_UNIT}\s*(?:miqdor\w*\s+|lik\s+|dan\s+|hajm\w*\s+){{0,2}}{_LEVY.format(k='ka')}|"
    rf"{_LEVY.format(k='kb')}\w*(?:\s+(?:miqdori|stavkasi|summasi|bir\s+birlikka))?\s*(?:—|–|-|:|=|esa)?\s*"
    rf"(?P<b>{_ANY_NUMBER})(?!\s*(?:%|foiz))",
    re.IGNORECASE,
)
_ELASTICITY = re.compile(r"elastik", re.IGNORECASE)

_WHO = rf"(?:iste{AP}molchi|xaridor|firma|korxona|sotuvchi|ishlab\s+chiqaruvchi|fermer|uy\s+xo{AP}jali)"
# One buyer's or one firm's formula: the market's is a sum, which this module does not build.
_EACH = re.compile(
    rf"\bhar\s+bir(?:i(?:ning)?)?\s+(?:{_WHO}|talab|taklif)|\bbir\s+xil\s+{_WHO}|(?:\d|\bikki|\buch|\bto{AP}rt)\s*(?:ta\s+)?{_WHO}|"
    rf"\b[Qq]_?\{{?(?:[ds]_?)?\d\}}?\s*=|\b[Qq]_?\{{?[ds]_?\d",
    re.IGNORECASE,
)
# «Talab: 100 - 4P» without «Qd =»
_BARE = re.compile(
    r"\b(?P<word>talab|taklif)(?:\s+(?:funksiyasi|formulasi|tenglamasi))?\s*[:=—–-]?\s*"
    r"(?=[-+(\d][\d\s.,*·/^()+−–-]*[PpРр](?![A-Za-zА-Яа-я]))",
    re.IGNORECASE,
)
# Numbers that carry no task: list markers, question numbers, years, «1 dona».
_IDLE_NUMBER = re.compile(
    r"^\s*\d+\s*[.)]|\b\d+\s*-\s*(?:topshiriq|savol|masala|qism|variant|band|mashq|yil)\w*|\b\d+\s*(?:ta\s+)?(?:savol|topshiriq|formula|"
    r"dona|bal)\w*|№\s*\d+",
    re.IGNORECASE | re.MULTILINE,
)

# Parts of such problems this module does not compute: named in the answer, never passed over in silence.
_NOT_COMPUTED = [
    (re.compile(r"kvota", re.IGNORECASE), "kvota"),
    (re.compile(r"\bimport|\beksport|\bboj\b|\btarif|jahon\s+narx", re.IGNORECASE), "tashqi savdo"),
    (
        re.compile(
            rf"(?:iste{AP}molchi|ishlab\s+chiqaruvchi|sotuvchi|xaridor)\w*\s+(?:ortiqcha|yutu|rentas)\w*",
            re.IGNORECASE,
        ),
        "iste’molchi va ishlab chiqaruvchi yutug‘i",
    ),
    (
        re.compile(r"tushum|\bdaromad(?!lar)|umumiy\s+xarajat|\bfoyda(?!lan)", re.IGNORECASE),
        "tushum, xarajat yoki foyda",
    ),
    (re.compile(r"monopol|oligopol|raqobat", re.IGNORECASE), "bozor tuzilmasi"),
    (
        re.compile(
            rf"\b(?:talab|taklif)\w*(?:\s+[\w‘’'%]+){{0,6}}\s+(?:osh|ort|kamay|qisqar|ko{AP}pay|silji|o{AP}zgar)\w*(?:sa|ganda|gach)\b",
            re.IGNORECASE,
        ),
        "talab yoki taklifning o‘zgarishi (siljishi)",
    ),
    (
        re.compile(
            r"(?:\d\s*(?:%|foiz)\w*)[^.\n]{0,30}\b(?:soliq|QQS|narx)|\bQQS\b|(?:soliq|narx)\w*[^.\n\d]{0,30}\d+\s*(?:%|foiz)",
            re.IGNORECASE,
        ),
        "foizda berilgan soliq yoki narx o‘zgarishi",
    ),
]

_FORMULA_WORD = re.compile(r"funksiya|tenglama|formula", re.IGNORECASE)
_ASKS = re.compile(r"aniqla|hisobla|top(?:ing|ib|a)|yech|muvozanat|qancha", re.IGNORECASE)
# The task needs data or literature, not two formulas.
_ELSEWHERE = re.compile(
    r"jadval|fayl|regress|ekonometrik|statistik|maqola|adabiyot|hujjat|kitob|tuz(?:ib|ing)|misol\s+keltir",
    re.IGNORECASE,
)
_THEORY = re.compile(r"nima\s*(?:\?|degani|deb|$)|nazariy|tushuntir", re.IGNORECASE)

ASK_FORMULAS = (
    "Bu masalani dastur aniq hisoblab beradi, lekin xabarda talab va taklif formulalari yo‘q "
    "(ular nusxalashda tushib qolgan bo‘lishi mumkin).\n\n"
    "Ikkala formulani shu ko‘rinishda yozib yuboring, masala matnini takrorlash shart emas:\n\n"
    "- Qd = 100 - 4P\n- Qs = 10 + 5P\n\n"
    "Bu yerdagi sonlar faqat namuna: o‘zingizning masalangizdagi sonlarni yozing."
)
ASK_ONE = (
    "Xabarda faqat {have} formulasini topdim: {text}. Muvozanatni hisoblash uchun {miss} "
    "formulasi ham kerak.\n\n"
    "Uni shu ko‘rinishda yozib yuboring: {example} (sonlar namuna)."
)
_UNCHECKED = "shuning uchun hisobni AI o‘zi bajaradi va dastur uni tekshirmaydi."
UNREADABLE_NOTE = (
    f"Formulani dastur o‘qiy olmadi («{{text}}»), {_UNCHECKED} "
    "Aniq hisob uchun formulalarni «Qd = 100 - 4P» ko‘rinishida yozing."
)
TWO_NOTE = (
    f"Xabarda bitta chiziq uchun ikki xil formula bor («{{text}}»), {_UNCHECKED} "
    "Aniq hisob uchun har safar bitta talab va bitta taklif formulasini yozing."
)
MANY_NOTE = (
    f"Formula butun bozorniki emas, alohida xaridor yoki sotuvchilarniki, {_UNCHECKED} "
    "Aniq hisob uchun butun bozorning talab va taklif formulalarini yozing."
)


@dataclass
class Read:
    """What the program understood from the message."""

    demand: Rational | None = None
    supply: Rational | None = None
    inverse: dict[str, Rational] = field(
        default_factory=dict
    )  # price as a function of the quantity, as given
    prices: list[Fraction] = field(default_factory=list)
    levies: list[tuple[Fraction, bool]] = field(default_factory=list)  # amount per unit, is it a subsidy
    elasticity: bool = False
    missed: list[str] = field(default_factory=list)
    unreadable: str | None = None  # why the program leaves the arithmetic to the model

    @property
    def complete(self) -> bool:
        return self.demand is not None and self.supply is not None and self.unreadable is None


def clean(text: str) -> str:
    """One notation for the many ways a formula is typed: LaTeX, bullets, superscripts, long minus signs."""
    t = re.sub(r"\\(?:mathrm|text|mathit|operatorname)\s*\{([^{}]*)\}", r"\1", text)
    t = re.sub(r"\\d?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"((\1)/(\2))", t)
    t = t.replace("\\cdot", "*").replace("\\times", "*").replace("\\left", "").replace("\\right", "")
    t = re.sub(r"\\[()\[\],;! ]|\$|\\(?=\s)", " ", t)
    t = re.sub(r"_\{\s*(\w+)\s*\}", r"_\1", t)
    t = re.sub(r"\^\{\s*(-?\w+)\s*\}", r"^\1", t)
    t = t.replace("²", "^2").replace("³", "^3").replace("**", "")
    t = re.sub(r"[ᵈ]", "d", re.sub(r"[ˢ]", "s", t))
    t = re.sub(r"[−–—‐‑]", "-", t)
    t = re.sub(r"[×·⋅∙]", "*", t).replace("÷", "/").replace("\u00a0", " ")
    t = re.sub(r"(?m)^\s*(?:[*•▪-]|\d+[.)])\s+", "", t)
    t = re.sub(
        r"(?<=[\dРр)])\s*[Рр](?![а-яА-ЯёЁa-zA-Z])|(?<![а-яА-ЯёЁa-zA-Z])[Рр](?![а-яА-ЯёЁa-zA-Z])", "P", t
    )
    return re.sub(r"(?<=\d),(?=\d)", ".", t)


def _join_thousands(text: str) -> str:
    return re.sub(r"(?<![\d.])(\d{1,3})((?: \d{3})+)(?!\d)", lambda m: m[0].replace(" ", ""), text)


def _fraction(text: str) -> Fraction:
    return Fraction(re.sub(r"\s", "", text))


def _role(m: re.Match[str], before: str) -> str | None:
    if m["name"]:
        return "demand" if m["name"] == "D" else "supply"
    sub = (m["sub"] or "").lower()
    if sub in _DEMAND_SUB:
        return "demand"
    if sub in _SUPPLY_SUB:
        return "supply"
    last_d = max((w.start() for w in _DEMAND_WORD.finditer(before)), default=-1)
    last_s = max((w.start() for w in _SUPPLY_WORD.finditer(before)), default=-1)
    if last_d == last_s:
        return None
    return "demand" if last_d > last_s else "supply"


def read(message: str) -> Read:
    text = _join_thousands(clean(message))
    text = _BARE.sub(lambda m: f"{m['word']}: {'Qd' if m['word'].lower() == 'talab' else 'Qs'} = ", text)
    out = Read(elasticity=bool(_ELASTICITY.search(text)))
    found = list(_LHS.finditer(text))
    spans: list[tuple[int, int]] = []
    previous_end = 0
    for i, m in enumerate(found):
        line_end = text.find("\n", m.end())
        end = min(
            found[i + 1].start() if i + 1 < len(found) else len(text),
            line_end if line_end >= 0 else len(text),
        )
        body = text[m.end() : end]
        before, previous_end = text[previous_end : m.start()], m.end()
        if not re.match(r"\s*[-+(]?\s*[\dPQpq(]", body) or re.match(r"\s*[PQpq]\s*_?\s*\{?\s*[A-Za-z]", body):
            continue  # «P = ?», «Qd = Qs»
        variable = "Q" if (m["var"] or "").upper() == "P" else "P"
        words = re.search(r"[,;.]?\s+[A-Za-z‘’\'`ʻ]{2,}", body)
        shown = (m[0] + (body[: words.start()] if words else body)).strip().rstrip(".,; ")[:60]
        role = _role(m, before)
        try:
            f = read_formula(body, variable)
        except FormulaError:
            if role:
                out.unreadable = out.unreadable or UNREADABLE_NOTE.format(text=shown)
            continue
        spans.append((m.start(), end))
        if variable == "Q" and f.constant:  # «P = 15»: a given price
            if not m["sub"] and f.num:
                out.prices.append(f.num[0])
            continue
        if role is None or (f.constant and not m["sub"] and not m["name"]):
            continue
        if variable == "Q":
            try:
                direct = inverse_linear(f)
            except FormulaError:
                out.unreadable = out.unreadable or UNREADABLE_NOTE.format(text=shown)
                continue
            out.inverse[role] = f
            f = direct
        if getattr(out, role) is not None and getattr(out, role) != f:
            out.unreadable = out.unreadable or TWO_NOTE.format(text=shown)
            continue
        setattr(out, role, f)
    words = _without(text, spans)
    if (out.demand or out.supply) and _EACH.search(text):
        out.unreadable = MANY_NOTE
    _read_tasks(words, out)
    return out


def _without(text: str, spans: list[tuple[int, int]]) -> str:
    """The message without its formulas: their numbers are neither prices nor taxes."""
    parts, pos = [], 0
    for a, b in spans:
        parts.append(text[pos:a])
        rest = text[a:b]
        tail = re.search(r"[A-Za-zА-Яа-я‘’']{2,}.*$", rest[rest.index("=") + 1 :], re.DOTALL)
        parts.append(" . " + (tail[0] if tail else ""))
        pos = b
    return "".join(parts) + text[pos:]


def _read_tasks(words: str, out: Read) -> None:
    for m in _TAX.finditer(words):
        kind = (m["ka"] or m["kb"]).lower()
        levy = (_fraction(m["a"] or m["b"]), kind in ("subsidiya", "dotatsiya"))
        if levy[0] > 0 and levy not in out.levies:
            out.levies.append(levy)
    levied = _TAX.sub(" . ", words)
    unread, used = False, []
    for m in _PRICE.finditer(levied):
        end, gap = m["end"], m["gap"]
        fixed = _PRICE_END.match(end) or re.search(r"[-=]\s*$", gap)
        after = _CHANGE.search(levied, m.start("end"))  # in the whole text: a cut word reads as another one
        if fixed and not _CHANGE.search(gap) and not (after and after.start() < m.start("end") + 20):
            for n in re.findall(_ANY_NUMBER, m["n"]):
                _add(out.prices, _fraction(n))
            used.append(m.span("n"))
        else:
            unread = True
    for m in _PRICE_AFTER.finditer(levied):
        _add(out.prices, _fraction(m["n"]))
        used.append(m.span("n"))
        unread = False
    if unread and not out.prices:
        out.missed.append("narx haqidagi topshiriq")
    if re.search(r"soliq|aksiz|subsidiya|dotatsiya", words, re.IGNORECASE) and not out.levies:
        out.missed.append("soliq yoki subsidiya")
    out.missed += [label for rx, label in _NOT_COMPUTED if rx.search(words) and label not in out.missed]
    if not out.missed:  # a number nobody used belongs to a task that was not understood
        for a, b in used:
            levied = levied[:a] + " " * (b - a) + levied[b:]
        left = re.search(rf"{_ANY_NUMBER}\s*(?:%|foiz)?", _IDLE_NUMBER.sub(" ", levied))
        if left:
            out.missed.append(f"matndagi {left[0].strip()} soniga oid topshiriq")
    del out.prices[MAX_PRICES:]


def _add(items: list[Fraction], x: Fraction) -> None:
    if x not in items:
        items.append(x)


# --- routing --------------------------------------------------------------------------------------


@dataclass
class MarketTurn:
    read: Read
    ask: str | None = None  # the formulas are missing: this is said instead of an answer


def is_problem(message: str) -> bool:
    """A supply and demand exercise without its formulas (they often get lost when copied from Word)."""
    return bool(
        _DEMAND_WORD.search(message)
        and _SUPPLY_WORD.search(message)
        and _FORMULA_WORD.search(message)
        and _ASKS.search(message)
        and not _ELSEWHERE.search(message)
        and not _THEORY.search(message)
    )


def recognise(message: str, previous: dict[str, Any] | None = None) -> tuple[MarketTurn | None, str | None]:
    """What to do with a message: the solved market or a question back, and a note for the user when the model
    answers instead. `previous` is the stored data of the last answer when that was a market answer: its
    formulas serve «narx 8 bo‘lsa-chi?», its question gets the formulas that were asked for."""
    r = read(message)
    if previous and not r.unreadable:  # «narx 8 bo‘lsa-chi?», or the formulas that were asked for
        r = _continue(message, r, previous) or r
    if r.complete:
        try:
            mk.solve(r.demand, r.supply)
        except FormulaError:
            return None, None
        return MarketTurn(r), None
    talks = bool(_DEMAND_WORD.search(message) and _SUPPLY_WORD.search(message))
    if r.unreadable and (talks or r.demand or r.supply):
        return None, r.unreadable
    if (r.demand or r.supply) and talks and _ASKS.search(message):
        have, miss, example = (
            ("talab", "taklif", "Qs = 10 + 5P") if r.demand else ("taklif", "talab", "Qd = 100 - 4P")
        )
        side = "Qd" if r.demand else "Qs"
        text = f"{side} = {formula(r.demand or r.supply)}"
        return MarketTurn(r, ASK_ONE.format(have=have, miss=miss, text=text, example=example)), None
    if not (r.demand or r.supply) and is_problem(message):
        return MarketTurn(r, ASK_FORMULAS), None
    return None, None


def _continue(message: str, r: Read, previous: dict[str, Any]) -> Read | None:
    asked = previous.get("question") or ""
    if previous.get("status") == "ask" and (r.demand or r.supply):
        whole = read(f"{asked}\n{message}")
        return whole if whole.complete else None
    # A whole new exercise that lost its formulas must not be solved with the old ones.
    new = is_problem(message) or _ELSEWHERE.search(message) or _THEORY.search(message)
    follows = previous.get("status") == "solved" and not (r.demand or r.supply) and not new
    if follows and (r.prices or r.levies or r.elasticity):
        base = read(asked)
        if base.complete:
            r.demand, r.supply, r.inverse = base.demand, base.supply, base.inverse
            return r
    return None


# --- the answer -----------------------------------------------------------------------------------


def _eq(x: Fraction) -> str:
    return "≈" if is_rounded(x) else "="


def _put(f: Rational, x: Fraction) -> str:
    """«100 − 4 · 10» for a formula at a price; an empty string when it is not a plain one."""
    if not f.linear or f.constant:
        return ""
    a, b = f.coefficients()
    size = "" if abs(b) == 1 else f"{number(abs(b), 4)} · "
    if a == 0:
        return f"{'−' if b < 0 else ''}{size}{number(x)}"
    return f"{number(a, 4)} {'−' if b < 0 else '+'} {size}{number(x)}"


def _value(name: str, f: Rational, x: Fraction) -> str:
    q = f.at(x) or Fraction(0)
    steps = _put(f, x)
    return f"{name} = {steps} {_eq(q)} {number(q)}" if steps else f"{name} {_eq(q)} {number(q)}"


def _formulas(r: Read) -> list[str]:
    lines = ["**Berilgan**", ""]
    for role, label, q, p in (("demand", "Talab", "Qd", "Pd"), ("supply", "Taklif", "Qs", "Ps")):
        f = getattr(r, role)
        given = r.inverse.get(role)
        text = f"{q} = {formula(f)}"
        lines.append(
            f"- {label}: {p} = {formula(given, 'Q')}, bundan {text}" if given else f"- {label}: {text}"
        )
    return lines


def _equilibrium(r: Read, m: mk.Market) -> list[str]:
    lines = ["**Muvozanat**", ""]
    if m.same:
        return [*lines, "Talab va taklif formulalari bir xil, shuning uchun yagona muvozanat nuqtasi yo‘q."]
    lines.append(f"Muvozanatda talab taklifga teng: {formula(m.demand)} = {formula(m.supply)}")
    if m.demand.linear and m.supply.linear:
        (a, b), (c, d) = m.demand.coefficients(), m.supply.coefficients()
        if b == d:
            return [
                *lines,
                "",
                "Tenglamaning yechimi yo‘q: ikki chiziq parallel, muvozanat narxi mavjud emas.",
            ]
        left, right = d - b, a - c
        if left < 0:
            left, right = -left, -right
        p = right / left
        solved = "" if left == 1 else f"{polynomial((Fraction(0), left))} = {number(right, 4)}, ya’ni "
        lines.append(f"Bundan {solved}P {_eq(p)} {number(p)}")
    if not m.points:
        where = ", ".join(number(x) for x in m.outside)
        tail = f" Chiziqlar P = {where} da kesishadi, lekin narx yoki miqdor manfiy chiqadi." if where else ""
        return [*lines, "", f"Musbat narx va miqdorda muvozanat yo‘q.{tail}"]
    for pt in m.points:
        lines += [
            "",
            f"- **Muvozanat narxi:** P {_eq(pt.price)} {number(pt.price)}",
            f"- **Muvozanat miqdori:** Q {_eq(pt.quantity)} {number(pt.quantity)}",
        ]
        if not is_rounded(pt.price):
            lines.append(
                f"- Tekshirish: {_value('Qd', m.demand, pt.price)}; {_value('Qs', m.supply, pt.price)}"
            )
    if len(m.points) > 1:
        lines += ["", f"Formulalar {len(m.points)} ta nuqtada kesishadi, hammasi ko‘rsatildi."]
    if any(mk.unusual_slopes(m, pt.price) for pt in m.points):
        lines += [
            "",
            "Diqqat: odatda narx oshsa, talab kamayadi va taklif ko‘payadi. Bu formulalarda unday emas, "
            "talab va taklif almashib qolmaganini tekshiring.",
        ]
    return lines


def _price(m: mk.Market, at: mk.AtPrice) -> list[str]:
    p = number(at.price)
    lines = [f"**Narx {p} bo‘lsa**", ""]
    lines += [f"- {_value('Qd', m.demand, at.price)}", f"- {_value('Qs', m.supply, at.price)}"]
    if at.clipped:
        lines.append("- Miqdor manfiy bo‘lmaydi, shuning uchun manfiy chiqqani 0 deb olindi")
    lines.append("")
    more, less = max(at.demand, at.supply), min(at.demand, at.supply)
    if at.state == "balance":
        return [
            *lines,
            "Talab taklifga teng: bu muvozanat narxi, ortiqcha talab ham, ortiqcha taklif ham yo‘q.",
        ]
    name = "ortiqcha taklif" if at.state == "surplus" else "ortiqcha talab (tanqislik)"
    gap = f"{_eq(at.gap)} **{number(at.gap)}** birlik."
    lines.append(f"**Bozorda {name} yuzaga keladi:** {number(more)} − {number(less)} {gap}")
    if len(m.points) == 1:
        side = "yuqori" if at.price > m.points[0].price else "past"
        effect = (
            "sotuvchilar ko‘p taklif qiladi, xaridorlar esa kam oladi"
            if at.state == "surplus"
            else "xaridorlar ko‘p olmoqchi bo‘ladi, sotuvchilar esa kam taklif qiladi"
        )
        lines.append(
            f"Sababi: {p} muvozanat narxidan ({number(m.points[0].price)}) {side}, shuning uchun {effect}. "
            f"Amalda {number(less)} birlik sotiladi."
        )
    return lines


def _levy(m: mk.Market, t: mk.UnitTax) -> list[str]:
    name, budget = ("subsidiya", "Davlat xarajati") if t.subsidy else ("soliq", "Soliq tushumi")
    share = t.buyers_share * 100
    verb = "xaridorlarga tegadi" if t.subsidy else "xaridorlar zimmasiga tushadi"
    other = "sotuvchilarga" if t.subsidy else "sotuvchilar zimmasiga"
    sign = "+" if t.subsidy else "−"
    return [
        f"**Har bir birlikka {number(t.amount)} {name} bo‘lsa**",
        "",
        f"Sotuvchi xaridor to‘lagan P dan {number(t.amount)} birlik {'ko‘p' if t.subsidy else 'kam'} oladi: "
        f"{formula(m.demand)} = {_shifted(m.supply, t)}",
        "",
        f"- Xaridor to‘laydigan narx {_eq(t.buyers_pay)} {number(t.buyers_pay)}",
        f"- Sotuvchi oladigan narx {_eq(t.sellers_get)} {number(t.buyers_pay)} {sign} {number(t.amount)} "
        f"{_eq(t.sellers_get)} {number(t.sellers_get)}",
        f"- Sotiladigan miqdor {_eq(t.quantity)} {number(t.quantity)}",
        f"- {budget} = {number(t.amount)} · {number(t.quantity)} {_eq(t.budget)} {number(t.budget)}",
        f"- {name.capitalize()}ning {number(share)}% {verb}, {number(100 - share)}% {other}",
    ]


def _shifted(supply: Rational, t: mk.UnitTax) -> str:
    """The supply formula at the sellers' price: «10 + 5(P − 9)»."""
    a, b = supply.coefficients()
    price = f"(P {'+' if t.subsidy else '−'} {number(t.amount)})"
    size = "" if abs(b) == 1 else number(abs(b), 4)
    if a == 0:
        return f"{'−' if b < 0 else ''}{size}{price}"
    return f"{number(a, 4)} {'−' if b < 0 else '+'} {size}{price}" if b else number(a, 4)


def _elastic(m: mk.Market, prices: list[Fraction]) -> list[str]:
    lines = ["**Narx bo‘yicha elastiklik** (E = Q′ · P / Q)", ""]
    for p in prices:
        for label, name, f in (("Talab", "Ed", m.demand), ("Taklif", "Es", m.supply)):
            e = mk.elasticity(f, p)
            if e is None:
                lines.append(f"- P = {number(p)} da {label.lower()} elastikligi aniqlanmaydi: miqdor 0")
                continue
            size = abs(e)
            kind = "birlik elastik" if size == 1 else "elastik" if size > 1 else "noelastik"
            lines.append(f"- P = {number(p)} da {name} {_eq(e)} {number(e)}: {label.lower()} {kind}")
    return lines


def solve(turn: MarketTurn, question: str) -> tuple[str, dict[str, Any]]:
    """The answer in Markdown and what is stored next to it."""
    r = turn.read
    if turn.ask:
        return turn.ask, {"kind": "market", "status": "ask", "question": question}
    m = mk.solve(r.demand, r.supply)
    missed = list(r.missed)
    blocks = [_formulas(r), _equilibrium(r, m)]
    prices = [a for a in (mk.at_price(m, p) for p in r.prices) if a is not None]
    blocks += [_price(m, a) for a in prices]
    levies = []
    for amount, subsidy in r.levies:
        t = mk.unit_tax(m, amount, subsidy)
        if t is None:
            missed.append("subsidiya" if subsidy else "soliq")
        else:
            levies.append(t)
            blocks.append(_levy(m, t))
    if r.elasticity and (m.points or prices):
        at = [pt.price for pt in m.points]
        blocks.append(_elastic(m, at + [a.price for a in prices if a.price not in at]))
    if missed:
        blocks.append(
            [
                f"**Hisoblanmagan qismi:** {', '.join(dict.fromkeys(missed))}. Buni dastur hisoblamaydi. "
                "Shu qismini alohida savol qilib bering: AI tushuntiradi, lekin uning hisobini o‘zingiz "
                "tekshiring."
            ]
        )
    data = {
        "kind": "market",
        "status": "solved",
        "question": question if r.complete and read(question).complete else _restate(r),
        "demand": formula(r.demand),
        "supply": formula(r.supply),
        "equilibrium": [{"price": float(p.price), "quantity": float(p.quantity)} for p in m.points],
        "prices": [
            {
                "price": float(a.price),
                "demand": float(a.demand),
                "supply": float(a.supply),
                "gap": float(a.gap),
                "state": a.state,
            }
            for a in prices
        ],
        "levies": [
            {
                "amount": float(t.amount),
                "subsidy": t.subsidy,
                "quantity": float(t.quantity),
                "buyers_pay": float(t.buyers_pay),
                "sellers_get": float(t.sellers_get),
                "budget": float(t.budget),
            }
            for t in levies
        ],
        "curves": mk.chart_data(m, prices),
        "missed": missed,
    }
    return "\n\n".join("\n".join(b) for b in blocks), data


def _restate(r: Read) -> str:
    """The formulas alone, for the next question about the same market."""
    return f"Qd = {_exact(r.demand)}\nQs = {_exact(r.supply)}"


def _exact(f: Rational) -> str:
    def poly(p: tuple[Fraction, ...]) -> str:
        return (
            " + ".join(
                f"({c.numerator}/{c.denominator})*P^{i}" if i else f"({c.numerator}/{c.denominator})"
                for i, c in enumerate(p)
            )
            or "0"
        )

    return f"({poly(f.num)})/({poly(f.den)})"
