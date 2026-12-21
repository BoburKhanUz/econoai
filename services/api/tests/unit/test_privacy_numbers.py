"""Decimal numbers are not personal IDs (app/llm/privacy.py).

Before: the 14 digits after the point of a full-precision value (e.g. a World Bank series) matched the
JSHSHIR pattern, and the whole dataset / conversation became confidential for good (local model only)."""

import pytest

from app.llm.privacy import detect_sensitive


def kinds(text: str) -> set[str]:
    return {f.kind for f in detect_sensitive(text)}


@pytest.mark.parametrize(
    "text",
    [
        "17.52417965140541",  # 14-digit fraction starting with 5
        "YaIM o‘sishi 3.12345678901234 foiz",
        "qiymat 0,41234567890123 (vergul bilan)",
        "51234567890123.4",  # 14-digit integer part of a decimal (UZS totals)
        "1450000000000000.0",  # 16-digit integer part: would be a card candidate
        "4111111111111111.25",  # Luhn-valid digits, but a decimal number
        "0.4111111111111111",  # Luhn-valid 16-digit fraction
        "12345678901234567890.5",  # 20-digit integer part (bank account length)
        "x = [2.31234567890123, 4.51234567890123]",
    ],
)
def test_decimal_numbers_are_not_ids(text):
    assert kinds(text) & {"pinfl", "card", "bank_account"} == set()


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("31234567890123", "pinfl"),
        ("JSHSHIR: 31234567890123.", "pinfl"),  # end of sentence
        ("JSHSHIR 31234567890123, pasport AA1234567", "pinfl"),
        ("(31234567890123)", "pinfl"),
        ("karta: 4111 1111 1111 1111.", "card"),
        ("hisob raqami 20208000900123456001, bank", "bank_account"),
    ],
)
def test_standalone_ids_are_still_found(text, kind):
    assert kind in kinds(text)
