"""Docling adapter (ADR-011, OCR: ADR-020). Docling is an optional dependency (`uv sync --extra docs`, worker
image only): it is imported lazily so the API process and unit tests run without it.

OCR runs only when a PDF needs it (ADR-020): the text layer of every page is checked first (pypdfium2, a
Docling dependency, milliseconds per page). A PDF whose pages all carry text is converted exactly as before,
without OCR, so ordinary PDFs keep their speed. Only when a page has no usable text layer but holds an image
(a scan) is the PDF converted with OCR; Docling then OCRs only the regions without PDF text, so the text
pages of a mixed PDF keep their own text layer.
"""

import logging
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.documents.chunker import Block, promote_headings

log = logging.getLogger("econoai.documents")

OCR_ENGINES = ("tesseract", "rapidocr")
# rapidocr `iso:uz` = the multilingual PP-OCRv6 model baked into the worker image (Latin script only; the
# Cyrillic and Russian recognizers are PP-OCRv5 models the image does not carry, ADR-020).
DEFAULT_LANGS = {"tesseract": ["uzb", "uzb_cyrl", "rus", "eng"], "rapidocr": ["iso:uz"]}


@dataclass
class ParsedDocument:
    pages: int
    blocks: list[Block]
    # 1-based numbers of the pages whose text was read by OCR (no usable text layer). Empty: no OCR.
    ocr_pages: list[int] = field(default_factory=list)


class ParserUnavailable(RuntimeError):
    pass


class OcrUnavailable(ParserUnavailable):
    """The configured OCR engine cannot run here (e.g. Tesseract or a language file is not installed)."""


@dataclass(frozen=True)
class OcrConfig:
    engine: str
    langs: tuple[str, ...]


@dataclass(frozen=True)
class PageText:
    page: int  # 1-based
    chars: int  # non-whitespace characters in the PDF text layer
    has_image: bool


def is_pdf(path: Path) -> bool:
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


