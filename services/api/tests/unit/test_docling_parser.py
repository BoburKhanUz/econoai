"""Real Docling parse of a synthetic test PDF. Runs only where the `docs` extra is installed (worker image,
the CI documents job, or `uv sync --extra docs`)."""

from pathlib import Path

import pytest

from app.documents.chunker import chunk_blocks
from app.documents.parser import parse_pdf

# Deselected by default (pyproject addopts). The docling import happens inside the test, so collecting
# this module without the `docs` extra produces no skip.
pytestmark = pytest.mark.docling

PDF = Path(__file__).resolve().parents[1] / "fixtures" / "documents" / "test_uz_2pages.pdf"


def test_docling_extracts_text_tables_and_pages():
    pytest.importorskip("docling")
    parsed = parse_pdf(PDF)
    assert parsed.pages == 2
    kinds = {b.kind for b in parsed.blocks}
    assert {"heading", "text", "table"} <= kinds
    table = next(b for b in parsed.blocks if b.kind == "table")
    assert "0,25" in table.text and table.page == 2
    text = " ".join(b.text for b in parsed.blocks)
    assert "Hausman" in text
    # Uzbek o‘/g‘ survive (Docling normalizes the apostrophe variant)
    assert "o'tkazmalari" in text.replace("‘", "'") and "g'alla" in text.replace("‘", "'")
    chunks = chunk_blocks(parsed.blocks)
    assert {c.page_from for c in chunks} >= {1, 2}
    # section titles end up as chunk headings, so answers can point to a section as well as a page
    assert {"Kirish", "Metodologiya"} <= {c.heading for c in chunks}
    assert next(c for c in chunks if c.kind == "table").page_from == 2
