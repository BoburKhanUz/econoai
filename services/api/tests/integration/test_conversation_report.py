"""Word report of a chat conversation (ADR-031) on real PostgreSQL: recorded statistics and search responses,
fake language model, no network."""

import io

import docx
import pytest

from tests.integration import test_chat_data as data
from tests.integration import test_chat_tools as tools
from tests.integration.test_chat_data import env as data_env  # noqa: F401 -- fixture
from tests.integration.test_chat_tools import conversation, env, turn  # noqa: F401 -- fixture
from tests.integration.test_documents import login

pytestmark = pytest.mark.integration


def report(c, conv, **body):
    return c.post(f"/api/reports/conversations/{conv}", json=body)


def read(response):
    assert response.status_code == 200, response.text
    d = docx.Document(io.BytesIO(response.content))
    cells = [cell.text for t in d.tables for row in t.rows for cell in row.cells]
    return d, "\n".join([p.text for p in d.paragraphs] + cells)


def test_computed_answer_has_tables_chart_and_publisher(data_env):  # noqa: F811
    c = data.client(data.Model())
    conv = conversation(c)
    turn(c, conv, "O‘zbekistonda inflyatsiyani 3 yilga prognoz qil")
    r = report(c, conv)
    d, text = read(r)
    assert "filename*=UTF-8''" in r.headers["content-disposition"]
    assert "1. O‘zbekistonda inflyatsiyani 3 yilga prognoz qil" in text
    assert "Prognoz jadvalda ko‘rsatilgan." in text and "World Bank" in text
    assert d.tables and d.inline_shapes  # computed tables and the chart


def test_search_and_plain_answers(env):  # noqa: F811
    m = tools.Model(route=tools.SEARCH, answer="Pul o‘tkazmalari iste’molni oshiradi [1]. Soni 987654 [99].")
    c = tools.client(m)
    conv = conversation(c)
    _, ev = turn(c, conv, "Pul o‘tkazmalari haqida olimlar nima deydi?")
    work = dict(ev)["tool_data"]["data"]["works"][0]["work"]
    m.route, m.answer = '{"tool": "chat"}', "Panel — bir necha obyekt va davr."
    turn(c, conv, "Panel ma’lumot nima?")

    _, apa = read(report(c, conv))
    assert "2. Panel ma’lumot nima?" in apa and "manbasiz, raqam va faktlar tekshirilmagan" in apa
    assert "oshiradi [1]" not in apa  # (Author, year)
    assert "[99]" in apa and "987654" in apa and "Tekshiruv: havolalar" not in apa  # problems stay visible
    assert work["title"] in apa and work["doi"] in apa
    others = [w["work"]["title"] for w in dict(ev)["tool_data"]["data"]["works"][1:]]
    assert not any(t in apa for t in others)  # only what the answer cites
    _, gost = read(report(c, conv, style="gost"))
    assert "oshiradi [1]" in gost


def test_document_answer_names_the_parts_and_forgets_deleted_ones(env):  # noqa: F811
    c = tools.client(tools.Model(answer="Hujjatda shunday [1]."))
    doc = tools.ready_document(env, c)
    conv = conversation(c)
    _, ev = turn(c, conv, "Pul o‘tkazmalari iste’molga qanday ta’sir qiladi?", document_ids=[doc])
    source = dict(ev)["tool_data"]["data"]["sources"][0]
    _, text = read(report(c, conv))
    assert f"[1] «{source['document_title']}»" in text and "Hujjatda shunday [1]." in text
    assert c.delete(f"/api/documents/{doc}").status_code == 204
    _, text = read(report(c, conv))
    assert "[1] hujjat o‘chirilgan" in text and source["document_title"] not in text


def test_one_answer_with_its_question_and_only_its_sources(env):  # noqa: F811
    m = tools.Model(route=tools.SEARCH, answer="Birinchi xulosa [1].")
    c = tools.client(m)
    conv = conversation(c)
    turn(c, conv, "Pul o‘tkazmalari haqida olimlar nima deydi?")
    m.answer = "Ikkinchi xulosa [2]."
    _, ev = turn(c, conv, "Yana maqolalar top")
    works = [w["work"]["title"] for w in dict(ev)["tool_data"]["data"]["works"]]
    r = report(c, conv, message_id=dict(ev)["saved"]["message_id"], style="gost")
    d, text = read(r)
    assert (
        d.paragraphs[0].text == "Yana maqolalar top"
        and "Yana_maqolalar_top" in r.headers["content-disposition"]
    )
    assert "1. Yana maqolalar top" in text and "olimlar" not in text and "Birinchi xulosa" not in text
    # The only source of this answer is number 1 in its list.
    assert "Ikkinchi xulosa [1]." in text and works[1] in text and works[0] not in text


def test_one_answer_of_a_computed_table(data_env):  # noqa: F811
    c = data.client(data.Model())
    conv = conversation(c)
    _, ev = turn(c, conv, "O‘zbekistonda inflyatsiyani 3 yilga prognoz qil")
    d, text = read(report(c, conv, message_id=dict(ev)["saved"]["message_id"]))
    assert d.tables and d.inline_shapes and "World Bank" in text


def test_one_answer_refusals(env):  # noqa: F811
    m = tools.Model(answer="Uzun javob matni")
    c = tools.client(m)
    conv, second = conversation(c), conversation(c)
    _, ev = turn(c, conv, "Savol", tool="chat")
    events = dict(ev)
    answer, question = events["saved"]["message_id"], events["turn"]["user_message_id"]
    assert report(c, second, message_id=answer).status_code == 404  # another conversation's answer
    assert report(c, conv, message_id=question).status_code == 404
    assert report(c, conv, message_id=10**12).status_code == 404
    assert report(login("d2@uni.uz"), conv, message_id=answer).status_code == 404
    m.provider.fail_after = 4
    _, ev = turn(c, conv, "Ikkinchi savol", tool="chat")
    r = report(c, conv, message_id=dict(ev)["saved"]["message_id"])
    assert r.status_code == 422 and "tugallanmagan" in r.json()["detail"]


def test_refusals(env):  # noqa: F811
    c = tools.client(tools.Model())
    conv = conversation(c)
    empty = report(c, conv)
    assert empty.status_code == 422 and "tugallangan javob yo‘q" in empty.json()["detail"]
    assert report(login("d2@uni.uz"), conv).status_code == 404
    # A client cannot send a ready "AI answer" to the ordinary report.
    forged = {"kind": "answer", "heading": "h", "text": "t", "label": "l"}
    assert c.post("/api/reports/docx", json={"title": "T", "sections": [forged]}).status_code == 422
