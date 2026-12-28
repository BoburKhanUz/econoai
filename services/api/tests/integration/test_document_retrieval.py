"""Which passages a question finds. Synthetic texts; the case is real (a World Bank book, 2026-12-28):
«Kitobda suv resurslari haqida nima deyilgan?» found only bibliography entries with «Water» in the title."""

import pytest

from app.auth.service import create_user
from app.db.models import Document, DocumentChunk
from app.documents.chunker import normalize_for_search
from app.documents.service import _LISTING_HEADING, fts_query, retrieve

pytestmark = pytest.mark.integration


@pytest.fixture
def book(session):
    user = create_user(session, "retr@uni.uz", "qidiruv-test-parol-1")
    doc = Document(
        user_id=user.id, title="Kitob", filename="k.pdf", mime="application/pdf", size_bytes=1,
        status="ready", sha256="r", storage_path="r",
    )  # fmt: skip
    session.add(doc)
    session.flush()
    parts = [
        ("3.4 Suv ta’minoti", "Suv tanqisligi qishloq xo‘jaligiga ta’sir qiladi."),
        ("Kirish", "Kitobda uchta bob bor, unda iqtisodiyot haqida so‘z boradi."),
        (
            "FOYDALANILGAN ADABIYOTLAR RO‘YXATI",
            "Suv iqtisodiyoti. Suv resurslari. Suv va iqlim. Toshkent, 2019.",
        ),
        ("REFERENCES", "Suv resurslari. Water Policy, 2020."),
    ]
    for i, (heading, content) in enumerate(parts):
        session.add(
            DocumentChunk(
                document_id=doc.id, ord=i, kind="text", heading=heading, content=content,
                fts_text=normalize_for_search(f"{heading} {content}"),
            )
        )  # fmt: skip
    session.commit()
    return doc


def headings(session, book, question):
    return [h.heading for h in retrieve(session, [book], question, 6, None)]


def test_the_reference_list_does_not_answer_a_question_about_the_content(session, book):
    assert headings(session, book, "Kitobda suv resurslari haqida nima deyilgan?") == ["3.4 Suv ta’minoti"]


def test_the_reference_list_is_found_when_it_is_asked_for(session, book):
    found = headings(session, book, "Suv bo‘yicha qaysi adabiyotlar keltirilgan?")
    assert "REFERENCES" in found and "FOYDALANILGAN ADABIYOTLAR RO‘YXATI" in found


def test_words_of_the_question_itself_are_not_searched():
    assert fts_query("Kitobda suv resurslari haqida nima deyilgan?") == "suv:* | resurslari:*"
    assert fts_query("Bu hujjat nima haqida?") == "bu:* | hujjat:* | nima:* | haqida:*"  # nothing else to use


@pytest.mark.parametrize(
    ("heading", "listing"),
    [
        ("BIBLIOGRAPHY", True),
        ("7. References", True),
        ("Foydalanilgan adabiyotlar ro‘yxati:", True),
        ("Список использованной литературы", True),
        ("CONTENTS", True),
        ("Adabiyotlar sharhi", False),  # a literature review says something
        ("Reference scenario", False),
        ("Suv manbalari", False),
    ],
)
def test_headings_of_lists(heading, listing):
    assert bool(_LISTING_HEADING.match(normalize_for_search(heading))) is listing
