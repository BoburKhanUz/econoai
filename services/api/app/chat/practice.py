"""Practice problems for a class in the chat (ADR-041).

«Mahsulot tannarxi mavzusida 3 ta masala kerak»: for the topics of `practice_bank` the program makes the
problems itself, no model is asked. For any other topic the model writes the situation, the given values and
the formulas as JSON; the program checks them (known names, units, sensible results) and solves the problem.
A problem that does not pass after a few tries is left out and the user is told so.
"""

import json
import random
import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from app.analysis import practice as pr
from app.analysis import practice_bank as bank
from app.connectors.uzbek import to_latin
from app.llm.types import Message

DEFAULT_COUNT, MAX_COUNT = 3, 6
TRIES = 3  # per problem written by the model
MAX_TOKENS = 1400

_COUNTS = {"bitta": 1, "ikkita": 2, "uchta": 3, "to'rtta": 4, "beshta": 5, "oltita": 6}
_COUNT = re.compile(rf"\b(?:(\d{{1,2}})\s*(?:ta|dona)\b|({'|'.join(_COUNTS)})\b)")
_NOUN = r"(?:misol|masala|mashq|topshiriq)(?:lar)?(?:ni|i|ini)?"
_VERB = (
    r"(?:kerak|zarur|lozim|tuz\w*|ber(?:ing|gin|ib|sang)?|yoz\w*|tayyorla\w*|keltir\w*|ishlab\s+chiq\w*|"
    r"o'ylab\s+top\w*|yarat\w*|top(?:ib|ing)?)"
)
_ASK = re.compile(rf"\b{_NOUN}\b(?:\s+[\w'-]+){{0,3}}\s+{_VERB}(?:\s|$)")
_CLASS = re.compile(
    r"\b(?:amal[iy]+y?\s+mash|mashg'?ulot|seminar|dars\w*\s+uchun|talaba|o'quvchi|nazorat\s+ish)"
)
# «inflyatsiya masalasi», «shu masalani yech», «maqolalardan misol», «kitobdagi masala»
_OTHER = re.compile(
    r"\byech|\bhisobla|\bmaqola|\badabiyot|\bmanba|\btadqiqot|\bhujjat|\bkitob|\bfayl|\bpdf|"
    r"\byuklagan|\bkod\b|\btushuntir|"
    r"\bmasalasi\b|\bmasalaning\b"
)
_TOPIC_WORDS = {
    "tannarx": re.compile(r"\btannarx"),
    "zararsizlik": re.compile(r"\bzararsizlik|\bbreak[- ]?even"),
    "rentabellik": re.compile(r"\brentabel"),
    # the elasticity of demand; that of supply alone is written by the model
    "elastiklik": re.compile(r"^(?!(?!.*\btalab).*\btaklif).*\b(?:elastik|egiluvchan)"),
    "foyda_soligi": re.compile(r"\bfoyda(?:dan)?\s+(?:olinadigan\s+)?soli[gq]"),
    "aylanma": re.compile(r"\b(?:aylanma|oborot)\s+(?:mablag|kapital|aktiv|fond)"),
}
# These two are about an enterprise of any sector but a bank: its tax rate and its capital are different.
_ANY_SECTOR = {"foyda_soligi", "aylanma"}
_BANK = re.compile(r"\bbank")
# The other problems of the bank are about farms and food markets.
_FARM = re.compile(r"qishloq\s+xo'jali|\bfermer|\bdehqon|\bagro|\bpaxta|\bbug'doy|\bchorva|\bsut\b|\bekin")
_OTHER_SECTOR = re.compile(
    r"\bsanoat|\bto'qimachi|\btikuv|\bzavod|\bfabrika|\bqurilish|\bbank|\btransport|\bsavdo|\bturizm|"
    r"\bxizmat|"
    r"\bavtomobil|\bnon\b|\bmebel|\brestoran|\bmehmonxona|\benerget"
)
_MORE = re.compile(
    rf"\b(?:yana|boshqa)\b(?:\s+(?:\d{{1,2}}\s*ta|{'|'.join(_COUNTS)}))?(?:\s+{_NOUN})?(?:\s+{_VERB})?"
)
_PLAIN = re.compile(r"[^\w\s'-]")


@dataclass
class PracticeTurn:
    question: str
    count: int = DEFAULT_COUNT
    topic: str | None = None  # of the bank; None: the model writes the problems
    used: list[str] = field(default_factory=list)  # kinds and titles already given in this conversation
    left: list[str] = field(default_factory=list)  # other topics of the bank in the same message


def _latin(text: str) -> str:
    return " ".join(_PLAIN.sub(" ", to_latin(text)).split())


def _count(text: str, default: int = DEFAULT_COUNT) -> int:
    m = _COUNT.search(text)
    if m is None:
        return default
    return max(1, min(int(m[1]) if m[1] else _COUNTS[m[2]], MAX_COUNT))


