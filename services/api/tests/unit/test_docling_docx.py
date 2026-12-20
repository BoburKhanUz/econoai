"""Real Docling parse of a synthetic DOCX (P1-3). Runs only where the `docs` extra is installed."""

import pytest

from app.documents.chunker import chunk_blocks
from app.documents.parser import parse_pdf
from tests.docx_sample import sample_docx

pytestmark = pytest.mark.docling


def test_docling_extracts_headings_text_and_table_from_docx(tmp_path):
    pytest.importorskip("docling")
    path = tmp_path / "maqola.docx"
    path.write_bytes(sample_docx())
    parsed = parse_pdf(path)
    assert parsed.pages == 0  # a Word file has no pages: citations then show no page number
    assert {b.kind for b in parsed.blocks} >= {"heading", "text", "table"}
    assert all(b.page is None for b in parsed.blocks)
    table = next(b for b in parsed.blocks if b.kind == "table")
    assert "0,25" in table.text and "Inflyatsiya" in table.text
    text = " ".join(b.text for b in parsed.blocks).replace("‘", "'").replace("’", "'")
    assert "Hausman" in text and "g'alla" in text and "o'tkazmalari" in text
    chunks = chunk_blocks(parsed.blocks)
    assert {"Kirish", "Metodologiya"} <= {c.heading for c in chunks}
