"""OCR only when needed (ADR-020): the decision logic of parse_pdf, without Docling. The text-layer check and
the conversion are replaced by fakes; the real OCR run is in test_docling_ocr.py (`-m docling`)."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.documents import parser
from app.documents.chunker import Block
from app.documents.parser import OcrConfig, OcrUnavailable, PageText, ParsedDocument

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "documents"
TEXT_PDF = FIXTURES / "test_uz_2pages.pdf"
SCANNED_PDF = FIXTURES / "scanned_uz_2pages.pdf"


class Calls(list):
    state: dict


@pytest.fixture
def calls(monkeypatch):
    """Records every conversion: None = without OCR, OcrConfig = with OCR."""
    log = Calls()
    state = {"blocks_without_ocr": [Block("text", "matn", 1)]}

    def fake_convert(path, ocr):
        log.append(ocr)
        blocks = state["blocks_without_ocr"] if ocr is None else [Block("text", "Iqtisodiyot 2025", 1)]
        return ParsedDocument(pages=2, blocks=list(blocks))

    monkeypatch.setattr(parser, "_convert", fake_convert)
    log.state = state
    return log


def _layer(monkeypatch, pages):
    monkeypatch.setattr(parser, "inspect_text_layer", lambda path: pages)


def test_scanned_and_textless_pages():
    layer = [PageText(1, 500, False), PageText(2, 0, True), PageText(3, 5, True), PageText(4, 0, False)]
    assert parser.scanned_pages(layer, 20) == [2, 3]  # page 4: blank (no image) is not a scan
    assert parser.textless_pages(layer, 20) == [2, 3, 4]
    assert parser.scanned_pages(layer, 0) == []


def test_text_pdf_is_converted_once_without_ocr(monkeypatch, calls):
    _layer(monkeypatch, [PageText(1, 800, True), PageText(2, 900, False)])  # a figure does not mean a scan
    parsed = parser.parse_pdf(TEXT_PDF, ocr=True)
    assert calls == [None] and parsed.ocr_pages == []


def test_scanned_pdf_is_converted_with_ocr_only(monkeypatch, calls):
    _layer(monkeypatch, [PageText(1, 0, True), PageText(2, 3, True)])
    parsed = parser.parse_pdf(SCANNED_PDF, ocr=True)
    assert calls == [OcrConfig("tesseract", ("uzb", "uzb_cyrl", "rus", "eng"))]
    assert parsed.ocr_pages == [1, 2] and parsed.blocks[0].text == "Iqtisodiyot 2025"


def test_mixed_pdf_reports_only_the_scanned_pages(monkeypatch, calls):
    _layer(monkeypatch, [PageText(1, 1200, False), PageText(2, 0, True), PageText(3, 700, True)])
    assert parser.parse_pdf(SCANNED_PDF, ocr=True).ocr_pages == [2]
    assert len(calls) == 1 and calls[0] is not None


def test_ocr_disabled_never_inspects_or_ocrs(monkeypatch, calls):
    def boom(path):
        raise AssertionError("text layer must not be checked when OCR is off")

    monkeypatch.setattr(parser, "inspect_text_layer", boom)
    assert parser.parse_pdf(SCANNED_PDF, ocr=False).ocr_pages == []
    assert calls == [None]


def test_docx_is_never_ocrd(monkeypatch, calls, tmp_path):
    from tests.docx_sample import sample_docx

    docx = tmp_path / "a.docx"
    docx.write_bytes(sample_docx())
    monkeypatch.setattr(parser, "inspect_text_layer", lambda p: pytest.fail("DOCX has no PDF text layer"))
    parser.parse_pdf(docx, ocr=True)
    assert calls == [None]


def test_no_text_and_no_image_falls_back_to_ocr(monkeypatch, calls):
    # Text drawn as vector outlines: no text layer, no image; the plain conversion finds nothing.
    _layer(monkeypatch, [PageText(1, 0, False), PageText(2, 400, False)])
    calls.state["blocks_without_ocr"] = []
    parsed = parser.parse_pdf(TEXT_PDF, ocr=True)
    assert calls[0] is None and calls[1] is not None and parsed.ocr_pages == [1]


def test_empty_result_with_full_text_layer_is_not_ocrd(monkeypatch, calls):
    _layer(monkeypatch, [PageText(1, 400, False)])
    calls.state["blocks_without_ocr"] = []
    assert parser.parse_pdf(TEXT_PDF, ocr=True).blocks == []
    assert calls == [None]


def test_unreadable_text_layer_converts_without_ocr_first(monkeypatch, calls):
    def broken(path):
        raise ValueError("pdfium cannot open it")

    monkeypatch.setattr(parser, "inspect_text_layer", broken)
    assert parser.parse_pdf(TEXT_PDF, ocr=True).ocr_pages == []
    assert calls == [None]
    calls.state["blocks_without_ocr"] = []
    calls.clear()
    assert parser.parse_pdf(TEXT_PDF, ocr=True).ocr_pages == [1, 2]  # nothing found: every page is OCR'd
    assert calls[0] is None and calls[1] is not None


def test_engine_and_languages_come_from_settings(monkeypatch, calls):
    monkeypatch.setenv("DOCS_OCR_ENGINE", "rapidocr")
    monkeypatch.setenv("DOCS_OCR_LANGS", " iso:uz , ")
    monkeypatch.setenv("DOCS_OCR_MIN_CHARS", "100")
    _layer(monkeypatch, [PageText(1, 60, True)])  # below the raised threshold: a scan
    assert parser.parse_pdf(SCANNED_PDF, ocr=True).ocr_pages == [1]
    assert calls == [OcrConfig("rapidocr", ("iso:uz",))]


def test_ocr_defaults():
    s = Settings(_env_file=None)
    assert s.docs_ocr_enabled is True and s.docs_ocr_engine == "tesseract"
    assert s.docs_ocr_langs == "uzb,uzb_cyrl,rus,eng" and s.docs_ocr_min_chars == 20


def test_unknown_engine_is_refused_before_docling_loads():
    with pytest.raises(OcrUnavailable, match="Noma’lum OCR vositasi"):
        parser._ocr_options(OcrConfig("paddle", ()))


def test_is_pdf(tmp_path):
    assert parser.is_pdf(SCANNED_PDF) and parser.is_pdf(TEXT_PDF)
    other = tmp_path / "x.docx"
    other.write_bytes(b"PK\x03\x04")
    assert not parser.is_pdf(other)


def test_scanned_fixture_has_no_text_layer():
    """The fixture really is image-only (checked with the PDF bytes; pdfium is in the `docs` extra)."""
    data = SCANNED_PDF.read_bytes()
    assert data.startswith(b"%PDF-") and b"/Image" in data and b"/Font" not in data
