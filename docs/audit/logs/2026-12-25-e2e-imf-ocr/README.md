# E2E: IMF importi, skan PDF (OCR), oflayn IMF + World Bank — 2026-12-25

Stek: `docker compose` (`api`, `worker`, `web`, `postgres`), kod `develop` = `911c445` (IMF va OCR bor), Ollama
`gemma4:e4b`, **CPU**, 4 yadro — boshqa agentlar ham shu CPU va shu Ollama’dan bir vaqtda foydalandi (load average
5–23). Testlar shu branch’dagi kod bilan (`feature/imf-ocr-e2e-warmcache`): yangi spec’lar, `warm_cache.py`.
Backend o‘zgarishi (World Bank `stale` belgisi) ishlab turgan stekka **o‘rnatilmagan** — u faqat avtomatik testlarda
sinaldi (pastda). Hamma natija quyidagi loglardan; taxmin yo‘q. `<stack>` — stek papkasi, `<scratch>` — vaqtinchalik papka.

## Natijalar

| # | Nima | Natija | Log |
|---|---|---|---|
| — | ishlab chiqish paytida, LLM siz: `17-imf-import`, so‘ng `18-documents-ocr` | 17: 1-urinish testning o‘z xatosi bilan yiqildi (ko‘rinishda faqat dastlabki 20 qator — oxirgi yil emas, birinchi yil tekshiriladigan qilindi), keyin **o‘tdi**; 18: **1 passed** (8.6 daqiqa; OCR 473 s). Konsol chiqishi saqlanmagan | — |
| 1 | yangi spec’lar, `E2E_EXPECT_LLM=1` (18 ning oldingi varianti) | 17 **o‘tdi**; 18 **yiqildi**: hujjat 15 daqiqa «Tahlil qilinmoqda» — Tesseract bitta betni 1252 s o‘qidi (load average 23) | `1-…` |
| 2 | `warm_cache.py` (internet bilan) | hamma qator `OK`, IMF va World Bank qatorlari ham, `exit 0` | `2-…` |
| 3–7 | Oflayn: API tashqi tarmoqsiz, butun kesh muddati o‘tgan | World Bank va IMF keshdan berildi; keshda yo‘q — aniq xato; tarmoq qaytgach hammasi jonli | `3-…`–`7-…` |
| 8 | yangi spec’lar, `E2E_EXPECT_LLM=1 E2E_EXPECT_CITATIONS=1` | **2 passed** (4.6 daqiqa; OCR 37.8 s) | `8-…` |
| 9 | **To‘liq Playwright**, `E2E_EXPECT_LLM=1 E2E_EXPECT_CITATIONS=1` | **36 passed, 1 failed, 0 skipped**, 18.1 daqiqa. Yiqilgan: `04-methodology` (LLM) — «til modeli 120 soniya ichida javob bermadi. Model band…» | `9-…` |
| 10 | `04-methodology` qayta (`E2E_EXPECT_LLM=1`) | **2 passed** (6.8 daqiqa) | `10-…` |

Yangi spec’lar yakuniy kod bilan `E2E_EXPECT_LLM=1` da **ikki marta** o‘tdi (8 va 9): `17-imf-import` 2.0 s / 2.4 s,
`18-documents-ocr` 4.5 / 8.4 daqiqa (OCR 37.8 s / 255.2 s). 18 da model javobida `[n]` havola bor edi (`cites=1`,
soxta havola yo‘q) — javob mazmuni baholanmaydi.

**9 dagi yiqilish** bu branch o‘zgarishlariga bog‘liq emas: metodologiya so‘rovi umumiy Ollama band paytida
120 s javob limitiga yetdi (boshqa agentlar ham modelga so‘rov yuborayotgan edi); test o‘zbekcha xatoni ko‘rsatdi,
lekin `E2E_EXPECT_LLM=1` da faqat «JSON ajratib bo‘lmadi» xatosi qabul qilinadi. Yolg‘iz qayta ishga tushirilganda
o‘tdi (10). Kecha (`2026-12-24`) xuddi shu spec 2.6 daqiqada o‘tgan.

### Buyruqlar

```bash
cd apps/web
E2E_COMPOSE_DIR=<stack> E2E_EXPECT_LLM=1 E2E_EXPECT_CITATIONS=1 npm run test:e2e -- --trace off   # 9 (+ --reporter=list,json)
E2E_COMPOSE_DIR=<stack> E2E_EXPECT_LLM=1 E2E_EXPECT_CITATIONS=1 npx playwright test e2e/17-imf-import.spec.ts e2e/18-documents-ocr.spec.ts --trace off   # 8
python3 scripts/warm_cache.py --compose-dir <stack>                                            # 2, 5, 7
python3 docs/audit/logs/2026-12-25-e2e-imf-ocr/offline_wb_probe.py --compose-dir <stack>       # 4
```

