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


_PINFL = re.compile(r"(?<!\d)[1-6]\d{13}(?!\d)")  # JSHSHIR / PINFL (14 digits)
_PASSPORT = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2} ?\d{7}(?!\d)")  # e.g. AA1234567, AD 1234567
_ACCOUNT = re.compile(r"(?<!\d)\d{20}(?!\d)")  # Uzbek bank account number
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){15,18}\d(?!\d)")
_PHONE = re.compile(r"(?<!\d)\+?998[\s-]?\(?\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_MARKERS = re.compile(
    r"\b(maxfiy|konfidensial|confidential|tijorat sir|xizmat doirasida foydalanish)"
    r"|конфиденц|секретн|для служебного пользования|коммерческ\w* тайн",
    re.IGNORECASE,
)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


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
        if 16 <= len(digits) <= 19 and _luhn_ok(digits):
            found["card"] = Finding("card", "bank karta raqami")
            break
    if _PHONE.search(text):
        found["phone"] = Finding("phone", "telefon raqami")
    if _EMAIL.search(text):
        found["email"] = Finding("email", "elektron pochta manzili")
    if _MARKERS.search(text):
        found["marker"] = Finding("marker", "«maxfiy» belgisi")
    return list(found.values())
