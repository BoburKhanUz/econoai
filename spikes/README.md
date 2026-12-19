# Spikes — texnologiyalarni haqiqiy sharoitda sinash

Bu papkadagi kod **production kod emas**. Maqsad: arxitektura qarorlarini o‘lchov bilan tasdiqlash.
Natijalar va xulosalar: `docs/audit/2026-12-19-spike-results.md`.

| # | Papka | Nima sinaladi | Qayerda bajarildi |
|---|---|---|---|
| 01 | `01_academic_apis/` | OpenAlex, Crossref, Semantic Scholar, arXiv — haqiqiy so‘rovlar | bulut muhiti ✅ |
| 02 | `02_data_sources/` | World Bank, SIAT (stat.uz), CBU, IMF, ORCID, Scopus (kalitsiz) | bulut muhiti ✅ |
| 03 | `03_econometrics/` | statsmodels/linearmodels — NIST va Grunfeld etalonlari | bulut muhiti ✅ |
| 04 | `04_docling/` | Docling: uz/ru/en PDF, skanerlangan PDF, OCR | bulut muhiti ✅ (Tesseract — sizda) |
| 05 | `05_llm_eval/` | O‘zbekcha LLM sifati, embedding qidiruvi | ⏳ **natija hali olinmagan** — foydalanuvchi kompyuterida bajariladi |

## Ishga tushirish

```bash
python3.11 -m venv .venv && . .venv/bin/activate && pip install -r spikes/requirements.txt
```

```bash
cd spikes/01_academic_apis && python run.py
```

```bash
cd spikes/02_data_sources && python run.py
```

```bash
cd spikes/03_econometrics && pytest -q test_golden.py
```

Docling uchun alohida muhit (og‘ir: PyTorch):

```bash
python3.11 -m venv .venv-docling && . .venv-docling/bin/activate && pip install -r spikes/04_docling/requirements.lock.txt --extra-index-url https://download.pytorch.org/whl/cpu
```

```bash
python spikes/04_docling/run.py <pdf_papka> --ocr rapid
```

Qoidalar: haqiqiy API natijalari mock bilan aralashtirilmaydi; PDF va ulardan olingan matn commit qilinmaydi (`.gitignore`).
