import uuid

from app.documents.qa import answer_check, build_messages, cited_numbers, page_label, source_out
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


def test_cited_numbers_understand_lists_and_ranges():
    assert cited_numbers("a [1, 3] b [2–3] c [4-5]", 4) == [1, 2, 3, 4]


def test_answer_check_flags_invented_markers_and_numbers():
    contexts = ["YaIM o‘sishi 5,6 foizni tashkil etdi.", "Inflyatsiya 9.8 foiz.", "Savol: 2024 yil"]
    ok = answer_check("YaIM 5,6 foizga o‘sdi [1]; inflyatsiya 9.8 foiz [2] (2024).", 2, contexts)
    assert ok["cited"] == [1, 2] and ok["uncited"] is False and ok["invalid_markers"] == []
    assert ok["numbers"]["unverified"] == []
    bad = answer_check("YaIM 7,2 foizga o‘sdi [1]. Boshqa manba [3].", 2, contexts)
    assert bad["invalid_markers"] == ["[3]"] and bad["numbers"]["unverified"] == ["7,2"]
    none = answer_check("Javob [9].", 2, contexts)
    assert none["cited"] == [] and none["uncited"] is True and none["invalid_markers"] == ["[9]"]
