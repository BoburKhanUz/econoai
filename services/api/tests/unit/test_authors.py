"""Works of a person: recognising the name, spellings, comparing lists of authors (ADR-038).

The names are invented."""

from datetime import UTC, datetime

import pytest

from app.connectors.crossref import CrossrefConnector
from app.connectors.doaj import DoajConnector
from app.connectors.openalex import OpenAlexConnector
from app.connectors.service import MergedWork
from app.connectors.types import Author, AuthorName, Provenance, Work
from app.search.authors import answer, cyrillic, find_author, match, spellings, works_of

PERSON = AuthorName(surname="Nazarboyeva", first="Dilnoza")


@pytest.mark.parametrize(
    "q",
    [
        "Nazarboyeva dilnoza shuni maoqlalarini top",  # as typed, with a slip
        "nazarboyeva dilnoza maqolalari",
        "Dilnoza Nazarboyevaning ilmiy ishlarini topib ber",
        "Nazarboyeva Dilnoza",
        "O‘zbekistonda inflyatsiya bo‘yicha Nazarboyeva Dilnoza maqolalarini qidir",
        "Nazarboyeva Dilnoza Karimovna maqolalarini top",
    ],
)
def test_the_name_is_recognised(q):
    a = find_author(q)
    assert a and (a.full, a.sure) == ("Dilnoza Nazarboyeva", True)


def test_a_name_in_cyrillic_a_surname_alone_and_a_foreign_name():
    assert find_author("Назарбоева Дилноза мақолаларини топ").full == "Dilnoza Nazarboeva"
    assert find_author("Karimov maqolalarini top").full == "Karimov"
    foreign = find_author("Daron Acemoglu maqolalarini top")
    assert foreign.full == "Daron Acemoglu" and foreign.sure is False


@pytest.mark.parametrize(
    "q",
    [
        "To‘lov balansi bo‘yicha maqolalarni top",
        "Saylov haqida maqola top",
        "so‘rov natijalarini top",
        "Garov krediti tadqiqotlari",
        "Karimov davrida iqtisodiyot qanday o‘zgargan?",
        "Markaziy Osiyo maqolalarini top",
        "Pul o‘tkazmalari va kambag‘allik bo‘yicha maqolalar top",
        "Remittances bo‘yicha 2020 dan keyingi maqolalarni top",
    ],
)
def test_a_subject_is_not_a_name(q):
    assert find_author(q) is None


def test_spellings():
    assert spellings("Nazarboyeva")[:2] == ["Nazarboyeva", "Nazarbaeva"]
    assert {"Nazarboeva", "Nazarbayeva"} <= set(spellings("Nazarboyeva"))
    assert "Khodjaev" in spellings("Xo‘jayev") and cyrillic("Nazarboyeva") == ["Назарбоева"]


@pytest.mark.parametrize(
    ("author", "kind"),
    [
        ("Dilnoza Nazarbayeva", "full"),
        ("NAZARBOYEVA DILNOZA QOBILOVNA", "full"),
        ("Назарбаева Дилноза", "full"),
        ("D. Nazarbaeva", "initial"),
        ("Nazarboyeva D.Q.", "initial"),
        ("Mahliyo Nazarboyeva", "surname"),
        ("Dildora Nazarboyeva", "surname"),
        ("Dilnoza Romanova", None),
    ],
)
def test_match(author, kind):
    assert match(PERSON, author) == kind


def merged(title, year, *names):
    prov = Provenance(source="crossref", retrieved_at=datetime.now(UTC))
    w = Work(
        source_id=title, title=title, year=year, authors=[Author(name=n) for n in names], provenance=prov
    )
    return MergedWork(work=w, sources=["crossref"])


FOUND = [
    merged("eski", 2019, "Dilnoza Nazarboyeva", "Ali Valiyev"),
    merged("bosh harf", 2026, "D. Nazarbaeva"),
    merged("yangi", 2024, "Nazarbayeva Dilnoza"),
    merged("boshqa odam", 2025, "Mahliyo Nazarboyeva"),
    merged("boshqa odam 2", 2026, "NAZARBAYEVA Mahliyo"),
    merged("ismdosh", 2025, "Dilnoza Romanova"),
]


def test_only_the_works_of_the_person_are_kept():
    a = works_of(PERSON, FOUND)
    assert [m.work.title for m in a.works] == ["yangi", "eski", "bosh harf"]
    assert a.initials == 1 and a.others == {"Mahliyo Nazarboyeva": 2}
    text = answer(PERSON, a, 3, "Crossref", "")
    assert "3 ta ish topildi (2019–2026-yillar)" in text and "1 tasida ism faqat bosh harf" in text


def test_nobody_found_is_said_with_the_namesakes_and_what_to_do():
    a = works_of(PERSON, FOUND[3:])
    text = answer(PERSON, a, 0, "Crossref", "OpenAlex")
    assert a.works == [] and "topilmadi" in text and "Mahliyo Nazarboyeva (2 ta ish)" in text
    assert "Hozir javob bermagani: OpenAlex" in text and "Romanova" not in text


def test_the_databases_are_asked_in_the_author_field():
    from app.chat.tool_turn import author_query

    q = author_query(PERSON)
    _, oa = OpenAlexConnector(user_agent="t").build_request(q)
    assert "search" not in oa and oa["filter"].startswith("raw_author_name.search:Dilnoza Nazarboyeva|")
    _, cr = CrossrefConnector(user_agent="t").build_request(q)
    assert "query.bibliographic" not in cr and cr["query.author"].startswith("Dilnoza ")
    path, _ = DoajConnector(user_agent="t").build_request(q)
    assert "bibjson.author.name" in path and "Nazarbaeva" in path
