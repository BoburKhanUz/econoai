"""Harvested journals on real PostgreSQL (ADR-039): saving, searching, and the command."""

from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from app import cli
from app.connectors.service import search_source
from app.connectors.types import SearchQuery
from app.connectors.uz_journals import UzJournalsConnector
from app.db.models import ConnectorCache, JournalArticle, JournalHarvest
from app.journals import oai
from app.journals.oai import Journal
from app.journals.service import harvest

pytestmark = pytest.mark.integration
XML = (Path(__file__).resolve().parents[1] / "fixtures" / "connectors" / "journal_oai.xml").read_text()
LAST = XML.replace(">next-page<", "><")
JOURNAL = Journal("j", "Sinov jurnali", "https://journal.example/oai", 0)


@pytest.fixture
def sessions(migrated_db):
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE journal_articles, journal_harvests, connector_cache"))
    yield sessionmaker(bind=migrated_db)
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE journal_articles, journal_harvests"))


def run(sessions, *answers: httpx.Response, asked: list | None = None, **kw):
    left = list(answers)

    def handler(req: httpx.Request) -> httpx.Response:
        if asked is not None:
            asked.append(dict(req.url.params))
        return left.pop(0)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return harvest(JOURNAL, sessions, client, sleep=lambda s: None, **kw)


def ok(body: str) -> httpx.Response:
    return httpx.Response(200, text=body)


def test_harvest_twice_saves_once_and_removes_deleted(sessions):
    with sessions() as db:
        other = {"title_text": "", "body_text": "", "author_text": "", "authors": [], "title": "Eski"}
        db.add(JournalArticle(id="j:oai:ojs:article/9", journal="j", retrieved_at=func.now(), **other))
        db.commit()
    first = run(sessions, ok(LAST))
    assert (first.saved, first.removed) == (2, 1)
    asked: list[dict] = []
    run(sessions, ok(LAST.replace("Elektron tijoratda", "Elektron savdoda")), asked=asked)
    assert asked[0]["from"] == "2026-12-29T10:00:00Z", "only what changed since the last time"
    with sessions() as db:
        titles = db.scalars(select(JournalArticle.title).order_by(JournalArticle.id)).all()
    assert len(titles) == 2 and titles[0].startswith("Elektron savdoda")
    run(sessions, ok(LAST), asked=asked, full=True)
    assert "from" not in asked[1]


def test_an_interrupted_harvest_keeps_its_pages_and_starts_over(sessions):
    with pytest.raises(oai.HarvestError):
        run(sessions, ok(XML), httpx.Response(403))
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(JournalArticle)) == 2
        assert db.get(JournalHarvest, "j") is None


def test_a_doi_that_does_not_open_is_not_shown(sessions):
    journal = Journal("j", "Sinov jurnali", "https://journal.example/oai", 0, "10.55555")
    doi = "10.55555/j/vol1_iss10/a7"
    for known, expected in ((set(), None), ({doi}, doi)):
        client = httpx.Client(transport=httpx.MockTransport(lambda req: ok(LAST)))
        harvest(journal, sessions, client, registered=known, full=True)
        with sessions() as db:
            assert db.get(JournalArticle, "j:oai:ojs:article/7").doi == expected


async def ask(sessions, **q):
    conn = UzJournalsConnector(user_agent="t", sessions=sessions)
    page, _ = await search_source(conn, SearchQuery(**q), session_factory=sessions, ttl_hours=72)
    return page


@pytest.mark.anyio
async def test_search(sessions, monkeypatch):
    monkeypatch.setitem(oai.JOURNALS, "j", JOURNAL)
    empty = await ask(sessions, text="tax incentives")
    assert empty.status == "not_configured" and "harvest-journals" in empty.detail
    run(sessions, ok(LAST))

    page = await ask(sessions, text="tax incentives", terms_uz=["Солиқ рағбати", "turizmni rivojlantirish"])
    assert page.status == "ok" and page.total == 1
    [w] = page.works
    assert w.venue == "Sinov jurnali" and w.license == "CC BY 4.0"
    assert w.url == "https://doi.org/10.55555/j/vol1_iss10/a7"
    assert w.provenance.source == "uz_journals" and not w.provenance.is_sample
    assert "verb=GetRecord" in w.provenance.request_url and "article%2F7" in w.provenance.request_url
    assert (await ask(sessions, text="развитие туризма")).total == 1, "titles in Cyrillic are found"
    assert (await ask(sessions, text="elektron tijorat", year_from=2024)).works == []
    assert (await ask(sessions, text="e-tijorat")).total == 1, "written another way"
    assert (await ask(sessions, text="bojxona")).total == 1, "keywords are searched"
    assert (await ask(sessions, text="de")).works == [], "nothing to look for"
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(ConnectorCache)) == 0, "always the newest"


@pytest.mark.anyio
async def test_author_search(sessions):
    run(sessions, ok(LAST))
    page = await ask(
        sessions, text="muallif", author_surnames=["Nazarboyeva", "Назарбоева"], author_firsts=["Dilnoza"]
    )
    assert [w.authors[0].name for w in page.works] == ["Dilnoza Karimovna Nazarboyeva"]
    page = await ask(sessions, text="muallif", author_surnames=["Saidova"], author_firsts=["Nilufar"])
    assert [w.authors[0].name for w in page.works] == ["Нилуфар Саидова"]


def test_command(sessions, monkeypatch, capsys):
    assert cli.main(["harvest-journals", "--journal", "yoq"]) == 2
    monkeypatch.setattr(oai, "JOURNALS", {"j": JOURNAL})
    monkeypatch.setattr("app.cli.get_sessionmaker", lambda: sessions)
    real = httpx.Client
    answers = httpx.MockTransport(lambda req: ok(LAST))
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=answers, **kw))
    assert cli.main(["harvest-journals"]) == 0
    assert "Tayyor: 2 ta maqola saqlandi, 0 tasi olib tashlandi" in capsys.readouterr().out
