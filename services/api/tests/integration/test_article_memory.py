"""The memory of the articles read (ADR-043): what is kept, for which questions it is found, reading
more in the background."""

import asyncio
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import text

from app.connectors.fulltext import FullText, FullTextReader, text_key
from app.connectors.types import Author, Provenance, Work
from app.db.session import get_sessionmaker
from app.search.memory import ArticleMemory, about, open_licence, read_all, read_later, worth_reading

DIGITAL, FARM = ["raqamli iqtisodiyot", "digital economy"], ["qishloq xo‘jaligi", "agriculture"]
PLACE = ["O‘zbekiston", "Uzbekistan"]
FILLER = (
    "The survey covers several regions and was repeated in the following year with the same households. " * 3
)
BOTH = (
    "Results show that the digital economy raised the output of agriculture by 7 percent in the regions "
    "where the farms sold their products on electronic platforms and received prices every day."
)
MORE = " ".join(
    f"In region {n} the digital economy grew faster than the year before. {FILLER}" for n in range(3)
)


@pytest.fixture(autouse=True)
def clean(session, migrated_db, monkeypatch):
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    session.execute(text("TRUNCATE read_articles, connector_cache, jobs"))
    session.commit()


def work(n=1, title="Rural survey", abstract=None, licence="cc-by", **kw):
    return Work(
        source_id=f"w{n}",
        title=title,
        abstract=abstract,
        authors=[Author(name="Karimov A.")],
        year=kw.pop("year", 2024),
        doi=f"10.1000/{n}",
        pdf_url=f"https://journal.example.org/{n}.pdf",
        license=licence,
        provenance=Provenance(source="doaj", retrieved_at=datetime(2026, 12, 30, tzinfo=UTC), **kw),
    )


def full(w, *pages):
    return FullText(w.pdf_url, w.license, list(pages), datetime(2026, 12, 30, tzinfo=UTC))


def keep(w, *pages):
    m = ArticleMemory(get_sessionmaker())
    assert m.save(text_key(w), w, full(w, *pages))
    return m


@pytest.mark.parametrize(
    ("value", "yes"),
    [
        ("cc-by", True),
        ("CC BY-NC-ND 4.0", True),
        ("cc0", True),
        ("http://creativecommons.org/licenses/by/4.0/", True),
        ("Creative Commons Attribution CC BY 3.0 IGO", True),
        ("public-domain", True),
        ("other-oa", False),
        ("publisher-specific-oa", False),
        ("accepted", False),
        ("", False),
        (None, False),
    ],
)
def test_only_open_licences_allow_a_copy(value, yes):
    assert open_licence(value) is yes


def test_a_text_without_an_open_licence_or_a_sample_is_not_kept():
    m = ArticleMemory(get_sessionmaker())
    for w in (work(licence=None), work(licence="other-oa"), work(is_sample=True)):
        assert not m.save(text_key(w), w, full(w, BOTH))
    assert m.listing() == {"total": 0, "pages": 0, "items": []}


def test_an_article_is_found_by_what_its_text_says():
    m = keep(work(), FILLER, BOTH, MORE)
    [r] = m.recall([DIGITAL, FARM, PLACE], 3)
    assert r.work.work.title == "Rural survey" and r.work.sources == ["doaj"]
    assert r.work.work.provenance.cached and not r.work.work.provenance.is_sample
    assert r.fulltext["remembered"] and r.fulltext["license"] == "cc-by" and r.fulltext["n_pages"] == 3
    assert r.fulltext["passages"][0]["page"] == 2 and "7 percent" in r.fulltext["passages"][0]["text"]
    assert m.recall([DIGITAL, FARM], 3, year_from=2025) == []
    assert m.recall([DIGITAL, FARM], 0) == []


def test_the_article_about_the_subject_comes_first_and_only_once():
    abstract = "The digital economy and agriculture."
    keep(work(1, "A survey", abstract), BOTH)
    keep(work(2, "Raqamli iqtisodiyot va qishloq xo‘jaligi"), BOTH)
    m = keep(work(3, "RAQAMLI IQTISODIYOT VA QISHLOQ XO'JALIGI"), BOTH)
    found = [r.work.work.source_id for r in m.recall([DIGITAL, FARM], 3)]
    assert len(found) == 2 and found[0] in ("w2", "w3") and found[1] == "w1"


def test_a_title_may_miss_a_part_of_a_subject_but_not_all_of_it():
    asked = [["fermer xo‘jaliklari rentabelligi", "farm profitability"], DIGITAL]
    keep(work(1, "Raqamli iqtisodiyot va qishloq xo‘jaligi korxonalari rentabelligi"), "Fermer. " + BOTH)
    m = keep(work(2, "Raqamli iqtisodiyot asoslari"), "Fermer xo‘jaliklari rentabelligi. " + BOTH)
    assert [r.work.work.source_id for r in m.recall(asked, 3)] == ["w1"]


