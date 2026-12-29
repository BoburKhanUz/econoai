"""Searching by the name of an author (ADR-038).

«Karimova Dilnoza maqolalarini top» was searched as a subject: the databases answered with works of other
people whose name has one of the two words, or with anything at all (2026-12-29). The name is recognised by
rules, the databases are asked in their author field, and only works whose list of authors has this person are
shown.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import product

from app.connectors.service import MergedWork
from app.connectors.types import AuthorName
from app.connectors.uzbek import plain, to_cyrillic, to_latin
from app.search.query_builder import is_place

_TOKEN = re.compile(r"[^\W\d_](?:[\w'‘’ʻʼ`´-]*[\w'‘’ʻʼ`´])?")
_CASE = r"(?:ning|niki|ni|dan|ga|da)?"
_SURNAME = re.compile(rf"([a-z'-]{{3,}}(?:ov|ev|ova|eva|skiy|skaya)){_CASE}")
# Words that end like a surname.
_NOT_NAMES = {
    "saylov", "to'lov", "so'rov", "garov", "sinov", "tergov", "birov", "undov", "yasov", "ishlov", "tanlov",
    "o'lchov", "to'xtov", "qistov", "bezov",
}  # fmt: skip
_PATRONYMIC = re.compile(r".*(?:ovna|evna|ovich|evich)|qizi|o'g'li|ugli|kizi")
# What stands next to a surname and is not a first name.
_OTHER_WORDS = re.compile(
    r"(?:maqola|maoqla|ish|asar|kitob|ilmiy|tadqiqot|nashr|publikatsiya|dissertatsiya|manba|adabiyot|top|qidir|izla"
    r"|ber|haqida|bo'yicha|shu|bu|ular|uning|mana|menga|iltimos|barcha|hamma|muallif|olim|professor|dotsent|domla"
    r"|ustoz|akademik|degan|ismli|va|ham|yoz|chiq|nech|qaysi|kim|scopus|crossref|openalex|google|scholar|article"
    r"|paper|find|search|by|the|of|statya|najdi)\w*"
)
_ASKS = re.compile(
    r"\b(?:top(?:ib|ing|gin|sang|a)?|qidir\w*|izla\w*|find|search|naydi|najdi"
    r"|ma\w{0,2}q\w{0,3}la\w*|asar\w*|ishlar\w*|nashr\w*|publikatsiya\w*|dissertatsiya\w*|tadqiqot\w*)\b"
)
# «Daron Acemoglu maqolalari»: two capitalised words before the object. It may be a subject as well («Yashil
# Iqtisodiyot maqolalari»), so when no such author is found the search goes on by subject.
_CAPITALISED = re.compile(
    r"([^\W\d_a-zа-яўқғҳё][\w'‘’ʻʼ`-]+)\s+([^\W\d_a-zа-яўқғҳё][\w'‘’ʻʼ`-]+?)(?:ning)?\s+"
    r"(?:(?:ilmiy|barcha|hamma)\s+)*(?:maqola|ish(?:i|lar)|asar|tadqiqot|publikatsiya)"
)


def find_author(question: str) -> AuthorName | None:
    """The person whose works are asked for, or None. No model: a name is not to be guessed or corrected."""
    tokens = _TOKEN.findall(question)
    latin = [to_latin(t) for t in tokens]
    asks = bool(_ASKS.search(to_latin(question)))
    for i, word in enumerate(latin):
        m = _SURNAME.fullmatch(word)
        if m is None or m.group(1) in _NOT_NAMES or is_place([m.group(1)]):
            continue
        first = _first_name(tokens, latin, i)
        alone = len(tokens) <= 3 and first and all(_nameish(w) for w in latin)
        if asks or alone:
            return AuthorName(surname=_title(m.group(1)), first=first)
    if asks and (c := _CAPITALISED.search(question)) and not is_place([c.group(1), c.group(2)]):
        return AuthorName(surname=plain(c.group(2)), first=plain(c.group(1)), sure=False)
    return None


def _nameish(word: str) -> bool:
    return not _OTHER_WORDS.fullmatch(word)


def _title(name: str) -> str:
    return "-".join(p[:1].upper() + p[1:] for p in name.split("-"))


def _first_name(tokens: list[str], latin: list[str], i: int) -> str | None:
    """«Karimova Dilnoza» or «Dilnoza Karimova». A word written small counts only when the whole question
    is, or when it follows the surname: before it stands anything («soliqlar haqida karimova»)."""

    def name(j: int, small: bool) -> str | None:
        if not 0 <= j < len(tokens):
            return None
        word = re.sub(r"(?<=[a-z]{3})(?:ning|niki|ni|dan)$", "", latin[j])
        if len(word) < 3 or not _nameish(latin[j]) or _PATRONYMIC.fullmatch(word):
            return None
        if _SURNAME.fullmatch(word) and word not in _NOT_NAMES:
            return None
        return _title(word) if small or tokens[j][0].isupper() else None

    return name(i + 1, True) or name(i - 1, not any(t[0].isupper() for t in tokens[1:]))


# --- spellings --------------------------------------------------------------------------------------

_SPELLINGS = (
    (re.compile("oy?e(?=v)"), ("oye", "oe", "aye", "ae")),
    (re.compile("ay?e(?=v)"), ("aye", "ae")),
    (re.compile("(?<=[iu])ye(?=v)"), ("ye", "e")),
    (re.compile("o'"), ("o'", "u", "o")),
    (re.compile("g'"), ("g'", "g")),
    (re.compile("x"), ("x", "kh", "h")),
    (re.compile("(?<![sck])h"), ("h", "kh")),
    (re.compile("q"), ("q", "k")),
    (re.compile("j"), ("j", "dj", "zh")),
)


def spellings(name: str, most: int = 12) -> list[str]:
    """The ways a name is written in Latin letters: Nazarboyeva, Nazarboeva, Nazarbayeva, Nazarbaeva. First as
    asked and as romanised from Russian (Xo‘jayev — Khodjaev), then the mixtures."""
    word = to_latin(name)
    russian = word.replace("x", "kh").replace("o'", "o").replace("g'", "g").replace("q", "k")
    russian = re.sub("[oa]y?e(?=v)", "ae", re.sub("(?<![dz])j", "dj", russian))
    found = [word]
    for pattern, ways in _SPELLINGS:
        if pattern.search(word):
            found = [pattern.sub(w, f) for f, w in product(found, ways)]
    return [_title(f) for f in dict.fromkeys([word, russian, *found])][:most]


def cyrillic(name: str) -> list[str]:
    word = to_cyrillic(to_latin(name))
    return [_title(w) for w in dict.fromkeys([word, re.sub("(?<=[аоиу])е(?=в)", "е", word)])]


def _key(token: str) -> str:
    """The same for every spelling of a name; two different names rarely share it."""
    s = to_latin(token).replace("'", "")
    s = s.replace("sh", "ş").replace("ch", "ç").replace("zh", "j").replace("dj", "j").replace("kh", "h")
    s = s.replace("x", "h").replace("q", "k").replace("w", "v").replace("ye", "e").replace("iy", "i")
    return re.sub(r"(.)\1", r"\1", s.replace("o", "a"))


def match(person: AuthorName, author: str) -> str | None:
    """«full» — the surname and the first name; «initial» — «D. Karimova»; «surname» — another first name."""
    keys = [_key(t) for t in re.findall(r"[^\W\d_][\w'‘’ʻʼ`´]*", author)]
    if _key(person.surname) not in keys:
        return None
    if person.first is None:
        return "full"
    keys.remove(_key(person.surname))
    first = _key(person.first)
    if first in keys:
        return "full"
    return "initial" if keys and keys[0] == first[:1] else "surname"


@dataclass
class AuthorWorks:
    works: list[MergedWork] = field(default_factory=list)
    initials: int = 0  # how many of them are signed «D. Karimova»: perhaps somebody else
    others: dict[str, int] = field(default_factory=dict)  # the same surname: name -> number of works


def works_of(person: AuthorName, found: Iterable[MergedWork]) -> AuthorWorks:
    """Only the works of this person, the newest first; those signed with an initial come last."""
    full, initial = [], []
    others: dict[str, int] = {}
    names: dict[str, str] = {}  # one person written in capitals or in another order is one name
    for m in found:
        kinds = {a.name: match(person, a.name) for a in m.work.authors}
        if "full" in kinds.values():
            full.append(m)
        elif "initial" in kinds.values():
            initial.append(m)
        else:
            for name in (n for n, k in kinds.items() if k == "surname"):
                words = sorted(re.findall(r"[^\W\d_][\w'‘’ʻʼ`´]*", name), key=_key)
                same = names.setdefault(" ".join(map(_key, words)), name)
                others[same] = others.get(same, 0) + 1
    for group in (full, initial):
        group.sort(key=lambda m: -(m.work.year or 0))
    return AuthorWorks([*full, *initial], len(initial), others)


def years_text(years: list[int]) -> str:
    return f"{min(years)}-yil" if min(years) == max(years) else f"{min(years)}–{max(years)}-yillar"


def answer(person: AuthorName, found: AuthorWorks, shown: int, asked: str, down: str) -> str:
    """Written by the program: a small model took the works of namesakes for the works of the person."""
    if found.works:
        years = [m.work.year for m in found.works if m.work.year]
        text = f"«{person.full}» nomi bilan {len(found.works)} ta ish topildi"
        text += f" ({years_text(years)})." if years else "."
        if len(found.works) > shown:
            text += f" Quyida eng yangi {shown} tasi."
        if found.initials:
            text += (
                f"\n\nShundan {found.initials} tasida ism faqat bosh harf bilan yozilgan: "
                "bu boshqa odam bo‘lishi mumkin."
            )
        return text + "\n\nIsm-familiyasi bir xil olimlar bo‘lishi mumkin: ish mavzusiga qarab tekshiring."
    text = f"«{person.full}» ismli muallifning ishi topilmadi. Qidirilgan bazalar: {asked}."
    if down:
        text += f" Hozir javob bermagani: {down}."
    if found.others:
        top = sorted(found.others.items(), key=lambda kv: -kv[1])[:6]
        text += (
            "\n\nShu familiyali boshqa mualliflar bor: "
            + ", ".join(f"{n} ({k} ta ish)" for n, k in top)
            + "."
        )
    return text + (
        "\n\nBu uning maqolasi yo‘q degani emas: O‘zbekiston jurnallarining ko‘pi bu bazalarga kirmagan.\n\n"
        "- Ism yoki familiyani maqoladagidek yozib ko‘ring (masalan, inglizcha yoki kirillcha).\n"
        "- Maqola nomini yoki mavzusini bilsangiz, shuni yozing.\n"
        "- PDF fayli bo‘lsa, suhbatga yuklang: undan savol so‘rash mumkin."
    )
