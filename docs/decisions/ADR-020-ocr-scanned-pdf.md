# ADR-020: Skanerlangan PDF uchun OCR — Tesseract, faqat kerak bo‘lgan PDF larda

**Holat:** Qabul qilingan (2026-12-24). ADR-011 ning 6-bandini («OCR default o‘chiq») almashtiradi.

**Kontekst:**
- Hujjatlarni worker dagi Docling o‘qiydi (ADR-011). OCR o‘chiq edi (`DOCS_OCR_ENABLED=false`), shuning uchun
  matn qatlami yo‘q PDF (skan) «matn topilmadi» xatosi bilan tugardi.
- Foydalanuvchilar hujjatlari o‘zbek (lotin va kirill), rus va ingliz tillarida. Bitta hujjatda ikki yozuv
  aralash kelishi ham mumkin.
- Talablar:
  - oddiy (matnli) PDF lar sekinlashmasligi kerak;
  - faqat CPU da ishlashi kerak;
  - ishlash paytida tarmoqdan model yuklanmasligi kerak (oflayn namoyish, ADR-007);
  - AGPL, FSL yoki litsenziyasiz komponent ishlatilmaydi.

## Qaror

1. **OCR vositasi — Tesseract**. Docling uni `TesseractCliOcrOptions` orqali `tesseract` buyrug‘i sifatida
   chaqiradi, shuning uchun yangi Python dependency qo‘shilmaydi.
   - Worker image ga Debian paketlari o‘rnatiladi: `tesseract-ocr`, `tesseract-ocr-uzb`,
     `tesseract-ocr-uzb-cyrl`, `tesseract-ocr-rus`, `tesseract-ocr-eng`.
   - Standart tillar: `uzb,uzb_cyrl,rus,eng` — bir o‘tishda o‘qiladi.
   - RapidOCR muqobil sifatida qoladi (`DOCS_OCR_ENGINE=rapidocr`). U Docling da allaqachon bor va modeli
     image ichida. EasyOCR qo‘shilmaydi.
2. **OCR faqat kerak bo‘lganda ishlaydi** (`app/documents/parser.py`):
   - Avval har bir sahifaning matn qatlami tekshiriladi. Buni pypdfium2 bajaradi: u Docling ning
     dependency si, yangi paket emas.
   - **Skan sahifa** shunday sahifa: matn qatlamida `DOCS_OCR_MIN_CHARS` (20) tadan kam belgi bor va sahifada
     kamida bitta rasm bor. Bo‘sh sahifa skan hisoblanmaydi.
   - Skan sahifa yo‘q bo‘lsa, PDF avvalgidek OCR siz o‘qiladi. Tezlik o‘zgarmaydi.
   - Skan sahifa bo‘lsa, PDF Docling ning OCR li konverteri bilan o‘qiladi. Docling (`OcrMode.DEFAULT`) faqat
     PDF matni yo‘q layout hududlarini OCR qiladi, shuning uchun aralash PDF dagi matnli sahifalar o‘z
     matnini saqlaydi.
   - Matn ham, rasm ham yo‘q PDF OCR siz hech narsa bermasa, OCR bilan yana bir marta o‘qiladi. Bunday PDF da
     harflar vektor kontur bo‘lishi mumkin.
   - DOCX hech qachon OCR qilinmaydi.
3. **Natija belgilanadi.** `documents.ocr_pages` (0010 migratsiyasi) — matni OCR orqali o‘qilgan betlar soni.
   - API shu maydonni qaytaradi.
   - UI hujjat qatorida «N bet OCR» va ogohlantirish ko‘rsatadi: «OCR xato qilishi mumkin, asl hujjat bilan
     solishtiring».
4. **Xatolar:**
   - OCR vositasi ishga tushmasa (Tesseract yoki til fayli yo‘q), hujjat `failed` bo‘ladi va sababi
     ko‘rsatiladi. Vazifa qayta urinilmaydi, chunki bu o‘rnatish muammosi.
   - OCR ham matn topmasa, alohida sabab yoziladi: «tasvir sifati past bo‘lishi mumkin».
5. **Sozlamalar** (`.env.example`, `docker-compose.yml`):

   | O‘zgaruvchi | Standart qiymat | Ma’nosi |
   |---|---|---|
   | `DOCS_OCR_ENABLED` | `true` | OCR yoqilgan |
   | `DOCS_OCR_ENGINE` | `tesseract` | yoki `rapidocr` |
   | `DOCS_OCR_LANGS` | `uzb,uzb_cyrl,rus,eng` | RapidOCR faqat birinchi tilni oladi; image da `iso:uz` modeli bor |
   | `DOCS_OCR_MIN_CHARS` | `20` | shundan kam belgili, rasmi bor sahifa skan hisoblanadi |

   OCR **standart holatda yoqilgan**, chunki o‘lchangan narx past (pastda). Matnli PDF uchun qo‘shimcha
   ish — faqat matn qatlamini tekshirish.

