"""Heuristic detection of sensitive data before anything may go to a cloud API.

This is a safety net, not a guarantee: it errs on the side of "local only". The primary control is the
conversation's `local_only` flag (set by the user, or automatically and permanently when a finding
appears) plus the global LLM_CLOUD_ENABLED switch.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    kind: str
    label_uz: str


# Digit runs that are part of a decimal number are not identifiers: neither the fraction of
# 17.52417965140541 nor the integer part of 51234567890123.4 (full-precision statistics, e.g. World Bank).
# A sentence-ending "." or "," after an ID is still fine (no digit follows it).
_NUM_START = r"(?<!\d)(?<!\d[.,])"
_NUM_END = r"(?!\d)(?![.,]\d)"
_PINFL = re.compile(_NUM_START + r"[1-6]\d{13}" + _NUM_END)  # JSHSHIR / PINFL (14 digits)
_PASSPORT = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2} ?\d{7}(?!\d)")  # e.g. AA1234567, AD 1234567
_ACCOUNT = re.compile(_NUM_START + r"\d{20}" + _NUM_END)  # Uzbek bank account number
# A card number is written in one piece or in groups of four, and starts with the digits of a payment system
# (Uzcard 8600/5614, Humo 9860, Visa 4, Mastercard 5, Mir 2200-2204, UnionPay 62). Any run of 16 digits with
# spaces used to count, so a chart axis «2025 2030 2035 2040» made a World Bank book confidential.
_CARD = re.compile(
    _NUM_START
    + r"(?=8600|5614|9860|4|5[1-5]|220[0-4]|62)(?:\d{16,19}|\d{4}(?:[ -]\d{4}){3}(?:[ -]?\d{1,3})?)"
    + _NUM_END
)
_PHONE = re.compile(r"(?<!\d)\+?998[\s-]?\(?\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_MARKERS = re.compile(
    r"\b(maxfiy|konfidensial|confidential|tijorat sir|xizmat doirasida foydalanish)"
    r"|конфиденц|секретн|для служебного пользования|коммерческ\w* тайн",
    re.IGNORECASE,
)


# The first pages of a published work: identifiers, licences and copyright notices that private papers do not
# carry.
_PUBLISHED = re.compile(
    r"\bISSN\b|\bISBN\b|\bUDK\b|\bУДК\b|\bУЎК\b|\bUO[‘’'`]?K\b|\bJEL\b|Creative\s+Commons|\bCC[ -]BY\b|"
    r"\bdoi\s*:|doi\.org/|\bmay\s+be\s+reproduced\b|\ball\s+rights\s+reserved\b|"
    r"\bbarcha\s+huquqlar\s+himoyalangan\b|\bвсе\s+права\s+защищены\b",
    re.IGNORECASE,
)
PUBLISHED_HEAD_CHARS = 8000
# A printed book describes itself: «Toshkent: TDPU, 2020, 554 bet», «М.: Экономика, 2019. – 320 с.» The place
# and the publisher are required: «2024 – 1500 с.» in a private table is a sum of money.
_BOOK_EXTENT = re.compile(
    r"[^\W\d_][\w.]*\s*:\s*[^:\n]{2,80}?[,\s]\s*(?:19|20)\d{2}\s*(?:y\.|г\.)?[\s.,;–—-]+"
    r"\d{2,4}\s*(?:bet\b|b\.|бет\b|с\.|стр\b|pp?\.)",
    re.IGNORECASE,
)
# A journal article opens with an abstract and keywords.
_ABSTRACT = re.compile(r"\bannotatsiya|\babstract\b|\bаннотация", re.IGNORECASE)
_KEYWORDS = re.compile(
    r"\b(?:kalit|tayanch)\s+(?:so.?z|ibora)|\bkey\s?words?\b|\bключевые\s+слова|\b(?:калит|таянч)\s+(?:сўз|ибора)",
    re.IGNORECASE,
)
# The mark itself, not a sentence about confidentiality: a short line of its own («MAXFIY», «Strictly
# confidential»), or anywhere the word in capitals or the official formula.
_MARK_LINE = re.compile(
    r"^\W*(?:qat.?iy |strictly |строго )?"
    r"(?:maxfiy|konfidensial|confidential|tijorat siri|конфиденциально|секретно|коммерческая тайна)\b"
    r"(?:\W+\w+){0,2}\W*$|xizmat doirasida foydalanish uchun|для служебного пользования",
    re.IGNORECASE | re.MULTILINE,
)
_MARK_CAPITALS = re.compile(r"\b(?:MAXFIY|KONFIDENSIAL|CONFIDENTIAL|КОНФИДЕНЦИАЛЬНО|СЕКРЕТНО)\b")


def _is_published(text: str) -> bool:
    head = text[:PUBLISHED_HEAD_CHARS]
    return bool(
        _PUBLISHED.search(head)
        or _BOOK_EXTENT.search(head)
        or (_ABSTRACT.search(head) and _KEYWORDS.search(head))
    )


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def _is_axis(groups: list[str]) -> bool:
    """Evenly spaced numbers are the axis of a chart: «4000 3000 2000 1000» even passes the Luhn check."""
    n = [int(g) for g in groups]
    steps = {b - a for a, b in zip(n, n[1:], strict=False)}
    return len(n) > 2 and len(steps) == 1 and steps != {0}


def detect_sensitive(text: str) -> list[Finding]:
    found: dict[str, Finding] = {}
    if _PINFL.search(text):
        found["pinfl"] = Finding("pinfl", "JSHSHIR (shaxsiy identifikatsiya raqami)")
    if _PASSPORT.search(text):
        found["passport"] = Finding("passport", "pasport seriya va raqami")
    if _ACCOUNT.search(text):
        found["bank_account"] = Finding("bank_account", "bank hisob raqami")
    for m in _CARD.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if _luhn_ok(digits) and not _is_axis(re.split(r"[ -]", m.group())):
            found["card"] = Finding("card", "bank karta raqami")
            break
    if _PHONE.search(text):
        found["phone"] = Finding("phone", "telefon raqami")
    if _EMAIL.search(text):
        found["email"] = Finding("email", "elektron pochta manzili")
    if _MARKERS.search(text):
        found["marker"] = Finding("marker", "«maxfiy» belgisi")
    return list(found.values())


def detect_sensitive_document(text: str) -> list[Finding]:
    """The same check for the text of an uploaded document (ADR-033). A published article or book prints the
    contacts of its authors and publisher, which are public; without this nearly every article a researcher
    uploads was confidential and the chat could not read it by itself. IDs, cards, accounts and the
    «maxfiy» mark still count, and in any other document the contacts do too.

    In a published work the word «maxfiy» counts only as a mark: a 553-page textbook became confidential for
    its sentences about encryption (2026-12-29)."""
    found = detect_sensitive(text)
    if not _is_published(text):
        return found
    marked = (_MARK_LINE.search(text) or _MARK_CAPITALS.search(text)) is not None
    return [f for f in found if f.kind not in ("email", "phone") and (f.kind != "marker" or marked)]
