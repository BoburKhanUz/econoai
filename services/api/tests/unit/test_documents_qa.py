import uuid

from app.documents.qa import build_messages, cited_numbers, page_label, source_out
from app.documents.service import Retrieved


def hit(**kw):
    base = dict(
        chunk_id=1,
        document_id=uuid.uuid4(),
        document_title="Maqola",
        heading="Natijalar",
        content="Matn " * 100,
        page_from=3,
        page_to=3,
        kind="text",
        score=0.1,
    )
    return Retrieved(**{**base, **kw})


def test_page_labels():
    assert page_label(hit()) == "3-bet"
    assert page_label(hit(page_to=4)) == "3–4-betlar"
    assert page_label(hit(page_from=None, page_to=None)) == ""


def test_source_excerpt_is_trimmed():
    s = source_out(2, hit())
    assert s["n"] == 2 and s["excerpt"].endswith("…") and len(s["excerpt"]) <= 301


def test_prompt_numbers_sources_and_omits_missing_parts():
    msgs = build_messages(
        "Savol?", [hit(), hit(heading="", page_from=None, page_to=None, document_title="B")]
    )
    assert msgs[0].role == "system" and "[n]" not in msgs[0].content
    assert "[1] «Maqola», bo‘lim: Natijalar, 3-bet" in msgs[1].content
    assert "[2] «B»\n" in msgs[1].content and msgs[1].content.endswith("Savol: Savol?")


def test_cited_numbers_ignore_out_of_range():
    assert cited_numbers("a [2] b [1] c [2] d [7] e [0]", 3) == [1, 2]