## OCR tezligi (CPU, band mashina)

Bitta sun’iy skan bet uchun Tesseract (`uzb+uzb_cyrl+rus+eng`) vaqti yuklamaga qarab 37.8 s dan 1252 s gacha
o‘zgardi (kecha bo‘sh mashinada 5 s). Uzoq holatlarda `ps` da bitta `tesseract` jarayoni 18 daqiqadan ortiq ishlab
turgan, load average 15–23 (4 yadro). Taxmin (sinalmagan): Tesseract OpenMP iplari band CPU da bir-birini kutadi;
worker’da `OMP_THREAD_LIMIT=1` buni yumshatishi mumkin. Spec’dagi 15 daqiqalik kutish CI (`--parse-timeout 900`)
bilan bir xil qoldirildi.

## Oflayn: API tashqi tarmoqsiz, kesh muddati o‘tgan (3–7)

Usul 2026-12-24 dagidek: `docker compose -f docker-compose.yml -f docs/audit/logs/2026-12-24-regress-911c445/offline.override.yml up -d --wait api`
(proksi `127.0.0.1:9`). Konteyner ichidan `api.worldbank.org`, `data360api.worldbank.org`, `api.imf.org` →
`ConnectError`. `connector_cache` dagi **305 ta yozuvning hammasi** 2 kun orqaga surildi (`3-offline-setup.log`).

- **World Bank (`4-…`)**: `FP.CPI.TOTL.ZG`, `UZB`, 2000–2024 (import formasining sukut so‘rovi, `warm_cache.py`
  keshlagan) → HTTP 201, 6.2 s, 14 qator, `cached=True`, `is_sample=False`, asl `retrieved_at`. Hisobotda faqat
  «…; keshdan.» — bu stek versiyasida eski nusxa ekani **aytilmaydi** (`stale` belgisi yo‘q). Keshda yo‘q
  `NY.GDP.MKTP.KD.ZG` → HTTP 502 «World Bank javob bermadi (ConnectError). Data360 zaxirasi ham: …».
- **IMF (`4-…`)**: `NGDP_RPCH`+`PCPIPCH`, `UZB` → HTTP 201, 34 qator, `stale=True`, `is_sample=False`.
- **`warm_cache.py` oflayn (`5-…`)**: qidiruv, SIAT va IMF qatorlari `WARN … stale copy`, `exit 1`,
  «9 problem(s)» — skript keshni yangilay olmaganini to‘g‘ri aytdi, ma’lumot esa berildi. World Bank qatori shu
  stekda `OK … from cache` chiqdi: API `stale` belgisini bermagani uchun skript farqlay olmadi. Shundan keyin skript
  bunday holatda «this API version does not say whether World Bank answered» deb yozadigan qilindi (bu yozuv logda
  yo‘q — log o‘zgarishdan oldin olingan).
- **Tarmoq qaytdi (`6-…`, `7-…`)**: `docker compose up -d --wait api` (override’siz); konteyner ichidan World Bank va
  IMF → HTTP 200; api muhitida `127.0.0.1:9` yo‘q. `warm_cache.py` — hamma qator jonli `OK`, `exit 0`
  (World Bank shu safar v2 API dan javob berdi).

**Tuzatish (shu branch):** World Bank importi muddati o‘tgan keshdan berilsa, endi manbada `stale: true` (import va
har bir ko‘rsatkich uchun) va hisobotda «Diqqat: World Bank hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi
(FP.CPI.TOTL.ZG: SANA). Ma’lumot eskirgan bo‘lishi mumkin.» qatori yoziladi (IMF va SIAT kabi). Sinov: integratsiya
testlari (`test_stale_cache.py`, `test_worldbank_import.py`, soxta HTTP transport) va butun backend to‘plami
(1044 passed). Ishlab turgan stekda (eski image) **sinalmagan**.

## Avtomatik tekshiruvlar

- `cd services/api && uv run pytest -q` → **1044 passed**, 26 deselected (Postgres+pgvector bilan, skip yo‘q);
  `uv run ruff check . && uv run ruff format --check .` — toza.
- `cd apps/web && npm run lint && npm run typecheck && npm test` — toza, 55/55 (e2e fayllar ham `tsc` va ESLint da).
- `python3 -m py_compile scripts/warm_cache.py` — toza.

## Sinalmagan

- Backend `stale` belgisi ishlab turgan stekda (image qayta qurilmadi) va brauzerda oflayn IMF/World Bank ogohlantirishi.
- `18-documents-ocr` CI dagi kichik model bilan (u yerda `E2E_EXPECT_CITATIONS` berilmaydi: smoke logida
  `cited=[] uncited=True`; spec bu holatda «manba raqami ko‘rsatilmagan» ogohlantirishini tekshiradi).
- Haqiqiy skaner/telefon skani; GPU noutbuk.
