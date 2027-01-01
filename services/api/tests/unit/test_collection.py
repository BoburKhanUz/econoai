"""A whole issue or a collection of papers in one PDF (ADR-048). Every article and author is made up."""

import pytest

from app.documents.chunker import Block, chunk_collection
from app.journals.collection import beginnings, owners, split

HEAD = "“Namuna” ilmiy-elektron jurnali maxsus soni"
FILL = {
    "a": "Kooperatsiya dehqon xo‘jaliklari daromadini oshiradi, chunki xarajat bo‘linadi.",
    "b": "Мобильный банкинг снижает издержки банков на обслуживание клиентов в регионах.",
    "c": "Tourism clusters raise the income of small hotels in the region over the years.",
}


def lines(key, n):
    return [FILL[key]] * n


def paginate(rows, per_page=40):
    """Articles follow one another on the same page, as in the real issues."""
    return [
        "\r\n".join([HEAD, str(i // per_page + 1), *rows[i : i + per_page]])
        for i in range(0, len(rows), per_page)
    ]


FIRST = [
    "DEHQON XO‘JALIKLARIDA KOOPERATSIYANI",
    "RIVOJLANTIRISH ISTIQBOLLARI 2030",
    "Karimov Anvar Salim o‘g‘li",
    "Namuna davlat universiteti dotsenti, karimov@example.org",
    "Anotatsiya: Maqolada kooperatsiyaning dehqon xo‘jaliklari daromadiga ta’siri",
    "ko‘rib chiqilgan.",
    "Kalit so‘zlar: kooperatsiya, dehqon xo‘jaligi.",
    *lines("a", 90),
    "Foydalanilgan adabiyotlar ro‘yxati rо‘yxati.",
    "1. NAMUNA MUALLIF. QISHLOQ XO‘JALIGI // NASHR, 2020.",
]
SECOND = [  # with Latin letters inside Cyrillic words, and the summary in two languages
    "ЦИФРОВЫЕ ТЕХНОЛОГИИ В БАНКАХ",
    "Усмонова Барно Алиевна (PhD)",
    "Доцент, Примерный университет",
    "Aннотaция. В статье рассматриваются цифровые технологии в банках.",
    "Ключевые слова: банк, мобильный банкинг.",
    "DIGITAL TECHNOLOGIES IN BANKS",
    "Abstract. The article looks at digital technologies in banks.",
    "Keywords: bank, mobile banking.",
    *lines("b", 90),
    "ИСПОЛЬЗОВАННАЯ ЛИТЕРАТУРА",
    "1. Примеров П. Банки // Журнал. 2021.",
]
THIRD = [
    "TOURISM CLUSTERS AND SMALL HOTELS",
    "Aziz Namunov, Senior Lecturer, Example University",
    "Assistant: Nodira Misolova",
    "Abstract: The article studies tourism clusters.",
    "Keywords: tourism, clusters.",
    *lines("c", 90),
    "References:",
    "1. Example E. Tourism // Journal. 2022.",
]
ISSUE = paginate([*FIRST, *SECOND, *THIRD])


def test_each_article_has_its_own_title_authors_and_words():
    a, b, c = split(ISSUE)
    assert a.title == "DEHQON XO‘JALIKLARIDA KOOPERATSIYANI RIVOJLANTIRISH ISTIQBOLLARI 2030"
    assert a.authors == ["Karimov Anvar Salim o‘g‘li"]
    assert a.abstract.startswith("Maqolada kooperatsiyaning") and "Kalit" not in a.abstract
    assert (b.title, b.authors) == ("ЦИФРОВЫЕ ТЕХНОЛОГИИ В БАНКАХ", ["Усмонова Барно Алиевна"])
    assert c.authors == ["Aziz Namunov", "Nodira Misolova"]
    assert (a.first, b.first, c.first) == (1, 3, 5), "pages of the file"
    for article, key in ((a, "a"), (b, "b"), (c, "c")):
        own = "\n".join(article.text)
        assert own.count(FILL[key]) == 90
        assert not any(FILL[k] in own for k in FILL if k != key), "no words of another author"
        assert HEAD not in own
    assert a.last == 3 and ISSUE[a.last - 1].count(FILL["a"]) == a.text[-1].count(FILL["a"])


def test_an_article_whose_author_is_not_clear_is_left_out_but_ends_the_one_before():
    unclear = ["NOMSIZ MAQOLA HAQIDA BATAFSIL", *SECOND[3:5], *lines("b", 90)]
    pages = paginate([*FIRST, *unclear, *THIRD, *SECOND])
    assert [a.authors[0] for a in split(pages)] == [
        "Karimov Anvar Salim o‘g‘li",
        "Aziz Namunov",
        "Усмонова Барно Алиевна",
    ]
    assert len(beginnings(pages)) == 4


def test_an_article_that_was_not_seen_is_not_given_to_the_author_before_it():
    hidden = ["Oddiy harflar bilan yozilgan sarlavha", *lines("b", 90)]
    a, *_ = split(paginate([*FIRST, *hidden, *SECOND, *THIRD]))
    assert FILL["b"] not in "\n".join(a.text), "its words end at its references"


@pytest.mark.parametrize(
    "pages",
    [
        paginate(FIRST),
        paginate([*FIRST, *THIRD]),
        paginate(["1-BOB. KIRISH", *lines("a", 200), "2-BOB. TAHLIL", *lines("a", 200)]),
        [],
        ["", ""],
    ],
)
def test_an_article_or_a_book_is_not_a_collection(pages):
    assert split(pages) == [] == beginnings(pages)


def test_the_end_of_the_references_in_capitals_is_not_part_of_the_next_title():
    tail = ["12. NAMUNA M. ОБЗОР //ИНТЕЛЛЕКТУАЛЬНЫЙ ПОТЕНЦИАЛ. 2023.", "НАУЧНЫЙ ВЕСТНИК, 2022"]
    _, b, _ = split(paginate([*FIRST, *tail, *SECOND, *THIRD]))
    assert b.title == "ЦИФРОВЫЕ ТЕХНОЛОГИИ В БАНКАХ"


def blocks_of(pages, skip=()):
    return [
        Block("text", t, n)
        for n, p in enumerate(pages, 1)
        for t in p.split("\r\n")
        if t not in (HEAD, str(n)) and t not in skip
    ]


def test_parts_of_an_uploaded_collection_know_whose_words_they_are():
    chunks = chunk_collection(blocks_of(ISSUE), beginnings(ISSUE), 800, 100)
    author = {"a": "Karimov Anvar Salim o‘g‘li", "b": "Усмонова Барно Алиевна", "c": "Aziz Namunov"}
    for key, name in author.items():
        whose = {c.article.authors[0] if c.article else None for c in chunks if FILL[key] in c.content}
        assert whose == {name}
    assert all(sum(f in c.content for f in FILL.values()) <= 1 for c in chunks), "one author in each part"
    references = [c for c in chunks if "Примеров П." in c.content]
    assert references and all(c.article is None for c in references)


def test_when_the_title_is_not_seen_on_a_shared_page_its_author_is_not_guessed():
    blocks = blocks_of(ISSUE, skip=SECOND[:1])
    whose = owners(beginnings(ISSUE), [(b.text, b.page) for b in blocks])
    on = {
        p: {w.authors[0] if w else None for b, w in zip(blocks, whose, strict=True) if b.page == p}
        for p in (3, 4)
    }
    assert on[3] == {None} and on[4] == {"Усмонова Барно Алиевна"}
