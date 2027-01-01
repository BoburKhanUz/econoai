"""Open full texts (ADR-032): what may be downloaded, the text of a PDF, the choice of passages.
No network."""

import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from app.connectors import pdf_text
from app.connectors.fulltext import FullTextReader, own_pages, passages
from app.connectors.types import Provenance, Work

PDF = b"%PDF-1.4 test"
TEXT = ["Remittances raise household consumption by 12.5 percent. " * 40]
PROV = Provenance(source="openalex", retrieved_at=datetime(2026, 12, 27, tzinfo=UTC))


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def no_proxy(monkeypatch):
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)


def work(url="https://journal.example.org/a.pdf", **kw):
    return Work(source_id="w1", title="T", pdf_url=url, license="cc-by", provenance=PROV, **kw)


def reader(pages, *, resolve=lambda host: ["93.184.216.34"], text=TEXT, seen=None, **kw):
    """`pages`: url → (status, body, headers)."""

    def handler(req: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(str(req.url))
        status, body, headers = pages.get(str(req.url), (404, b"", {}))
        return httpx.Response(status, content=body, headers=headers)

    async def extract(data):
        return text

    return FullTextReader(
        user_agent="EconoAI/0.1 (test)",
        transport=httpx.MockTransport(handler),
        resolve=resolve,
        extractor=extract,
        **kw,
    )


@pytest.mark.anyio
async def test_reads_an_open_pdf_and_keeps_its_address_and_licence():
    t = await reader({"https://journal.example.org/a.pdf": (200, PDF, {})}).read(work())
    assert t and t.url == "https://journal.example.org/a.pdf" and t.license == "cc-by" and t.pages == TEXT


@pytest.mark.anyio
async def test_robots_txt_is_respected():
    seen: list[str] = []
    pages = {
        "https://journal.example.org/robots.txt": (200, b"User-agent: *\nDisallow: /", {}),
        "https://journal.example.org/a.pdf": (200, PDF, {}),
    }
    assert await reader(pages, seen=seen).read(work()) is None
    assert seen == ["https://journal.example.org/robots.txt"], "the file itself is never requested"
    pages["https://journal.example.org/robots.txt"] = (503, b"", {})
    assert await reader(pages).read(work()) is None, "rules that can not be read are not ignored"


@pytest.mark.anyio
async def test_a_refusal_is_final():
    seen: list[str] = []
    assert await reader({"https://journal.example.org/a.pdf": (403, b"", {})}, seen=seen).read(work()) is None
    assert seen.count("https://journal.example.org/a.pdf") == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "url",
    [
        "http://db/a.pdf",
        "http://localhost/a.pdf",
        "http://127.0.0.1/a.pdf",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/a.pdf",
        "http://2130706433/a.pdf",
        "https://journal.example.org:8000/a.pdf",
        "https://user:pw@journal.example.org/a.pdf",
        "file:///etc/passwd",
        "ftp://journal.example.org/a.pdf",
    ],
)
async def test_internal_addresses_are_never_requested(url):
    seen: list[str] = []
    assert await reader({}, seen=seen).read(work(url)) is None
    assert seen == []


@pytest.mark.anyio
async def test_a_public_name_or_redirect_to_the_internal_network_is_refused():
    seen: list[str] = []
    ok = {"https://journal.example.org/a.pdf": (200, PDF, {})}
    for addresses in (["10.0.0.5"], ["93.184.216.34", "192.168.1.1"], []):
        assert await reader(ok, resolve=lambda h, a=addresses: a, seen=seen).read(work()) is None
    assert seen == []
    moved = {"https://journal.example.org/a.pdf": (302, b"", {"location": "http://127.0.0.1:80/x"})}
    assert await reader(moved, seen=seen).read(work()) is None
    assert not any("127.0.0.1" in u for u in seen)


