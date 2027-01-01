"""Cited claims compared with the sources by meaning. The vectors are made of topics: closeness is known."""

import pytest

from app.references.support import TooSlow, check_support, claims, sentences

WORDS = ("nigeriya", "nepal", "ta’lim", "daromad", "myanma", "narx")


def embed(texts):
    """A text is its topics; the last number keeps texts without any from being equal to everything."""
    return [[float(w in t.lower()) for w in WORDS] + [0.2] for t in texts]


SOURCES = {
    1: ["Nigeriya: remittances", "Nigeriya oilalari daromad oladi. Pul ta’lim uchun sarflanadi."],
    2: ["Nepal: remittances", "Nepal oilalarining daromad darajasi oshgan."],
}


def test_a_marker_is_moved_to_the_work_that_says_it():
    answer = "**Natija**\nNepal oilalarida daromad oshgan [2]. Pul oilalarda ta’lim uchun sarflanadi [2]."
    text, r = check_support(answer, SOURCES, embed, 5)
    assert (
        text == "**Natija**\nNepal oilalarida daromad oshgan [2]. Pul oilalarda ta’lim uchun sarflanadi [1]."
    )
    assert r.checked == 2 and r.weak == []
    assert r.moved == [{"claim": "Pul oilalarda ta’lim uchun sarflanadi", "from": [2], "to": 1}]


def test_a_claim_no_work_holds_is_reported_and_left_as_written():
    answer = "Myanma bozorida narx keskin ko‘tarilgan [1, 2]."
    text, r = check_support(answer, SOURCES, embed, 5)
    assert text == answer and r.moved == []
    assert r.weak == [{"claim": "Myanma bozorida narx keskin ko‘tarilgan", "cited": [1, 2]}]


def test_a_right_marker_stays_when_another_work_is_a_little_closer():
    near = {1: [1.0, 0.0], 2: [0.8, 0.6]}
    sources = {1: ["birinchi"], 2: ["ikkinchi"]}

    def by_name(texts):
        return [near[1] if t == "birinchi" else near[2] if t == "ikkinchi" else [1.0, 0.0] for t in texts]

    answer = "Ikkala ish ham shu haqda yozadi, biri yaqinroq [2]."
    text, r = check_support(answer, sources, by_name, 5)
    assert text == answer and r.moved == [] and r.weak == []


def test_an_opening_sentence_stays_with_the_work_of_its_paragraph():
    opening, detail = "Raqamli texnologiyalar logistikaga ta’sir qiladi", "Marshrut 14 foizga qisqargan"
    near = {opening: [0.55, 0.84], detail: [1.0, 0.0], "marshrutlar": [1.0, 0.0], "raqamli": [0.0, 1.0]}

    def by_text(texts):
        return [near[t] for t in texts]

    sources = {3: ["raqamli"], 6: ["marshrutlar"]}
    answer = f"{opening} [6]. {detail} [6]."
    text, r = check_support(answer, sources, by_text, 5)
    assert text == answer and r.moved == [] and r.weak == []
    text, r = check_support(answer.replace(". ", ".\n"), sources, by_text, 5)
    assert text == f"{opening} [3].\n{detail} [6]." and len(r.moved) == 1, "another paragraph"


def test_each_marker_has_its_own_claim():
    text = (
        "Umumiy gap manbasiz. Nigeriyada tengsizlik kuchayadi [1], "
        "ammo Nepalda kambag‘allik kamayadi [2, 3].\n"
        "* **Myanma**: pul kamaysa, kambag‘allik oshadi [4–5].\n"
        "Qisqa [1]. Noma’lum manbaga havola qilingan gap [9]."
    )
    assert [(c.text, c.cited) for c in claims(text, {1, 2, 3, 4, 5})] == [
        ("Nigeriyada tengsizlik kuchayadi", [1]),
        ("ammo Nepalda kambag‘allik kamayadi", [2, 3]),
        ("Myanma: pul kamaysa, kambag‘allik oshadi", [4, 5]),
    ]


def test_sentences_keep_decimals_and_abbreviations_in_lower_case():
    assert sentences("O‘sish 7.5 foiz. Keyin pasaydi.\nYangi qator") == [
        "O‘sish 7.5 foiz.",
        "Keyin pasaydi.",
        "Yangi qator",
    ]


def test_nothing_is_embedded_without_a_cited_claim():
    def never(_):
        raise AssertionError("embedded")

    assert check_support("Manbasiz javob.", SOURCES, never, 5)[1].checked == 0


def test_a_check_out_of_time_says_so():
    with pytest.raises(TooSlow):
        check_support("Nepal oilalarida daromad oshgan [2].", SOURCES, embed, -1)
