"""Uzbek in two scripts: local databases hold titles in Latin and Cyrillic, with several apostrophes."""

import re

APOSTROPHES = "ʻʼ‘’`´′"
_FIX = str.maketrans(dict.fromkeys(APOSTROPHES, "'"))
_LATIN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
    "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ы": "i", "ь": "",
    "э": "e", "ю": "yu", "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}  # fmt: skip
_CYRILLIC = {
    "ya": "я", "yo": "ё", "yu": "ю", "ye": "е", "ch": "ч", "sh": "ш", "ts": "ц", "o'": "ў", "g'": "ғ",
    "a": "а", "b": "б", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж", "k": "к",
    "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у",
    "v": "в", "x": "х", "y": "й", "z": "з", "'": "ъ",
}  # fmt: skip
_PAIRS = re.compile("ya|yo(?!')|yu|ye|ch|sh|ts|o'|g'|[a-z']")
ROOT = 6  # letters of a word that identify it whatever its ending: «investitsiyalarni» and «investitsiya»


def plain(text: str) -> str:
    return text.translate(_FIX)


def to_latin(text: str) -> str:
    return "".join(_LATIN.get(ch, ch) for ch in plain(text).lower())


def to_cyrillic(text: str) -> str:
    """For searching only: «iqtisodiy o‘sish» → «иқтисодий ўсиш»."""
    s = re.sub(r"\be", "э", plain(text).lower())
    return _PAIRS.sub(lambda m: _CYRILLIC.get(m.group(0), m.group(0)), s)


# «e-business» is one word: as «business» alone it brought «Business Ready 2025» to the top of the works on
# electronic business (real model, 2026-12-29).
_E_WORD = re.compile(r"(?<![a-z0-9'])e[-‐‑–]([a-z']{4,})")
_ELECTRONIC = r"(?:e[-‐‑–]?|ele[ck]tron[a-z]*\s+)"


def roots(text: str) -> list[str]:
    """Beginnings of the words worth matching, in Latin script; «e-…» keeps its prefix."""
    latin = to_latin(text)
    words = re.findall(r"[a-zа-я0-9']{4,}", _E_WORD.sub(" ", latin))
    electronic = [f"e-{w[:ROOT]}" for w in _E_WORD.findall(latin)]
    return list(dict.fromkeys([*electronic, *(w[:ROOT] for w in words)]))


def has_root(text_latin: str, root: str) -> bool:
    if root.startswith("e-"):  # «e-business», «eBusiness» and «electronic business» are the same thing
        return re.search(rf"(?<![a-z']){_ELECTRONIC}{re.escape(root[2:])}", text_latin) is not None
    return re.search(rf"(?<![a-z']){re.escape(root)}", text_latin) is not None


def name_key(token: str) -> str:
    """The same for every spelling of a name; two different names rarely share it."""
    s = to_latin(token).replace("'", "")
    s = s.replace("sh", "ş").replace("ch", "ç").replace("zh", "j").replace("dj", "j").replace("kh", "h")
    s = s.replace("x", "h").replace("q", "k").replace("w", "v").replace("ye", "e").replace("iy", "i")
    return re.sub(r"(.)\1", r"\1", s.replace("o", "a"))