def inspect_text_layer(path: Path) -> list[PageText]:
    """Per page: how much text the PDF text layer holds and whether the page draws an image."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    pdf = pdfium.PdfDocument(str(path))
    try:
        out = []
        for i in range(len(pdf)):
            page = pdf[i]
            textpage = page.get_textpage()
            chars = sum(1 for ch in textpage.get_text_range() if not ch.isspace())
            textpage.close()
            # Images inside form XObjects count too (get_objects descends into forms).
            has_image = any(True for _ in page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,)))
            page.close()
            out.append(PageText(i + 1, chars, has_image))
        return out
    finally:
        pdf.close()


def scanned_pages(layer: list[PageText], min_chars: int) -> list[int]:
    """Pages that look scanned: (almost) no text layer, but an image. Blank pages are not scans."""
    return [p.page for p in layer if p.chars < min_chars and p.has_image]


def textless_pages(layer: list[PageText], min_chars: int) -> list[int]:
    return [p.page for p in layer if p.chars < min_chars]


def ocr_config_from_settings() -> OcrConfig:
    from app.core.config import get_settings

    s = get_settings()
    langs = tuple(x.strip() for x in s.docs_ocr_langs.split(",") if x.strip())
    return OcrConfig(engine=s.docs_ocr_engine, langs=langs)


def _ocr_options(cfg: OcrConfig):
    if cfg.engine not in OCR_ENGINES:
        raise OcrUnavailable(
            f"Noma’lum OCR vositasi: {cfg.engine} (DOCS_OCR_ENGINE: {', '.join(OCR_ENGINES)})"
        )
    from docling.datamodel.pipeline_options import RapidOcrOptions, TesseractCliOcrOptions

    langs = list(cfg.langs) or DEFAULT_LANGS[cfg.engine]
    if cfg.engine == "tesseract":
        # Tesseract CLI (system package in the worker image, ADR-020): one pass reads all listed languages.
        # Docling checks at construction that each language's traineddata is installed.
        return TesseractCliOcrOptions(lang=langs)
    # RapidOCR reads one script per run (the first language). Spike 04: the onnxruntime backend (the torch
    # backend checkpoint fails on new torch).
    return RapidOcrOptions(backend="onnxruntime", lang=langs[:1])


@lru_cache(maxsize=2)
def _converter(ocr: OcrConfig | None):
    """One converter without OCR (every ordinary PDF and DOCX) and, built on the first scan, one with OCR."""
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as e:  # pragma: no cover - depends on the installed extra
        raise ParserUnavailable(
            "Docling o‘rnatilmagan (worker image `docs` extra bilan qurilishi kerak)"
        ) from e
    opts = PdfPipelineOptions()
    opts.do_table_structure = True
    opts.do_ocr = ocr is not None
    if ocr is None:
        return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    try:
        opts.ocr_options = _ocr_options(ocr)
        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
        )
        # Models and the Tesseract language check load here, not halfway through a conversion.
        converter.initialize_pipeline(InputFormat.PDF)
    except OcrUnavailable:
        raise
    except Exception as e:
        raise OcrUnavailable(
            f"OCR vositasi ishga tushmadi ({ocr.engine}; tillar: {','.join(ocr.langs) or 'standart'}): "
            f"{type(e).__name__}: {str(e)[:200]}"
        ) from e
    return converter


def _picture_text(doc, picture) -> str:
    """OCR words Docling filed under a picture. The layout model can label a whole scanned page (or a large
    part of it) as one picture; Tesseract still reads its text, but Docling keeps those words as children of
    the picture, which `iterate_items()` skips by default. Seen on 2026-12-25: a one-page scan came out as
    `<!-- image -->` and the document failed with "matn topilmadi" although the OCR had read every word."""
    from docling_core.types.doc import TextItem

    words = [
        child.text.strip()
        for child, _level in doc.iterate_items(root=picture, traverse_pictures=True)
        if child is not picture and isinstance(child, TextItem) and child.text.strip()
    ]
    return " ".join(words)


def _convert(path: Path, ocr: OcrConfig | None) -> ParsedDocument:
    from docling_core.types.doc import PictureItem, SectionHeaderItem, TableItem, TextItem, TitleItem

    doc = _converter(ocr).convert(str(path)).document
    blocks: list[Block] = []
    for item, _level in doc.iterate_items():
        prov = getattr(item, "prov", None) or []
        page = prov[0].page_no if prov else None
        if isinstance(item, PictureItem):
            # Only with OCR: without it a picture holds no recognised text (and chart labels from a text
            # layer are already ordinary text items).
            text = _picture_text(doc, item) if ocr is not None else ""
            if text:
                blocks.append(Block("text", text, page))
        elif isinstance(item, TableItem):
            blocks.append(Block("table", item.export_to_markdown(doc), page))
        elif isinstance(item, SectionHeaderItem | TitleItem):
            blocks.append(Block("heading", item.text, page))
        elif isinstance(item, TextItem):
            if str(getattr(item, "label", "")) in ("page_header", "page_footer"):
                continue
            blocks.append(Block("text", item.text, page))
    return ParsedDocument(pages=len(doc.pages), blocks=promote_headings(blocks))


def parse_pdf(path: Path, *, ocr: bool = False) -> ParsedDocument:
    """PDF or DOCX (P1-3): Docling picks the backend from the file; a DOCX has no pages (page = None).

    `ocr=True` allows OCR; it runs only for a PDF with pages that need it (see the module docstring).
    """
    if not ocr or not is_pdf(path):
        return _convert(path, None)

    from app.core.config import get_settings

    min_chars = get_settings().docs_ocr_min_chars
    layer: list[PageText] | None
    try:
        layer = inspect_text_layer(path)
    except Exception as e:  # unreadable for pdfium: Docling decides, the fallback below still applies
        log.warning("text layer check failed (%s: %s); converting without OCR first", type(e).__name__, e)
        layer = None

    scans = scanned_pages(layer, min_chars) if layer is not None else []
    if not scans:
        parsed = _convert(path, None)
        if parsed.blocks:
            return parsed
        # No text found and no scanned page either: the text may be drawn as vector outlines. Docling's OCR
        # reads the layout regions that hold no PDF text, so one more try with OCR.
        scans = textless_pages(layer, min_chars) if layer is not None else list(range(1, parsed.pages + 1))
        if not scans:
            return parsed
    cfg = ocr_config_from_settings()
    t0 = time.perf_counter()
    parsed = _convert(path, cfg)
    log.info(
        "OCR (%s) for %d of %d pages in %.1f s",
        cfg.engine,
        len(scans),
        parsed.pages,
        time.perf_counter() - t0,
    )
    parsed.ocr_pages = scans
    return parsed
