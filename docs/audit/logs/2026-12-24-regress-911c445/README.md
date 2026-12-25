# Regressiya: `develop` = `911c445` (PR #68–#71 dan keyin), 2026-12-24

Stek: `docker compose up -d --build --wait` (`api`, `worker`, `web`, `postgres`), Ollama `gemma4:e4b`,
**CPU** (GPU yo‘q ishlab chiqish konteyneri). Image hajmi: worker 4.83 GB (Docling + Tesseract), api 1.14 GB,
web 331 MB. Hamma natija quyidagi loglardan olingan; taxmin yo‘q.

| # | Nima | Natija | Log |
|---|---|---|---|
| 1 | `python3 scripts/smoke_test.py --expect-llm` | **ALL PASSED** (82 PASS, 0 FAIL, 0 WARN), ~24 daqiqa | `1-smoke.log` |
| 2 | `python3 scripts/demo_scenarios.py --expect-llm --deep --render` | **1/1 o‘tdi**, 2922 s; 66 PASS, 1 WARN, 0 FAIL (jadval pastda) | `2-demo-deep.log` |
| 3a | `new_features_probe.py` — 1-urinish | 0 FAIL; 3 WARN dan 2 tasi **probe xatosi** (pastga qarang) | `3a-new-features-probe-attempt1-probe-bug.log` |
| 3b | `new_features_probe.py` — tuzatilgan probe bilan qayta | **0 FAIL, 0 WARN** (dastur tekshiruvi bo‘yicha) | `3b-new-features-probe.log` |
| 4–8 | Oflayn: kesh muddati o‘tgan, API tashqi tarmoqsiz | barcha keshlangan manba oxirgi nusxadan berildi; tarmoq qaytgach jonli yangilandi | `4-…`–`8-…` |
| 9 | Playwright (`E2E_EXPECT_LLM=1`), barcha spec’lar | **35 passed** (4.3 daqiqa), skip yo‘q; VAR/IRF/Johansen `03b-var-irf` ham. IMF va OCR uchun spec yo‘q | `9-playwright.log` |

## 2. Demo ssenariylari (`--expect-llm --deep --render`)

| Ssenariy | PASS | WARN | FAIL |
|---|---|---|---|
| 1 — Tadqiqotchi (AI so‘rov, OpenAlex/Crossref/arXiv, PDF, iqtibosli javob) | 15 | 0 | 0 |
| 2 — Iqtisodchi (panel FE/RE + Hausman, AI sharh, prognoz) | 8 | 1 | 0 |
| 3 — Hisobot (APA/GOST DOCX, LibreOffice render) | 18 | 0 | 0 |
| 4 — Tadqiqot yordamchisi (mavzu, metodologiya, gipoteza, tavsiyalar, chuqur tadqiqot) | 23 | 0 | 0 |
| kirish va tozalash | 2 | 0 | 0 |

- **WARN (model sifati, dastur to‘g‘ri belgilagan):** panel sharhida «Investitsiyalar YHMga ijobiy bog‘liqlikni
  ko‘rsatadi» — hisobda `ln_Investitsiya` p = 0.07385 ≥ 0.05. Birinchi variant ham shu xato bilan chiqqan,
  bitta avtomatik qayta yozish yangi variantni saqlagan, lekin jumla qolgan.