@pytest.mark.anyio
async def test_not_a_pdf_too_large_or_without_text_is_not_used():
    url = "https://journal.example.org/a.pdf"
    assert await reader({url: (200, b"<html>login</html>", {})}).read(work()) is None
    assert await reader({url: (200, PDF + b"x" * 5000, {})}, max_bytes=1000).read(work()) is None
    assert await reader({url: (200, PDF, {})}, text=["", " 3 "]).read(work()) is None, "a scan"
    assert await reader({url: (200, PDF, {})}, text=["#$%& 12 " * 500]).read(work()) is None, "garbled"
    assert await reader({}).read(work(None)) is None


@pytest.mark.anyio
async def test_zenodo_works_are_read_through_its_api():
    import json

    file = "https://zenodo.org/api/records/7/files/a.pdf/content"
    body = {"metadata": {"access_right": "open", "license": {"id": "cc-by-4.0"}}}
    body["files"] = [{"key": "a.docx", "links": {"self": "x"}}, {"key": "a.pdf", "links": {"self": file}}]
    pages = {"https://zenodo.org/api/records/7": (200, json.dumps(body).encode(), {}), file: (200, PDF, {})}
    t = await reader(pages).read(work("https://zenodo.org/record/7", doi="10.5281/zenodo.7"))
    assert t and t.url == file and t.license == "cc-by-4.0"
    body["metadata"]["access_right"] = "restricted"
    pages["https://zenodo.org/api/records/7"] = (200, json.dumps(body).encode(), {})
    assert await reader(pages).read(work(None, doi="10.5281/zenodo.7")) is None


