"""Decimal numbers are not personal IDs (app/llm/privacy.py).

Before: the 14 digits after the point of a full-precision value (e.g. a World Bank series) matched the
JSHSHIR pattern, and the whole dataset / conversation became confidential for good (local model only)."""

import pytest

from app.llm.privacy import _luhn_ok, detect_sensitive, detect_sensitive_document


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


@pytest.mark.parametrize(
    "text",
    [
        "% relative to baseline\n2025 2030 2035 2040 2045 2050",  # the axis of a chart
        "Production 9000 8000 7000 6000 5000 4000 3000 2000 1000 0 2000 2002",  # four of them pass Luhn
        "6 4 18 6 41 25 21 39 13 5 9 13 12 5 4 5 40 35 23 6",  # a table of small numbers
        "0 5 10 0 50 100 150 200 2018-2021 2013-2017",
        "1 6004000000000002 —— 0098",  # OCR noise
    ],
)
def test_charts_and_tables_are_not_card_numbers(text):
    assert "card" not in kinds(text)


@pytest.mark.parametrize("text", ["4111 1111 1111 1111", "5500-0000-0000-0004", "4111111111111111"])
def test_real_card_formats_are_still_found(text):
    assert "card" in kinds(text)


@pytest.mark.parametrize("prefix", ["8600", "9860", "5614"])
def test_uzbek_cards_are_found(prefix):
    number = next(n for i in range(10) if _luhn_ok(n := f"{prefix}00000000000{i}"))
    assert "card" in kinds(f"karta {number}")
    assert "card" in kinds("karta " + " ".join(number[i : i + 4] for i in range(0, 16, 4)))


def test_contacts_of_a_published_work_do_not_make_it_confidential():
    contacts = "Corresponding author: a.author@example.org, +998 90 123 45 67"
    assert detect_sensitive_document(f"ISSN 2181-0000 Iqtisodiyot jurnali\n{contacts}") == []
    assert detect_sensitive_document(f"Creative Commons CC BY 3.0 IGO\n{contacts}") == []
    assert detect_sensitive_document(f"This work may be reproduced, in whole or in part.\n{contacts}") == []
    # anything else keeps the old rule, and so do identifiers and the «maxfiy» mark in a published work
    assert {f.kind for f in detect_sensitive_document(contacts)} == {"email", "phone"}
    assert {f.kind for f in detect_sensitive_document("ISSN 2181-0000 JSHSHIR 31234567890123")} == {"pinfl"}
    assert {f.kind for f in detect_sensitive_document("UDK 330 MAXFIY hisobot")} == {"marker"}
    # a DOI deep in the reference list of a private report says nothing about the report itself
    assert detect_sensitive_document(contacts + " x" * 5000 + " doi.org/10.1/x")


def test_a_textbook_about_encryption_is_not_confidential():
    """A 553-page textbook was marked for these sentences and the address of its author (2026-12-29)."""
    title = "R.H. Muallif. Raqamli iqtisodiyot. O’quv qo’llanma. Toshkent: TDPU, 2020,\n554 bet.\n"
    body = (
        "Unda konfidensial ma’lumotlarni shifrlash uchun ochiq kalit ishlatiladi.\n"
        "Bu texnologiyaning konfidensiallik darajasi yuqori, nafaqat maxfiylik, balki tezlik ham.\n"
        "Kontaktlar: muallif@example.uz\n"
    )
    assert detect_sensitive_document(title + body) == []
    assert detect_sensitive_document("М.: Экономика, 2019. – 320 с.\n" + body) == []
    # a year and a sum in a private table are not the description of a book
    assert detect_sensitive_document("Xarajatlar 2024 – 1500 с.\n" + body)
    assert detect_sensitive_document("Hisobot 2023, 350 b.\n" + body)
    article = "Annotatsiya. Maqolada elektron biznes ko‘rib chiqiladi.\nKalit so‘zlar: elektron tijorat.\n"
    assert detect_sensitive_document(article + body) == []
    # the same words in a paper that is not a published work, and one signal of an article, are not enough
    assert {f.kind for f in detect_sensitive_document(body)} == {"email", "marker"}
    assert detect_sensitive_document("Annotatsiya\n" + body)


def test_a_marked_published_work_stays_confidential():
    title = "Toshkent: TDPU, 2020, 554 bet.\n"
    for mark in (
        "MAXFIY",
        "Maxfiy hujjat",
        "Strictly confidential",
        "Hisobot (MAXFIY)",
        "Nashr xizmat doirasida foydalanish uchun mo‘ljallangan.",
        "Для служебного пользования",
    ):
        assert {f.kind for f in detect_sensitive_document(f"{title}{mark}\nMatn.")} == {"marker"}, mark
    assert {f.kind for f in detect_sensitive_document(title + "Karta 31234567890123")} == {"pinfl"}