## Dalillar

O‘lchov sharoiti:
- 2026-12-24, Docling 2.159.1, CPU (4 vCPU konteyner).
- Mashinada parallel boshqa ishlar ham bajarilgan, shuning uchun vaqtlar tebrandi. Pastda ikkinchi
  («issiq») ishga tushirish natijalari berilgan.
- Sinov fayli — `services/api/tests/fixtures/documents/scanned_uz_2pages.pdf`:
  - faqat rasmdan iborat 2 sahifali PDF, 200 dpi, biroz qiya va xira;
  - 1-bet — o‘zbekcha lotin matn va raqamlar, 2-bet — o‘zbekcha kirill va ruscha matn;
  - `make_scanned_pdf.py` bilan yaratilgan.

### Litsenziya va faollik

| Vosita | Kod litsenziyasi | Til modellari | Faollik | O‘zbek lotin / kirill / rus |
|---|---|---|---|---|
| **Tesseract** (Docling CLI orqali) | Apache-2.0; Leptonica — BSD-2-Clause | tessdata 4.1.0 (Debian `tesseract-lang`), Apache-2.0 | Debian: trixie 5.5.0, sid 5.5.4 (sources.debian.org) | `uzb` / `uzb_cyrl` / `rus` — bir o‘tishda |
| RapidOCR | Apache-2.0 | PP-OCR modellari (PaddleOCR), Apache-2.0 | PyPI: 3.10.1, 2026-12-08 | bir o‘tishda bitta yozuv. Image da faqat PP-OCRv6 (`iso:uz`, lotin) bor; kirill va rus — PP-OCRv5, image da yo‘q |
| EasyOCR | Apache-2.0 | Apache-2.0 (JaidedAI) | PyPI: oxirgi reliz 1.7.2, 2024-09-24 (2 yildan ortiq yangi reliz yo‘q) | `uz` bor; `uz` ni `ru` bilan birga ishlatib bo‘lmaydi; o‘zbek kirill yo‘q |

GitHub API bu muhitdan ochilmadi. Shuning uchun faollik PyPI va Debian manbalaridan olindi.

### Image hajmi va vaqt

**Worker image (`docker images`):** 4,67 GB → 4,83 GB.
- Tesseract qatlami — 116 MB (`docker history`).
- `tessdata` — 26 MB.
- Qolgani: `libtesseract`, `leptonica` va rasm kutubxonalari.

EasyOCR (image ga qurilmadi, lokal o‘rnatishdan baholangan) qo‘shimcha ~163 MB olib kelardi:
- ~50 MB Python paketlari (`scikit-image` va boshqalar);
- ~113 MB model (`craft_mlt_25k` 83 MB, `latin_g2` 15 MB, `cyrillic_g2` 15 MB).

**Ikki betli skan, issiq konverter, tahlilning umumiy vaqti:**

| Vosita | Vaqt |
|---|---|
| OCR siz (matn chiqmaydi) | 0,9–1,1 s |
| Tesseract | 2,7–3,4 s (worker image ichida 2,8–3,1 s) |
| RapidOCR latin | 4,4–4,5 s |
| RapidOCR cyrillic | 4,7 s |
| EasyOCR (`uz,en`) | 5,2–6,2 s |
| EasyOCR (`ru,en`) | 4,4–4,6 s |

Tesseract taxminan **1–1,5 s/bet** qo‘shadi.
- Bir marta parallel yuk ostida 2 betlik skan 49–60 s cho‘zildi. Yuk yo‘qligida — 3 s. Bu namoyish
  noutbukida o‘lchanmagan.
- OCR konverteri birinchi skanda yuklanadi:
  - image da, yolg‘iz ishga tushganda — 10,5 s;
  - parallel yuk ostida — 52,7 s.

**Matn qatlamini tekshirish:**

| PDF | Vaqt |
|---|---|
| 2 betli skan | 0,4 ms |
| 2 betli matnli PDF | 4,8 ms |
| 200 betli matnli PDF | 170 ms |

Docling ning o‘zi betiga ~0,5 s sarflaydi, shuning uchun bu sezilmaydi.

**Xotira (worker jarayoni, max RSS, image ichida):**
- faqat oddiy konverter — ~1,2–1,27 GB;
- faqat OCR konverteri — ~1,24 GB;
- ikkalasi yuklangandan keyin — ~1,84 GB. Ikki Docling pipeline: layout va jadval modellari ikki marta
  xotirada turadi.

### Aniqlik