def test_words_said_apart_or_once_do_not_make_an_article_about_them():
    m = keep(
        work(),
        "The digital economy is mentioned here only as an example of a changing sector of services. "
        + FILLER,
        "In agriculture the households kept their usual work and their usual income during this time. "
        + FILLER,
    )
    assert m.recall([DIGITAL, FARM], 3) == []
    once = keep(work(4), FILLER, BOTH)
    assert once.recall([DIGITAL, FARM], 3) == [], "one passage in a text about something else"
    assert m.recall([DIGITAL], 3) == [], "one subject, named once in the text"
    titled = keep(work(2, "Raqamli iqtisodiyot asoslari"), BOTH)
    assert [r.work.work.source_id for r in titled.recall([DIGITAL], 3)] == ["w2"]


def test_the_same_article_is_kept_once_and_listed():
    keep(work(), FILLER)
    m = keep(work(), FILLER, BOTH)
    got = m.listing()
    assert (got["total"], got["pages"]) == (1, 2)
    item = got["items"][0]
    assert item["url"] == "https://doi.org/10.1000/1" and item["license"] == "cc-by"
    assert item["authors"] == ["Karimov A."] and item["source"] == "doaj"


def make_reader(seen, files):
    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(200 if req.url.path in files else 404, content=b"%PDF-1.4")

    async def extract(data):
        return [BOTH * 12]

    return FullTextReader(
        user_agent="EconoAI/0.1 (test)",
        transport=httpx.MockTransport(handler),
        resolve=lambda host: ["93.184.216.34"],
        extractor=extract,
        session_factory=get_sessionmaker(),
        memory=ArticleMemory(get_sessionmaker()),
    )


def test_a_read_text_stays_after_the_cache_is_gone(session):
    seen = []
    assert asyncio.run(make_reader(seen, {"/1.pdf"}).read(work()))
    session.execute(text("TRUNCATE connector_cache"))
    session.commit()
    seen.clear()
    assert asyncio.run(make_reader(seen, set()).read(work())).pages == [BOTH * 12]
    assert seen == [], "nothing is downloaded again"


def test_background_reading_skips_what_is_known_and_what_failed(session):
    works = [work(1), work(2), work(3)]
    seen = []
    first = asyncio.run(read_all(works, make_reader(seen, {"/1.pdf", "/2.pdf"}), get_sessionmaker()))
    assert first == {"read": 2, "known": 0, "missed": 1, "not_kept": 0}
    seen.clear()
    again = asyncio.run(read_all(works, make_reader(seen, set()), get_sessionmaker()))
    assert again == {"read": 0, "known": 2, "missed": 1, "not_kept": 0} and seen == []


def test_only_texts_that_may_be_kept_are_read_later(session):
    zenodo = work(9, licence=None).model_copy(update={"doi": "10.5281/zenodo.9"})
    works = [work(1), work(2, licence=None), work(3, licence="other-oa"), zenodo]
    assert [w.source_id for w in worth_reading(works)] == ["w1", "w9"]
    assert read_later(session, works[1:3]) is None
    read_later(session, works)
    payload = session.execute(text("SELECT payload FROM jobs WHERE type = 'read_articles'")).scalar_one()
    assert [w["source_id"] for w in payload["works"]] == ["w1", "w9"]


class Meaning:
    """Test vectors: how often a text names one of three subjects."""

    def __init__(self, model="m1"):
        self.model, self.texts = model, []

    def embed(self, texts):
        self.texts += texts
        return [[t.lower().count(w) + 0.01 for w in ("credit", "farm", "school")] for t in texts]

    def embed_query(self, question):
        return self.embed([question])[0]


def test_an_article_is_found_by_what_it_is_about():
    """ADR-050: for questions that do not ask for articles."""
    keep(work(1, "Farm output", "How a farm grows."), FILLER, BOTH)
    keep(work(2, "FARM OUTPUT"), BOTH)  # the same article in another repository
    m = keep(work(3, "Bank credit"), FILLER)
    e = Meaning()
    [key] = m.about("What does a farm need?", e, 0.61, 4)
    assert key in (text_key(work(1)), text_key(work(2)))
    assert m.about("What does a school need?", e, 0.61, 4) == []
    before = len(e.texts)
    m.about("credit", e, 0.61, 4)
    assert len(e.texts) == before + 1, "the articles keep their vectors"
    assert m.embed_missing(Meaning("m2")) == 3, "another model computes its own"
    assert m.about("credit", Meaning("m2"), 0.61, 4) == [text_key(work(3))]

    [r] = m.open([key, "gone"], [DIGITAL])
    assert r.fulltext["remembered"] and "digital economy" in r.fulltext["passages"][0]["text"]
    assert m.open([key])[0].fulltext["passages"] == []
    assert m.open([key], [["school"]], [DIGITAL[1:]])[0].fulltext["passages"], "the words of the question"


def test_the_memory_never_fails_a_question():
    from app.documents.embeddings import EmbeddingError

    class Down(Meaning):
        def embed(self, texts):
            raise EmbeddingError("down")

    m = keep(work(), BOTH)
    assert about(m, "credit", Down(), 0.61, 4) == []
    assert about(m, "credit", None, 0.61, 4) == about(None, "credit", Meaning(), 0.61, 4) == []