def recognise(question: str, previous: dict[str, Any] | None = None) -> PracticeTurn | None:
    text = _latin(question)
    if previous and _MORE.fullmatch(text):
        return PracticeTurn(
            question=previous.get("question") or question,
            count=_count(text),
            topic=previous.get("topic"),
            used=list(previous.get("used") or []),
        )
    if not _ASK.search(text) or _OTHER.search(text):
        return None
    # «inflyatsiyaga misol keltir» asks for an illustration, not for exercises
    if not _CLASS.search(text) and not (
        re.search(r"\b(?:masala|mashq|topshiriq)", text) and _COUNT.search(text)
    ):
        return None
    topics = [k for k, rx in _TOPIC_WORDS.items() if rx.search(text)]
    topic = topics[0] if topics else None
    if topic in _ANY_SECTOR:
        topic = None if _BANK.search(text) else topic
    elif topic and _OTHER_SECTOR.search(text) and not _FARM.search(text):
        topic = None
    return PracticeTurn(question, _count(text), topic, left=topics[1:] if topic else [])


# --- written by the model ------------------------------------------------------------------------

SYSTEM = """Siz iqtisodiyot fanidan amaliy mashg‘ulot uchun hisobli masala tuzasiz. Faqat JSON qaytaring.

Maydonlar:
- "title": masala nomi, qisqa.
- "situation": vaziyat, 1–3 gap, O‘zbekiston sharoitida. Bu yerda RAQAM YOZMANG: raqamlar "given" da.
- "given": 3–8 ta berilgan qiymat: {"key": lotincha qisqa belgi, "name": to‘liq nomi, "value": son,
  "unit": birligi}.
- "steps": 3–6 ta yechim bosqichi, tartib bilan: {"key", "name", "formula", "unit", "asked"}.
  "formula" da faqat oldin berilgan "key" lar, sonlar va + - * / ^ ( ) bo‘ladi. Natijani hisoblamang: uni
  dastur hisoblaydi. "asked": true — talabadan so‘raladigan javob.
- "conclusion": natija nimani anglatishi, 1 gap, raqamsiz.

Qoidalar:
1. Masala aynan so‘ralgan mavzuda bo‘lsin, formulalar darslikdagi ta’rifga mos bo‘lsin.
2. Har bir "given" formulalarda ishlatilsin.
3. Birliklar mos bo‘lsin: pul birligi hamma joyda bir xil (masalan, hammasi mln so‘m), qo‘shiladigan qiymatlar
   bir xil birlikda. Birligi yo‘q qiymatda (koeffitsient, elastiklik) "unit" bo‘sh: "".
   Foizni ulushga aylantirish uchun 100 ga bo‘ling.
4. Qiymatlar hayotga yaqin va musbat bo‘lsin.
5. O‘zbek tilida, lotin yozuvida, sodda va xatosiz yozing."""

EXAMPLE_ASK = "Mavzu: mehnat unumdorligi."
EXAMPLE = {
    "title": "Tikuv sexida mehnat unumdorligining o‘sishi",
    "situation": "Namangandagi tikuv sexi yangi dastgohlar o‘rnatdi. Oylik mahsulot hajmi ham, "
    "ishchilar soni ham "
    "o‘zgardi.",
    "given": [
        {"key": "q0", "name": "Oylik mahsulot, oldin", "value": 960, "unit": "mln so‘m"},
        {"key": "q1", "name": "Oylik mahsulot, keyin", "value": 1260, "unit": "mln so‘m"},
        {"key": "n0", "name": "Ishchilar soni, oldin", "value": 80, "unit": "kishi"},
        {"key": "n1", "name": "Ishchilar soni, keyin", "value": 84, "unit": "kishi"},
    ],
    "steps": [
        {
            "key": "w0",
            "name": "Mehnat unumdorligi, oldin",
            "formula": "q0 / n0",
            "unit": "mln so‘m/kishi",
            "asked": True,
        },
        {
            "key": "w1",
            "name": "Mehnat unumdorligi, keyin",
            "formula": "q1 / n1",
            "unit": "mln so‘m/kishi",
            "asked": True,
        },
        {
            "key": "osish",
            "name": "Unumdorlikning o‘sishi",
            "formula": "(w1 - w0) / w0 * 100",
            "unit": "%",
            "asked": True,
        },
    ],
    "conclusion": "Mahsulot hajmi ishchilar sonidan tezroq o‘sgani uchun har bir ishchiga to‘g‘ri "
    "keladigan mahsulot "
    "ko‘paygan.",
}


