# P1-3: Word (.docx) hujjat yuklash — natija va sinovlar (2026-12-20)

Manba vazifa: `docs/audit/2026-12-20-concept-compliance-audit.md` §15, P1-3. Branch `feature/docx-upload`.

## 1. Nima qo‘shildi

Fayl turi nomidan emas, mazmunidan aniqlanadi (`app/documents/service.py`, `detect_kind`):

| Fayl | Natija |
|---|---|
| PDF (`%PDF-`) | `.pdf` sifatida saqlanadi, avvalgidek |
| DOCX: ZIP paketi, ichida `word/document.xml` va `[Content_Types].xml` bor | `.docx` sifatida saqlanadi, MIME `application/vnd.openxmlformats-officedocument.wordprocessingml.document` |
| Eski `.doc` (OLE konteyner) | 415: «Eski Word formati (.doc) qabul qilinmaydi…» |
| Boshqa ZIP (xlsx, pptx), buzilgan ZIP, boshqa fayllar | 415, o‘zbekcha sabab bilan |
| Ochilgan hajmi yuklash chegarasidan 20 marta katta DOCX («ZIP bomba») | 413 |

Worker DOCX ni PDF bilan bir xil Docling konvertori bilan tahlil qiladi. Yangi dependency qo‘shilmadi: Docling DOCX ni
o‘z `python-docx` backendi orqali o‘qiydi.

Word faylida sahifa yo‘q, shuning uchun:
- `pages = 0`;
- parchalarda `page_from = null`;
- iqtibosda faqat bo‘lim nomi ko‘rsatiladi.

Web UI `.docx` ni qabul qiladi va «0 bet» yozuvi ko‘rsatilmaydi.

## 2. Real bajarilgan testlar

| Test | Natija |
|---|---|
| `tests/integration/test_documents.py` (Postgres+pgvector): DOCX qabul qilinadi; `.pdf` nomli DOCX ham `.docx` sifatida saqlanadi; `.doc`, xlsx-ZIP, buzilgan ZIP 415, ZIP bomba 413 bilan rad etiladi va fayl saqlanmaydi | o‘tdi (19/19) |
| Backend to‘liq to‘plami `uv run pytest -q` | 451 passed, 16 deselected |
| `tests/unit/test_docling_docx.py` (`-m docling`, haqiqiy Docling 2.159.1, worker image ichida) | o‘tdi |
| Frontend `lint`, `typecheck`, `build` | o‘tdi |
| `scripts/smoke_test.py --expect-llm` (ishlab turgan stek, commit `c14e8b0`, haqiqiy `gemma4:e4b`), log `logs/2026-12-20-p1-docx-smoke-c14e8b0.log` | ALL PASSED, 72 PASS, WARN/FAIL yo‘q |
| Real fayllar bilan sinov `probes/p1_docx_upload.py` (stek `9d8a680` — ZIP bomba himoyasi bilan qayta qurilgan), log `logs/2026-12-20-p1-docx-upload-9d8a680.log` | PASSED |

Docling testi o‘qigan sintetik DOCX python-docx bilan testning o‘zida yaratiladi. Natijada sarlavha, matn, jadval
(«0,25»), o‘zbekcha o‘/g‘ harflari va «Kirish»/«Metodologiya» bo‘lim sarlavhalari olindi.

Smoke testdagi DOCX qadamlari (yangi): standart kutubxona bilan yaratilgan minimal DOCX yuklanadi, worker uni tahlil
qiladi, so‘ng savolga sahifasiz manba qaytadi va hujjat o‘chiriladi.

`p1_docx_upload.py` sinovi ikki xil generator yaratgan faylni tekshiradi:
- LibreOffice yozgan DOCX: `probes/p1_docx_sample.html` dan `soffice --convert-to docx` bilan; matn sintetik, haqiqiy
  tadqiqot emas.
- EconoAI ning o‘z DOCX hisoboti: `POST /api/reports/docx`.

Ikkalasi ham 6 s ichida tahlil qilindi: LibreOffice fayli 4 parcha, hisobot 2 parcha.

Haqiqiy model javobi:
- savol: «Hausman testi nima uchun qo‘llanadi?»;
- manbalar: `[1] Metodologiya`, `[2] Kirish`, sahifasiz;
- javob 6 s da keldi: «Panel ma’lumotlarda qat’iy effektlar modeli va Hausman testi qo‘llaniladi [1].»;
- `cited=[1]`, `uncited=false`.

Javob qisqa, lekin iqtibos to‘g‘ri.

## 3. Sinalmagan va cheklovlar

- MS Word ning o‘zida yaratilgan DOCX sinalmagan (bu muhitda Word yo‘q). Sinalgan generatorlar: LibreOffice, python-docx
  va standart kutubxona.
- DOCX ichidagi rasmlar, izohlar (comments), sahifa sarlavha/pastki qismlari, kuzatilgan o‘zgarishlar (tracked
  changes) va formulalar alohida tekshirilmagan.
- Sahifa raqami yo‘q: DOCX parchasiga iqtibos faqat bo‘lim bo‘yicha.
- Hajm chegarasi PDF bilan bir xil (`UPLOAD_MAX_MB`). Ochilgan hajm 20 × `UPLOAD_MAX_MB` bilan cheklangan;
  bu chegara ZIP sarlavhalaridagi o‘lchamga tayanadi.
- Backend to‘liq to‘plami (451 passed) ZIP bomba himoyasidan oldin bajarilgan; himoyadan keyin hujjat testlari
  (19/19) qayta bajarildi. To‘liq to‘plam CI da qayta bajariladi.
