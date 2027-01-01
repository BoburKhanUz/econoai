"""Reading a journal's OAI-PMH list (ADR-039)."""

from pathlib import Path

import httpx
import pytest

from app.journals.oai import (
    JOURNALS,
    HarvestError,
    Journal,
    author_name,
    pages,
    parse_page,
    registered_dois,
)
from app.journals.service import index_text, names_text, term_query

XML = (Path(__file__).resolve().parents[1] / "fixtures" / "connectors" / "journal_oai.xml").read_text()
JOURNAL = Journal("j", "Jurnal", "https://journal.example/oai", 2.0)
EMPTY = '<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><responseDate>t</responseDate>{}</OAI-PMH>'


def test_records():
    page = parse_page(XML)
    ours, russian, gone = page.records
    assert (page.total, page.token, page.responded_at) == (4, "next-page", "2026-12-29T10:00:00Z")
    assert ours.title.startswith("Elektron tijoratda"), "«de» is not a title"
    assert ours.authors == ["Dilnoza Karimovna Nazarboyeva", "O‘ktam Sattorov"]
    assert ours.abstract and ours.abstract.startswith("Maqolada") and "bojxona" in ours.body
    assert (ours.year, ours.doi, ours.license) == (2023, "10.55555/j/vol1_iss10/a7", "CC BY 4.0")
    assert ours.pdf_url == "https://journal.example/index.php/J/article/download/7/9"
    assert russian.license is None and russian.pdf_url is None, "no open licence: the text is not read"
    assert russian.url and russian.abstract is None
    assert gone.deleted and gone.oai_id == "oai:ojs:article/9"


def test_a_licence_stated_on_the_site_of_the_journal():
    ours, silent, _ = parse_page(XML, "CC BY-NC-SA 4.0").records
    assert ours.license == "CC BY 4.0", "the record's own comes first"
    assert silent.license == "CC BY-NC-SA 4.0"
    assert silent.pdf_url == "https://journal.example/index.php/J/article/download/8/10"
    journal = Journal("j", "Jurnal", "https://journal.example/oai", 0, licence="CC BY 4.0")
    [page] = pages(journal, client([httpx.Response(200, text=XML.replace(">next-page<", "><"))], []))
    assert [r.license for r in page.records] == ["CC BY 4.0", "CC BY 4.0", None]


def test_the_list_of_journals():
    for j in JOURNALS.values():
        assert j.delay_seconds >= 2 and len(j.key) == 3 and j.name
        assert j.site == "infocom" or j.oai_url.endswith("/oai")
        assert not j.licence or j.licence.startswith("CC ")


def test_broken_characters_and_answers_that_are_not_lists():
    assert len(parse_page(XML.replace("bojxona", "boj\x0bxona\x01")).records) == 3
    assert parse_page(EMPTY.format('<error code="noRecordsMatch">-</error>')).records == []
    for bad in ("<html>", "<!DOCTYPE html><html></html>", EMPTY.format('<error code="badVerb">x</error>')):
        with pytest.raises(HarvestError):
            parse_page(bad)


def test_names():
    assert author_name("Sharipov , Karim  Aliyevich") == "Karim Aliyevich Sharipov"
    assert author_name("Sharipov Karim") == "Sharipov Karim" and author_name("Karim, ") == "Karim"


def client(answers: list[httpx.Response], asked: list[dict]) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        asked.append(dict(req.url.params))
        return answers[len(asked) - 1]

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_pages_follow_the_token_politely_and_try_again():
    asked, slept = [], []
    last = XML.replace(">next-page<", "><")
    answers = [httpx.Response(200, text=XML), httpx.Response(503), httpx.Response(200, text=last)]
    got = list(pages(JOURNAL, client(answers, asked), since="2026-12-01T00:00:00Z", sleep=slept.append))
    assert len(got) == 2 and slept == [2.0, 6.0]
    assert asked[0] == {"verb": "ListRecords", "metadataPrefix": "oai_dc", "from": "2026-12-01T00:00:00Z"}
    assert asked[1] == asked[2] == {"verb": "ListRecords", "resumptionToken": "next-page"}


def test_a_refusal_is_not_asked_again():
    asked: list[dict] = []
    with pytest.raises(HarvestError, match="403"):
        list(pages(JOURNAL, client([httpx.Response(403)], asked), sleep=lambda s: None))
    assert len(asked) == 1


def test_registered_dois_of_a_publisher():
    full = {"message": {"items": [{"DOI": f"10.1/A{i}"} for i in range(1000)], "next-cursor": "c2"}}
    last = {"message": {"items": [{"DOI": "10.1/z"}], "next-cursor": "c3"}}
    asked, slept = [], []
    answers = [httpx.Response(429), httpx.Response(200, json=full), httpx.Response(200, json=last)]
    got = registered_dois("10.1", client(answers, asked), sleep=slept.append)
    assert len(got) == 1001 and "10.1/a7" in got and asked[2]["cursor"] == "c2" and slept == [0, 5, 0]
    with pytest.raises(HarvestError):
        registered_dois("10.1", client([httpx.Response(429)] * 6, []), sleep=lambda s: None)


def test_words_for_the_index():
    assert index_text("Иқтисодий ўсиш va E-tijorat") == index_text("Iqtisodiy o‘sish va e-tijorat")
    assert index_text("o‘sish, ta’sir") == "osish tasir"
    assert term_query("soliq rag‘batlari") == "soliq:* & ragba:*"
    assert term_query("pul o‘tkazmalari") == "otkaz:* & pul:*"
    assert term_query("va") is None and term_query("?!") is None
    assert names_text(["Нилуфар Саидова"]) == names_text(["Nilufar Saidova"])