# One after another, so that the second problem is not the first one with another title.
ANGLES = (
    "mavzuning asosiy ko‘rsatkichini hisoblash",
    "ikki korxona, ikki yil yoki ikki variantni solishtirish",
    "bitta omil (narx, stavka, hajm) foizga o‘zgarganda natija qanday o‘zgarishini topish",
    "teskari masala: ko‘zlangan natijaga erishish uchun zarur qiymatni topish",
    "bir nechta mahsulot yoki hudud bo‘yicha jami va o‘rtacha ko‘rsatkichni topish",
    "omillarning natijaga ta’sirini alohida hisoblash",
)


def messages(
    turn: PracticeTurn, n: int, titles: list[str], wrong: tuple[str, str] | None = None
) -> list[Message]:
    ask = f"So‘rov: {turn.question}\n\nShu so‘rovdagi mavzu bo‘yicha BITTA masala tuzing ({n}-masala)."
    ask += f" Hisob turi: {ANGLES[(len(turn.used) + n - 1) % len(ANGLES)]}."
    if titles:
        ask += " Bular bor, boshqa vaziyat va boshqa sonlar tanlang: " + "; ".join(titles) + "."
    out = [
        Message("system", SYSTEM),
        Message("user", EXAMPLE_ASK),
        Message("assistant", json.dumps(EXAMPLE, ensure_ascii=False)),
        Message("user", ask),
    ]
    if wrong:
        out += [
            Message("assistant", wrong[0]),
            Message("user", f"Dastur xato topdi: {wrong[1]}. Tuzatib, butun JSON ni qaytadan yozing."),
        ]
    return out


_APOSTROPHE = re.compile(r"[‘’'`ʻʼ]")
_KEY = re.compile(r"[A-Za-z_][A-Za-z_0-9]*\Z")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_YEAR = re.compile(r"\b(?:19|20)\d\d(?=\s*-?\s*yil)")


def _text(d: dict[str, Any], key: str, limit: int = 160) -> str:
    v = d.get(key)
    if not isinstance(v, str) or not v.strip():
        raise pr.ProblemError(f"«{key}» maydoni yo‘q")
    return " ".join(v.replace("|", "/").split())[:limit]


# What the model writes for "no unit" (an elasticity, a coefficient)
_NO_UNIT = re.compile(r"\W*(?:birlik|o.?lchov)?\s*(?:siz|yo.?q|none|null)?\W*", re.IGNORECASE)


def _unit(d: dict[str, Any]) -> str:
    v = d.get("unit")
    if not isinstance(v, str) or (_NO_UNIT.fullmatch(v) and "%" not in v):
        return ""
    return " ".join(v.replace("|", "/").split())[:40]


def _rows(data: dict[str, Any], key: str, low: int, high: int) -> list[dict[str, Any]]:
    rows = data.get(key)
    if (
        not isinstance(rows, list)
        or not all(isinstance(x, dict) for x in rows)
        or not low <= len(rows) <= high
    ):
        raise pr.ProblemError(f"«{key}» {low}–{high} ta yozuvdan iborat bo‘lsin")
    # «o‘sish» as a symbol: the apostrophe goes in the symbol and in the formulas alike
    rows = [
        {
            k: _APOSTROPHE.sub("", v) if k in ("key", "formula") and isinstance(v, str) else v
            for k, v in x.items()
        }
        for x in rows
    ]
    for x in rows:
        if not isinstance(x.get("key"), str) or not _KEY.match(x["key"]):
            raise pr.ProblemError(f"«{key}» da belgi (key) lotin harflari bilan yozilsin: {x.get('key')!r}")
    return rows


def _value(d: dict[str, Any]) -> Fraction:
    v = d.get("value")
    if isinstance(v, str):
        v = v.replace(" ", "").replace(",", ".")
    try:
        if isinstance(v, bool):
            raise ValueError
        return Fraction(str(v))
    except (ValueError, ZeroDivisionError) as e:
        raise pr.ProblemError(f"«{d.get('name')}» qiymati son emas") from e


def _shape(s: pr.Solved) -> list[str]:
    return [pr.write(n, lambda _: "x") for n in s.nodes.values()]


def _repeats(s: pr.Solved, before: list[pr.Solved]) -> str | None:
    values = {g.value for g in s.problem.given}
    for i, old in enumerate(before, 1):
        if len(values & {g.value for g in old.problem.given}) * 2 > len(values):
            return f"berilgan sonlar {i}-masaladagi bilan bir xil, boshqa vaziyat va boshqa sonlar kerak"
        if _shape(s) == _shape(old):
            return f"yechim {i}-masaladagi bilan bir xil, boshqa hisob turi kerak"
    return None


