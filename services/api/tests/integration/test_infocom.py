"""The journal «Raqamli iqtisodiyot» read from its issue pages (ADR-046). Everything here is made up."""

import json

import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.connectors.fulltext import FullTextReader
from app.connectors.types import SearchQuery
from app.db.models import JournalArticle
from app.journals.oai import JOURNALS, HarvestError
from app.journals.service import find, harvest

pytestmark = pytest.mark.integration
JOURNAL = JOURNALS["rit"]


def page(**props):
    data = json.dumps({"props": {"pageProps": props}})
    return f'<html><script id="__NEXT_DATA__" type="application/json">{data}</script></html>'


def article(n, **kw):
    return {
        "id": n,
        "author": '["Karimov Anvar Salimovich,Usmonova Barno Aliyevna"]',
        "title": "RAQAMLI TO‘LOVLARNING  KICHIK BIZNESGA TA’SIRI",
        "description": "<p>Maqolada raqamli to‘lovlarning daromadga ta’siri tahlil qilingan.</p> " * 2,
        "keys": '["raqamli to‘lov; kichik biznes, daromad"]',
        "file": "https://api.infocom.uz/storage/magazines/articles/1. Karimov – TO‘LOV.pdf",
        "is_paid": 0,
    } | kw


LIST = page(magazinesData={"magazines": [{"id": 21}, {"id": 16}]})
ISSUE = page(
    magazineDetail={
        "magazine": {"id": 21, "created_at": "2025, Dekabr"},
        "article_category_with_articles": [
            {"articles": [article(1), article(2, is_paid=1), article(3, title="test")]},
            {"articles": [article(4, file="https://elsewhere.example/a.pdf"), article(5, file=None)]},
        ],
    }
)
WHOLE = page(
    magazineDetail={"magazine": {"created_at": "Dekabr, 2024"}, "article_category_with_articles": []}
)


@pytest.fixture
def sessions(migrated_db):
    def clear():
        with migrated_db.begin() as c:
            c.execute(text("TRUNCATE journal_articles, journal_harvests"))

    clear()
    yield sessionmaker(bind=migrated_db)
    clear()


def run(sessions, site, waits=None):
    def handler(req):
        answer = site[req.url.path]
        return answer if isinstance(answer, httpx.Response) else httpx.Response(200, text=answer)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    return harvest(JOURNAL, sessions, client, sleep=(waits if waits is not None else []).append)


def test_articles_of_every_issue_are_saved_and_found(sessions):
    waits = []
    site = {"/magazine-releases": LIST, "/magazine/21": ISSUE, "/magazine/16": WHOLE}
    assert run(sessions, site, waits).saved == 4  # a title of one word is a test entry
    assert waits == [2.0, 2.0], "one request at a time"
    assert run(sessions, site).saved == 4
    with sessions() as db:
        rows = {r.id: r for r in db.scalars(select(JournalArticle))}
        assert len(rows) == 4, "nothing is stored twice"
        total, [w, *_] = find(db, SearchQuery(text="digital payments", terms_uz=["raqamli to‘lov"]))
    assert rows["rit:1"].pdf_url == (
        "https://api.infocom.uz/storage/magazines/articles/1.%20Karimov%20%E2%80%93%20TO%E2%80%98LOV.pdf"
    )
    # A paid article, a file of another site and no file: only the description.
    assert [rows[f"rit:{n}"].pdf_url for n in (2, 4, 5)] == [None, None, None]
    assert total == 4 and w.venue == "Raqamli iqtisodiyot" and w.year == 2025
    assert w.title == "RAQAMLI TO‘LOVLARNING KICHIK BIZNESGA TA’SIRI" and w.abstract.startswith("Maqolada")
    assert [a.name for a in w.authors] == ["Karimov Anvar Salimovich", "Usmonova Barno Aliyevna"]
    assert w.url.startswith("https://infocom.uz/magazine-article-detail/")
    assert w.provenance.request_url == w.url and w.license is None
    assert FullTextReader.readable(w) == (w.pdf_url is not None)


def test_a_closed_or_changed_site_stops_the_harvest_and_keeps_what_was_saved(sessions):
    to_login = httpx.Response(307, headers={"location": "https://infocom.uz/auth"})
    site = {"/magazine-releases": LIST, "/magazine/21": ISSUE, "/magazine/16": to_login, "/auth": "<html/>"}
    with pytest.raises(HarvestError, match="ochiq emas"):
        run(sessions, site)
    with sessions() as db:
        assert len(db.scalars(select(JournalArticle.id)).all()) == 4
    for changed in (
        "<html>yangi sayt</html>",
        page(magazinesData=None),
        page(magazinesData={"magazines": [1]}),
    ):
        with pytest.raises(HarvestError, match="o‘zgargan"):
            run(sessions, {"/magazine-releases": changed})
    with pytest.raises(HarvestError, match="o‘zgargan"):
        run(sessions, site | {"/magazine/21": page(magazineDetail={"magazine": {}})})
