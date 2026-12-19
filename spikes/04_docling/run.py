"""Spike 04: Docling on real economics PDFs (Uzbek, Russian, English, scanned).

Measures conversion time, text volume, tables found, and whether Uzbek Latin
(o‘, g‘, ʼ) and Cyrillic characters survive. PDFs are NOT committed; pass a
folder of your own PDFs. Output: results.json + per-file markdown in --md-dir.

Usage: python run.py PDF_DIR [--out results.json] [--md-dir md] [--full-ocr]
                        [--ocr rapid|easy|tesseract] [--lang uz,en]

Notes from the spike (docling 2.159, torch 2.16):
- Install `onnxruntime` explicitly. Without it RapidOCR falls back to the
  torch backend, whose legacy .pth checkpoint torch>=2.6 refuses to load.
- EasyOCR cannot mix Cyrillic and Latin models: use `--lang uz,en` or `--lang ru,en`.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    EasyOcrOptions,
    PdfPipelineOptions,
    RapidOcrOptions,
    TesseractCliOcrOptions,
)
from docling.document_converter import DocumentConverter, PdfFormatOption

UZ_LATIN = re.compile(r"[oOgG][‘'ʻ`’]")      # o‘ g‘ in any apostrophe variant
CYRILLIC = re.compile(r"[\u0400-\u04FF]")
MOJIBAKE = re.compile(r"(Ã.|Ð.|Ñ.|�)")       # typical broken-encoding signatures


def make_converter(full_ocr: bool, ocr: str, lang: list[str]) -> DocumentConverter:
    opts = PdfPipelineOptions()
    opts.do_ocr = True
    opts.do_table_structure = True
    if ocr == "easy":
        opts.ocr_options = EasyOcrOptions(lang=lang, force_full_page_ocr=full_ocr)
    elif ocr == "tesseract":  # needs system tesseract + language packs (e.g. uzb, uzb_cyrl, rus)
        tess = {"uz": "uzb", "ru": "rus", "en": "eng"}
        opts.ocr_options = TesseractCliOcrOptions(lang=[tess.get(x, x) for x in lang], force_full_page_ocr=full_ocr)
    else:
        opts.ocr_options = RapidOcrOptions(backend="onnxruntime", force_full_page_ocr=full_ocr)
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf_dir")
    ap.add_argument("--out", default="results.json")
    ap.add_argument("--md-dir", default="md")
    ap.add_argument("--full-ocr", action="store_true")
    ap.add_argument("--ocr", choices=["rapid", "easy", "tesseract"], default="rapid")
    ap.add_argument("--lang", default="uz,en")
    ap.add_argument("--glob", default="*.pdf")
    a = ap.parse_args()
    md_dir = Path(a.md_dir)
    md_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    conv = make_converter(a.full_ocr, a.ocr, a.lang.split(","))
    results = {"full_ocr": a.full_ocr, "ocr": a.ocr, "lang": a.lang, "files": []}
    for pdf in sorted(Path(a.pdf_dir).glob(a.glob)):
        t = time.perf_counter()
        try:
            doc = conv.convert(pdf).document
        except Exception as e:  # noqa: BLE001
            results["files"].append({"file": pdf.name, "error": f"{type(e).__name__}: {e}"[:300]})
            continue
        secs = time.perf_counter() - t
        md = doc.export_to_markdown()
        (md_dir / f"{pdf.stem}.md").write_text(md, encoding="utf-8")
        pages = len(doc.pages)
        results["files"].append({
            "file": pdf.name,
            "pages": pages,
            "seconds": round(secs, 1),
            "sec_per_page": round(secs / max(pages, 1), 2),
            "chars": len(md),
            "tables": len(doc.tables),
            "pictures": len(doc.pictures),
            "uz_latin_marks": len(UZ_LATIN.findall(md)),
            "cyrillic_chars": len(CYRILLIC.findall(md)),
            "mojibake_hits": len(MOJIBAKE.findall(md)),
            "headings": sum(1 for line in md.splitlines() if line.startswith("#")),
        })
        print(json.dumps(results["files"][-1], ensure_ascii=False), flush=True)
    results["total_seconds_incl_model_load"] = round(time.perf_counter() - t0, 1)
    Path(a.out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