- **Iqtibossiz xatboshini olib tashlash (PR #68) haqiqiy model bilan birinchi marta ishladi:** chuqur tadqiqotning
  bitta qismida («Investitsiya muhitini yaxshilash…») qayta yozishlardan keyin ham iqtibossiz qolgan 1 ta xatboshi olib tashlandi, ogohlantirish chiqdi,
  yakuniy tekshiruv `ok=True`, `failed_parts=[]`. Chuqur tadqiqot 1603 s (2 tuzatish raundi).
- Tavsiyalar: birinchi variantda 1 ta zid da’vo, qayta yozilgan variant tekshiruvdan o‘tdi (`ok=True`).

## 3. Yangi funksiyalar, haqiqiy stek va haqiqiy model (`new_features_probe.py`)

**IMF WEO (PR #70), jonli `api.imf.org`:** «consumer price» qidiruvi → PCPI, PCPIE, PCPIPCH, PCPIEPCH
(`available=True`); NGDP_RPCH + PCPIPCH importi (UZB, faqat haqiqiy yillar) → 34 qator,
`source=imf`, `is_sample=False`. Ikki urinishda ham bir xil.

**VAR / IRF / Johansen (PR #69), `gemma4:e4b` AI yordamchisi, IMF to‘plamida:**

| Savol | Planner tanlovi (3a / 3b) | Dastur tekshiruvi 3b | Vaqt 3b |
|---|---|---|---|
| «…o‘zaro dinamikani VAR modeli bilan baholang» | `var`, 1-farqlar / `var`, 1-farqlar | raqamlar hammasi tasdiqlandi, 1 da’vo tekshirildi, zidlik 0 | 178 s |
| «Inflyatsiyadagi kutilmagan zarba YaIM real o‘sishiga … qanday ta’sir qiladi?» | `irf`, impuls PCPIPCH → javob NGDP_RPCH, 10 davr / xuddi shunday | raqamlar tasdiqlandi, zidlik 0 | 143 s |
| «…uzoq muddatli muvozanat (kointegratsiya) bormi?» | `cointegration`, `det_order=0` / xuddi shunday | raqamlar tasdiqlandi, 2 da’vo, zidlik 0 | 129 s |

Planner 6/6 holatda kutilgan vositani tanladi (2 urinish × 3 savol).

**Probe xatosi (3a):** analiz tekshiruvining natijasida `ok` kaliti yo‘q (u `unverified` va `claims` dan iborat),
probe esa `ok` ni o‘qigan — shuning uchun IRF va Johansen sharhlari noto‘g‘ri «belgilangan» deb chiqqan.
Tuzatilgan probe (3b) `unverified` yoki `contradictions` bo‘yicha hukm qiladi. 3a dagi VAR sharhida esa dastur
haqiqatan bitta raqamni tasdiqlamagan: `p = 2.80e-119`. Hisob natijasi saqlanmagani (vaqtinchalik foydalanuvchi
o‘chirilgan) uchun bu raqam modelning xatosimi yoki tekshiruvchining yaxlitlash bilan bog‘liq xatosimi — **aniqlanmadi**.
3b probe endi tasdiqlanmagan raqam yonida hisobdagi eng yaqin qiymatlarni ham yozadi.

**Dastur tekshiruvi tutmagan sifat kamchiliklari (3b matnlarini o‘qib topildi):**
- VAR sharhi: «ADF p-qiymati 8.8025e-05 bo‘lib, H0: birlik ildiz rad etilmadi, bu natija H0 rad etildi degan
  xulosani beradi» — bitta jumlada ikki zid xulosa (hisob: rad etilgan). Matnda `$t-1$` LaTeX qoldiqlari bor.
- IRF sharhi: ma’lumot **yillik**, sharh esa davrlarni «oy» deb ataydi (3a da «chorak»). Davr birligi
  tekshirilmaydi.
- Johansen sharhi: inflyatsiya darajada statsionar (ADF p = 2.32e-09) — vosita bu haqda «Statsionar qator rangni
  sun’iy oshiradi» ogohlantirishini natijaga yozadi, sharh esa «uzoq muddatli muvozanat mavjud» deb xulosa qilgan
  (faqat «Johansen I(1) qatorlarni nazarda tutadi» deb eslatgan).

**OCR (PR #71):** matn qatlami yo‘q, faqat rasmdan iborat 1 betlik PDF (o‘zbek lotin va ingliz matni,
200 dpi, `pdftotext` bo‘sh). Worker: `status=ready`, `ocr_pages=1`, 5 s. Ajratilgan parcha:
«Hududiy investitsiyalar va iqtisodiy oʻsish Samarqand viloyatida asosiy kapitalga investitsiyalar 2024 yild…»
— «oʻ» to‘g‘ri tanilgan. Savolga javob: «Investitsiyalar Samarqand viloyatida oshgan [1].» Bu **sun’iy toza
skan**; haqiqiy telefon/skaner skanida sinalmagan.

## 4. Oflayn: kesh muddati o‘tgan, API tashqi tarmoqsiz (4–8)

1. `warm_cache.py` internet bilan — hamma qator `OK` (`4-warm-cache-online.log`).
2. API `offline.override.yml` bilan (proksi `127.0.0.1:9`); konteyner ichidan `api.openalex.org` → `ConnectError`.
   `connector_cache` dagi **304 ta yozuvning hammasi** (arxiv 79, crossref 104, imf 4, openalex 110, siat 5,
   worldbank 2) 2 kun orqaga surildi (`5-offline-setup.log`).
3. `warm_cache.py` oflayn (`6-…`): ikkala ilmiy qidiruv keshdan (28 va 20 ish), Crossref 10/10 va 5/10,
   mavzu yordamchisi ishladi, SIAT katalogi va 1299/1326 «stale copy: portal did not answer» belgisi bilan.
   Skript `exit 1` va «6 problem(s)» beradi — bu uning vazifasi (keshni yangilay olmadi); ma’lumot esa berildi.
   Crossref’da yo‘q 5 ta Zenodo DOI (internet bilan ham `bad_request`) oflayn «unavailable» — kutilgan.
4. IMF oflayn (`7-offline-imf.log`, `offline_imf_probe.py`): keshdagi import HTTP 201, 34 qator, `stale=True`,
   `is_sample=False`; keshda yo‘q `LUR` → HTTP 502 «IMF (api.imf.org) javob bermadi (ConnectError).»
5. API oddiy holatga qaytdi, `warm_cache.py` — hamma qator jonli `OK` (`8-…`).

World Bank importi bu oflayn sinovda alohida tekshirilmadi (`warm_cache.py` uni qamramaydi).

## Sinalmagan
- GPU noutbukda: VAR/IRF/Johansen sharhi, OCR tezligi, yangi worker image (4.8 GB) yuklash vaqti.
- Haqiqiy skanerlangan hujjat (sifatsiz skan, kirill, jadval).
- IMF so‘rov limiti (rasmiy hujjatda ko‘rsatilmagan).
- `gpu_monitor.py` haqiqiy NVIDIA GPU da.
