from app.documents.chunker import Block, chunk_blocks, normalize_for_search


def test_headings_label_chunks_and_tables_stand_alone():
    blocks = [
        Block("heading", "1. Kirish", 1),
        Block("text", "Birinchi paragraf.", 1),
        Block("text", "Ikkinchi paragraf.", 2),
        Block("table", "| a | b |\n|---|---|\n| 1 | 2 |", 2),
        Block("heading", "2. Xulosa", 3),
        Block("text", "Yakun.", 3),
    ]
    chunks = chunk_blocks(blocks, max_chars=1000)
    assert [(c.kind, c.heading, c.page_from, c.page_to) for c in chunks] == [
        ("text", "1. Kirish", 1, 2),
        ("table", "1. Kirish", 2, 2),
        ("text", "2. Xulosa", 3, 3),
    ]
    assert chunks[0].content == "Birinchi paragraf.\nIkkinchi paragraf."


def test_long_text_is_split_with_overlap_at_sentence_boundaries():
    text = " ".join(f"Gap raqami {i} shu yerda tugaydi." for i in range(200))
    chunks = chunk_blocks([Block("text", text, 5)], max_chars=500, overlap=100)
    assert len(chunks) > 5
    assert all(len(c.content) <= 500 for c in chunks)
    assert all(c.page_from == 5 for c in chunks)
    assert chunks[1].content[:20] in chunks[0].content  # overlap carries context


def test_empty_blocks_produce_nothing():
    assert chunk_blocks([Block("text", "   ", 1), Block("heading", "Faqat sarlavha", 1)]) == []


def test_normalize_unifies_uzbek_apostrophes():
    variants = ["O‘zbekiston", "O'zbekiston", "Oʻzbekiston", "O`zbekiston", "O’zbekiston"]
    assert {normalize_for_search(v) for v in variants} == {"ozbekiston"}


def test_promote_headings_only_short_unpunctuated_lines_before_body():
    from app.documents.chunker import promote_headings

    blocks = [
        Block("heading", "Sarlavha", 1),
        Block("text", "Kirish", 1),
        Block("text", "Bu odatiy paragraf, u nuqta bilan tugaydi.", 1),
        Block("text", "Qisqa gap tugadi.", 1),
        Block("text", "2.1 Ma’lumotlar", 2),
        Block("table", "| a |", 2),
        Block("text", "kichik harf bilan boshlangan", 2),
        Block("text", "Oxirgi qator", 2),
    ]
    out = promote_headings(blocks)
    assert [b.kind for b in out] == ["heading", "heading", "text", "text", "heading", "table", "text", "text"]
    assert [b.text for b in out] == [b.text for b in blocks]