Mezonlar:
- **CER** — belgi xatosi ulushi: tahrir masofasi / asl matn uzunligi. Apostrof variantlari (‘ ʻ ' ’) bir xil
  hisoblanadi.
- **so‘z** — asl so‘zlardan nechtasi aynan topildi.
- Har katakda: 1-bet (lotin) | 2-bet (kirill + rus).

Sinov variantlari:
- **Fixture** — 200 dpi.
- **Kichik/qiya** — 150 dpi, kichik serif shrift, 1,5° qiya, xira.
- **Shovqin** — kichik/qiya + Gauss shovqini σ=25.
- **«Tuz-murch»** — kichik/qiya + piksellarning ~1 % i tasodifiy nuqta.

| Vosita | Fixture | Kichik/qiya | Shovqin | «Tuz-murch» |
|---|---|---|---|---|
| **Tesseract** (uzb+uzb_cyrl+rus+eng) | 0 %, 27/27 \| 0 %, 21/21 | 0 %, 27/27 \| 0 %, 21/21 | 155 %, 3/27 \| 1,4 %, 20/21 | 104 %, 2/27 \| 52 %, 5/21 |
| RapidOCR latin | 7,3 %, 24/27 \| 84 %, 4/21 | 1,0 %, 25/27 \| 82 %, 3/21 | 3,6 %, 23/27 \| 82 %, 4/21 | 7,8 %, 21/27 \| 81 %, 3/21 |
| RapidOCR cyrillic | 6,2 %, 25/27 \| 20 %, 14/21 | 0 %, 27/27 \| 12 %, 15/21 | 5,7 %, 20/27 \| 15 %, 15/21 | 10 %, 16/27 \| 23 %, 15/21 |
| EasyOCR uz,en | 1,6 %, 24/27 \| 100 %, 0/21 | 27 %, 18/27 \| 100 %, 0/21 | 89 %, 3/27 \| 100 %, 0/21 | 89 %, 2/27 \| 100 %, 0/21 |
| EasyOCR ru,en | 29 %, 17/27 \| 2,7 %, 18/21 | 6,8 %, 21/27 \| 6,2 %, 16/21 | 89 %, 3/27 \| 88 %, 2/21 | 60 %, 4/27 \| 88 %, 2/21 |

RapidOCR `iso:uz` (PP-OCRv6, image dagi model) faqat sifat jihatidan ko‘rildi, CER hisoblanmadi:
- lotin matnni o‘qiydi, lekin o‘/g‘ dagi belgini tashlab yuboradi («osdi», «xojaligi»);
- kirill betni o‘qimaydi;
- shovqinga chidamli.

Xulosa:
- Bizning tillar to‘plamini (ayniqsa o‘zbek kirill: қ, ғ, ҳ, ў) **bir o‘tishda** to‘liq faqat Tesseract
  o‘qiydi. Toza va o‘rtacha sifatli skanda u eng aniq va eng tez.
- Kuchli shovqinda Tesseract yomonlashadi. Docling har bir hudud uchun Tesseract OSD (yo‘nalish aniqlash)
  ni ishga tushiradi. Shovqinli 1-betda OSD matnni 180° ga noto‘g‘ri burdi.
- Bunday hujjatlar uchun muqobil: `DOCS_OCR_ENGINE=rapidocr` (`iso:uz`, faqat lotin).

## Oqibatlar

- Skan PDF endi «Tayyor» bo‘ladi va undan savol-javob ishlaydi. OCR qilingani UI da ko‘rinadi.
- Matnli PDF va DOCX uchun yo‘l o‘zgarmagan. `test_text_pdf_is_not_ocrd` OCR konverteri chaqirilmasligini
  tekshiradi.
- Aralash PDF da (matnli betlar + skan betlar) Docling matnli betlardagi rasmlarni ham OCR qiladi. Bu biroz
  sekinroq, va grafikdagi yozuvlar matnga qo‘shilishi mumkin.
- Worker image +0,16 GB. Ikkala konverter yuklangach, worker xotirasi ~0,6 GB ko‘payadi.
- Docling logida kichik hududlar uchun `OSD failed ... Too few characters` (ERROR) yozuvlari chiqadi. Ular
  zararsiz: OCR davom etadi.
- CI `documents` jobi Tesseract paketlarini o‘rnatadi. `-m docling` testi skanni haqiqatan OCR qiladi va
  so‘zlarni tekshiradi. CI da Tesseract yo‘q bo‘lsa, test o‘tkazib yuborilmaydi — yiqiladi.

## Sinalmagan

- Foydalanuvchilarning haqiqiy skanlari: telefon rasmlari, eski mashinka matni, qo‘lyozma. Barcha o‘lchovlar
  sintetik (render qilingan) sahifalarda.
- Murakkab jadvalli skanlar; ko‘p ustunli gazeta sahifalari.
- Namoyish noutbukidagi tezlik.
- Kirill sifati faqat bitta sintetik betda tekshirilgan.
- RapidOCR ning kirill va rus modellari image da yo‘q, shuning uchun ular oflayn ishlamaydi.
- To‘liq `docker compose` e2e skan yuklash bilan sinalmagan. Worker yo‘li image ichida test bazasi bilan
  sinalgan: `store_upload` → `process_document` → `ocr_pages=2`, status `ready`.
