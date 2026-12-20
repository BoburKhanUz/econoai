"""Docling adapter (ADR-011). Docling is an optional dependency (`uv sync --extra docs`, worker image only):
it is imported lazily so the API process and unit tests run without it."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.documents.chunker import Block, promote_headings


@dataclass
class ParsedDocument:
    pages: int
    blocks: list[Block]


class ParserUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=2)
def _converter(ocr: bool):
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as e:  # pragma: no cover - depends on the installed extra
        raise ParserUnavailable(
            "Docling o‘rnatilmagan (worker image `docs` extra bilan qurilishi kerak)"
        ) from e
    opts = PdfPipelineOptions()
    opts.do_table_structure = True
    opts.do_ocr = ocr
    if ocr:
        # Spike 04: install onnxruntime and use its backend (torch backend checkpoint fails on new torch).
        opts.ocr_options = RapidOcrOptions(backend="onnxruntime")
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def parse_pdf(path: Path, *, ocr: bool = False) -> ParsedDocument:
    """PDF or DOCX (P1-3): Docling picks the backend from the file; a DOCX has no pages (page = None)."""
    from docling_core.types.doc import SectionHeaderItem, TableItem, TextItem, TitleItem

    doc = _converter(ocr).convert(str(path)).document
    blocks: list[Block] = []
    for item, _level in doc.iterate_items():
        prov = getattr(item, "prov", None) or []
        page = prov[0].page_no if prov else None
        if isinstance(item, TableItem):
            blocks.append(Block("table", item.export_to_markdown(doc), page))
        elif isinstance(item, SectionHeaderItem | TitleItem):
            blocks.append(Block("heading", item.text, page))
        elif isinstance(item, TextItem):
            if str(getattr(item, "label", "")) in ("page_header", "page_footer"):
                continue
            blocks.append(Block("text", item.text, page))
    return ParsedDocument(pages=len(doc.pages), blocks=promote_headings(blocks))
