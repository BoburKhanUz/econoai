"""Which passages a question finds. Synthetic texts; the case is real (a World Bank book, 2026-12-28):
«Kitobda suv resurslari haqida nima deyilgan?» found only bibliography entries with «Water» in the title."""

import pytest

from app.auth.service import create_user
from app.db.models import Document, DocumentChunk
from app.documents.chunker import normalize_for_search
from app.documents.service import _LISTING_HEADING, fts_query, is_contents, retrieve, topic_sections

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


def add_document(session, user_id, name, parts):
    doc = Document(
        user_id=user_id, title=name, filename=f"{name}.pdf", mime="application/pdf", size_bytes=1,
        status="ready", sha256=name, storage_path=name,
    )  # fmt: skip
    session.add(doc)
    session.flush()
    for i, (heading, content) in enumerate(parts):
        session.add(
            DocumentChunk(
                document_id=doc.id, ord=i, kind="text", heading=heading, content=content,
                fts_text=normalize_for_search(f"{heading} {content}"),
            )
        )  # fmt: skip
    session.commit()
    return doc


REPORT = [
    ("CONTENTS", "Summary 1, Water 2"),
    ("Preface", "Berilgan mazmun so‘zi shu yerda."),
    ("BRIEF SUMMARY", "The economy grows in 2016."),
    ("EXECUTIVE SUMMARY", "Losses equal 4 percent and 12.5 percent."),
    ("3.4 Water Supply and Quality", "Water one."),
    ("3.4 Water Supply and Quality", "Water two."),
    ("Growing Apples", "Long section text. " * 10),
    ("Growing Apples", "More."),
    ("Figure 3.9 Coal", "Caption. " * 30),
    ("Figure 3.9 Coal", "Caption."),
]


def test_a_question_about_the_whole_is_answered_from_the_summary(session, book):
    doc = add_document(session, book.user_id, "hisobot", REPORT)

    def found(question, *docs):
        return [h.heading for h in retrieve(session, list(docs), question, 6, None)]

    assert found("Hujjatning qisqacha mazmunini ber", doc) == ["BRIEF SUMMARY", "EXECUTIVE SUMMARY"]
    # figures: only the pieces that have some (a year is not one)
    assert found("Unda qanday muhim raqamlar bor?", doc) == ["EXECUTIVE SUMMARY"]
    # no summary: the introduction; several documents: each has its turn
    assert found("Bu hujjat nima haqida?", book) == ["Kirish"]
    both = found("Hujjatlarning qisqacha mazmunini ber", doc, book)
    assert sorted(both) == ["BRIEF SUMMARY", "EXECUTIVE SUMMARY", "Kirish"]
    # neither: the beginning
    plain = add_document(session, book.user_id, "oddiy", [("1-bob", "Birinchi."), ("2-bob", "Ikkinchi.")])
    assert found("Bu hujjat nima haqida?", plain) == ["1-bob", "2-bob"]


def test_topic_sections_are_real_sections(session, book):
    doc = add_document(session, book.user_id, "hisobot", REPORT)
    assert topic_sections(session, doc) == ["Water Supply and Quality", "Growing Apples"]


DOTS = "." * 60
CONTENTS_PAGE = (
    f"| Kreditlash metodologiyasining ekonometrik tahlillari{DOTS} | 642 |\n"
    f"| Karimov A., dotsent | |\n| Soliq usullari{DOTS} | 650 |"
)
# A journal issue (real case, 2026-12-30): the later pages of its table of contents carry the running title
# of the journal as their heading, and the abstract of the article has no heading of its own.
ISSUE = [
    ("Tahrir hay’ati", "Karimov A., professor. Usmonov B., dotsent."),
    ("JURNAL NOMI", CONTENTS_PAGE),
    ("Muallif, dotsent", "Annotatsiya: Maqolada innovatsion xizmatlar infratuzilmasi yoritilgan."),
    ("JURNAL NOMI", "Tadqiqot metodologiyasi: taqqoslash va kuzatish usullari qo‘llangan."),
]


def test_a_table_of_contents_without_a_heading_does_not_answer(session, book):
    doc = add_document(session, book.user_id, "jurnal", ISSUE)

    def found(question):
        return [h.content[:11] for h in retrieve(session, [doc], question, 6, None)]

    assert found("Qaysi ekonometrik usullar qo‘llangan?") == ["Tadqiqot me"]
    assert found("Bu maqola nima haqida?") == ["Annotatsiya"]
    assert "| Kreditlas" in found("Mundarijada ekonometrik tahlil bormi?")


@pytest.mark.parametrize(
    ("content", "contents"),
    [
        (CONTENTS_PAGE, True),
        (CONTENTS_PAGE.replace("|", " " * 900 + "|"), True),  # Docling pads the cells of a table
        ("Kirish . . . . . . . . . . 5\nXulosa . . . . . . . . . . 40", True),
        ("1-bob ………… 12", True),
        ("U shunday dedi... Keyin 2024-yilda narx 5,6 foizga o‘sdi.", False),
        ("Ism: .......... Sana: ..........", False),  # a form to fill in: no page numbers
        (f"Kirish{DOTS} 5\n" + "Bu bobda iqtisodiyot haqida so‘z boradi. " * 20, False),  # mostly text
    ],
)
def test_what_a_table_of_contents_looks_like(content, contents):
    assert is_contents(content) is contents