def pdf_with(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
    return (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
        b"4 0 obj<</Length " + str(len(stream)).encode() + b">>stream\n" + stream + b"\nendstream endobj\n"
        b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
        b"trailer<</Root 1 0 R>>\n%%EOF"
    )


@pytest.mark.anyio
async def test_pdf_text_is_extracted_in_a_separate_process():
    pages = await pdf_text.extract(pdf_with("Real wages fell by 3.4 percent"))
    assert len(pages) == 1 and "Real wages fell by 3.4 percent" in pages[0]
    with pytest.raises(pdf_text.PdfTextError):
        await pdf_text.extract(b"%PDF-1.4 broken")


def test_passages_match_any_language_and_script_and_skip_contents_and_references():
    filler = "Bu bobda umumiy tushunchalar bayon qilinadi va adabiyotlar ko‘rib chiqiladi. " * 9
    result = (
        "Natijalar shuni ko‘rsatdiki, investitsiyalarning o‘sishi yalpi ichki mahsulotni oshiradi. "
        "Koeffitsiyent 0,42 ga teng va statistik ahamiyatli bo‘lib chiqdi, xulosalar shunga tayanadi."
    )
    pages = [
        "Investitsiya va iqtisodiy o‘sish ……………… 12 Investitsiya va xulosa ……………… 45 " * 5,
        filler,
        result,
        "Хорижий инвестициялар иқтисодий ўсишга ижобий таъсир кўрсатади, бу эса ҳудудлар бўйича фарқ қилади. "
        * 2,
        "Adabiyotlar ro‘yxati\n1. Karimov A. Investitsiya va iqtisodiy o‘sish natijalari. Toshkent, 2020. "
        * 3,
    ]
    names = [["investitsiya", "investment"], ["iqtisodiy o‘sish", "economic growth"]]
    found = passages(pages, names)
    assert {p.page for p in found} == {3, 4} and "0,42" in found[0].text
    assert passages([filler], [["inflyatsiya", "inflation"]]) == []


def test_long_text_without_sentences_is_cut():
    found = passages(["investment " * 2000], [["investment"]])
    assert found and all(len(p.text) <= 700 for p in found)


def test_other_articles_of_a_whole_issue_are_not_read_as_this_work():
    issue = [
        "Contents: Exchange rates ... 2; Digital farms ... 4; Tourism ... 6",
        "Exchange rates. Keywords: currency.",
        "The currency fell.",
        "Digital farms. Annotatsiya. Kalit so‘zlar: fermer.",
        "Ключевые слова: фермер. The farms grew.",
        "The conclusion about farms.",
        "Tourism. Keywords: travel.",
        "Visitors came.",
    ]
    assert own_pages(issue, "DIGITAL FARMS") == ["", "", "", *issue[3:6], "", ""]
    assert own_pages(issue, "Another work") == [], "not in this issue"
    single = [issue[3], issue[4], "Tables", "Conclusion"]
    assert own_pages(single, "Whatever the title is") == single


def test_a_passage_with_the_figure_goes_before_one_that_only_states_the_change():
    filler = " The survey was repeated in every region with the same farms and the same questions."
    said = "Results show that digital agriculture raised farm income in the regions studied." + filler * 2
    figure = (
        "Results show that digital agriculture raised farm income by 12.5 percent in two years." + filler * 2
    )
    concepts = [["digital agriculture"], ["farm income"]]
    assert [p.page for p in passages([said, figure], concepts, limit=1)] == [2]


def test_one_passage_is_from_the_conclusion():
    says = "Inflation was discussed and the findings show a significant coefficient of 4.5 percent here. " * 7
    last = (
        "Inflation in the whole model is only assumed to fall, and the policy is read with that in mind. " * 3
    )
    pages = [says, says, says, f"Inflation again.\n5. CONCLUSION\n{last}\nREFERENCES\nInflation study. " * 1]
    found = passages(pages, [["inflation"]])
    assert len(found) == 3 and "only assumed to fall" in found[-1].text and found[-1].page == 4
    # without such a heading the closest parts are kept as they are
    assert [p.page for p in passages([says, says, says, last], [["inflation"]])] == [1, 2, 3]


ISSUE_FILE = "https://journal.example.org/issue.pdf"


def issue_reader(pages=None, **kw):
    from tests.unit.test_collection import ISSUE

    async def extract_issue(data):
        return pages or ISSUE

    return reader({ISSUE_FILE: (200, PDF, {})}, issue_extractor=extract_issue, **kw)


@pytest.mark.anyio
async def test_an_article_is_read_out_of_a_whole_issue_once_for_all_who_wait():
    seen: list[str] = []
    r = issue_reader(seen=seen)
    a, b, nobody = await asyncio.gather(
        *(r.read(work(f"{ISSUE_FILE}#page={n}")) for n in (1, 3, 2)),
    )
    assert seen.count(ISSUE_FILE) == 1, "one download for three questions"
    assert a.url == f"{ISSUE_FILE}#page=1" and "Kooperatsiya" in a.pages[0]
    assert b.pages[:2] == ["", ""] and b.pages[2].startswith("ЦИФРОВЫЕ"), "page numbers of the file"
    assert nobody is None, "no article begins on that page"
    [p, *_] = passages(b.pages, [["мобильный банкинг"]])
    assert p.page >= 3 and "банкинг" in p.text


@pytest.mark.anyio
async def test_a_slow_issue_is_not_waited_for_but_its_reading_goes_on():
    released = asyncio.Event()
    r = issue_reader(timeout_seconds=0.05)
    read_now, stored = r._extract_issue, []

    async def slow(data):
        await released.wait()
        return await read_now(data)

    async def store(key, text):
        stored.append(text.url)

    r._extract_issue, r._store = slow, store
    assert await r.read(work(f"{ISSUE_FILE}#page=1")) is None
    released.set()
    await asyncio.gather(*r._issues.values())
    assert stored == [f"{ISSUE_FILE}#page={n}" for n in (1, 3, 5)], "ready for the next question"
    await asyncio.sleep(0)
    assert r._issues == {}


def test_late_parts_of_an_article_are_counted_from_its_own_first_page():
    own = [
        "Adabiyotlar\nRaqamli bank xizmatlari haqida oldingi tadqiqotlar. " + "Bank xizmatlari qulay. " * 20
    ]
    own += ["Raqamli bank xizmatlari daromadni 12,5 foiz oshirdi. " * 6]
    found = passages([""] * 900 + own, [["bank xizmatlari"]])
    assert {p.page for p in found} == {901, 902}, "its first page is not the end of a 902-page work"
