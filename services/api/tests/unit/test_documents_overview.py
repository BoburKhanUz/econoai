"""Which questions are about a document as a whole (`app/documents/overview.py`)."""

import pytest

from app.documents.overview import is_overview_question


@pytest.mark.parametrize(
    "question",
    [
        "Hujjatning qisqacha mazmunini ber",  # the page's own example questions
        "Hujjatlarning qisqacha mazmunini ber",
        "Unda qanday muhim raqamlar bor?",
        "Ularda qanday muhim raqamlar bor?",
        "Bu kitob nima haqida?",
        "Maqolaning annotatsiyasini yozib bering",
        "What is this book about?",
        "О чём эта книга?".replace("ё", "е"),
        "Краткое содержание документа",
    ],
)
def test_questions_about_the_whole(question):
    assert is_overview_question(question)


@pytest.mark.parametrize(
    "question",
    [
        "Suv resurslari haqida nima deyilgan?",
        "3-bobning qisqacha mazmunini ber",
        "Suv bo‘limining qisqacha mazmuni",
        "Asosiy tavsiyalari qanday?",  # recommendations are written somewhere: searched for
        "Investitsiya haqida qanday raqamlar bor?",
        "Qaysi ekonometrik usullar qo‘llangan?",
        "?",
    ],
)
def test_a_topic_is_searched_for(question):
    assert not is_overview_question(question)