def read(raw: str, before: list[pr.Solved] | None = None) -> pr.Solved:
    """The model's JSON as a checked and solved problem; ProblemError says what is wrong."""
    start, end = raw.find("{"), raw.rfind("}")
    try:
        data = json.loads(raw[start : end + 1]) if 0 <= start < end else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise pr.ProblemError("javob to‘g‘ri JSON emas")
    given = [pr.Given(x["key"], _text(x, "name"), _value(x), _unit(x)) for x in _rows(data, "given", 2, 12)]
    steps = [
        pr.Step(x["key"], _text(x, "name"), _text(x, "formula", 300), _unit(x), x.get("asked") is True)
        for x in _rows(data, "steps", 2, 10)
    ]
    problem = pr.Problem(_text(data, "title"), _text(data, "situation", 900), given, steps)
    solved = pr.solve(problem)
    if left := pr.unused(problem):  # a value nobody needs only confuses the reader
        given = [g for g in given if g not in left]
        if len(given) < 2:
            raise pr.ProblemError(f"«{left[0].name}» berilgan, lekin yechimda ishlatilmagan")
        problem.given = given
        solved = pr.solve(problem)
    if repeated := _repeats(solved, before or []):
        raise pr.ProblemError(repeated)
    known = {g.value for g in given}
    for m in _NUMBER.findall(_YEAR.sub("", problem.situation)):
        if Fraction(m.replace(",", ".")) not in known:
            raise pr.ProblemError(f"vaziyat matnida {m} soni bor, u «given» ga yozilsin")
    conclusion = data.get("conclusion")
    if isinstance(conclusion, str) and not _NUMBER.search(conclusion):
        problem.conclusion = " ".join(conclusion.split())[:500]
    return solved


# --- the answer ----------------------------------------------------------------------------------

BANK_NOTE = (
    "Raqamlar o‘quv uchun **shartli**, aniq xo‘jalik hisoboti emas. Yechimni dastur hisoblagan. "
    "Formulada oldingi "
    "bosqich natijasi yaxlitlanmagan holda ishlatiladi."
)
MODEL_NOTE = (
    "Vaziyat va formulalarni AI yozgan. Dastur faqat arifmetika va birliklarni tekshirgan, **formula mavzuga "
    "to‘g‘ri kelishini tekshirmagan**: AI bunda xato qilishi mumkin, darsdan oldin ko‘rib chiqing. Raqamlar "
    "o‘quv uchun shartli."
)


HANDOUT_NOTE = "Shartlarni talabalarga tarqatsangiz, shu joydan pastini olib tashlang."


def bank_problems(turn: PracticeTurn, r: random.Random | None = None) -> list[pr.Solved]:
    assert turn.topic is not None
    return [pr.solve(p) for p in bank.make(turn.topic, turn.count, r or random.Random(), turn.used)]  # noqa: S311


def heading(turn: PracticeTurn, count: int) -> str:
    """The first lines of the answer."""
    if turn.topic:
        name = bank.TOPICS[turn.topic][0]
        left = ", ".join(f"«{bank.TOPICS[k][0]}»" for k in turn.left)
        note = f"Bir javobda bitta mavzu beriladi: {left} bo‘yicha alohida so‘rang.\n\n" if left else ""
        return f"«{name}» mavzusida {count} ta masala. {BANK_NOTE}\n\n{note}"
    return f"{MODEL_NOTE}\n\n"


def solutions(solved: list[pr.Solved]) -> str:
    parts = ["## Yechimlar", HANDOUT_NOTE, *(pr.solution(s, i) for i, s in enumerate(solved, 1))]
    sources = list(dict.fromkeys(s.problem.source for s in solved if s.problem.source))
    for name, known in (
        ("Solishtirish uchun rasmiy ko‘rsatkichlar", bank.OFFICIAL),
        ("Huquqiy asos", bank.LAWS),
    ):
        lines = "\n".join(f"- {known[k].line()}" for k in sources if k in known)
        if lines:
            parts.append(f"**{name}**\n\n{lines}")
    return "\n\n".join(parts)


def missing(asked: int, made: int) -> str:
    if made:
        return (
            f"{asked} ta so‘ralgan edi, {made} tasi tuzildi: qolganini AI tekshiruvdan o‘tadigan "
            "qilib yoza olmadi. "
            "«Yana» deb yozsangiz, davom ettiraman."
        )
    return (
        "Bu mavzuda AI tekshiruvdan o‘tadigan masala tuza olmadi, shuning uchun xato masala "
        "ko‘rsatilmadi. Mavzuni "
        "aniqroq yozing, masalan: «Mehnat unumdorligi mavzusida 2 ta masala tuz»."
    )


def data(turn: PracticeTurn, solved: list[pr.Solved]) -> dict[str, Any]:
    return {
        "kind": "practice",
        "by": "program" if turn.topic else "ai",
        "topic": turn.topic,
        "question": turn.question,
        "asked": turn.count,
        "problems": [pr.public(s) for s in solved],
        "used": turn.used + [s.problem.kind or s.problem.title for s in solved],
    }
