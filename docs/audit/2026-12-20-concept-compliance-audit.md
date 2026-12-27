# EconoAI: konseptual loyiha hisobotiga muvofiqlik auditi (2026-12-20)

> **Audit obyekti:** «Iqtisodiy ilmiy tadqiqotlar va iqtisodiy muammolarni tahlil qilishga mo‘ljallangan sun’iy
> intellekt platformasini yaratish bo‘yicha KONSEPTUAL LOYIHA HISOBOTI» (12 bo‘lim; foydalanuvchi yuklagan DOCX).
> **Tekshirilgan kod:** `develop` = `dea0fc1` (ilova kodi `97a160d` bilan bir xil, keyingi commit faqat hujjat).
> **Audit davomida kod o‘zgartirilmagan.** Yangi funksiya qo‘shilmagan. Faqat shu hujjat yozilgan.

## 0. Usul va baholash qoidalari

**Holatlar:**

| Holat | Ma’nosi | Talab qilinadigan dalil |
|---|---|---|
| **IMPLEMENTED** | Ishlaydi va tasdiqlangan | kod + endpoint + o‘tgan test **va** real ishga tushirish yoki haqiqiy API/hisob bilan test |
| **PARTIAL** | Bir qismi ishlaydi yoki faqat mock bilan tasdiqlangan | qaysi qismi bor, qaysi qismi yo‘qligi alohida yoziladi |
| **NOT IMPLEMENTED** | Kodda yo‘q yoki ishlamaydi | qidiruv natijasi yoki real rad javobi |

**Qoidalar:**
- Faqat hujjatda yozilgani yoki faqat soxta (mock) LLM bilan test o‘tgani uchun funksiya IMPLEMENTED deb hisoblanmagan.
- Arxitektura almashtirishlari ADR ga bog‘langan va avtomatik kamchilik deb baholanmagan (7-bo‘lim).
- «MVP darajasida mavjud» degani «konseptual talab to‘liq bajarilgan» degani emas.

**LLM sinov belgilari** (har bir AI funksiyasi uchun):
- **[LLM-real]** — lokal `gemma4:e4b` (Ollama, **faqat CPU**) bilan compose stekida bajarilgan; log ko‘rsatilgan.
- **[LLM-kichik]** — CI dagi `qwen2.5:0.5b` bilan; oqim ishlaydi, sifat baholanmaydi.
- **[LLM-mock]** — faqat soxta provayder bilan (integratsiya testlari).
- **[LLM kerak emas]** — natija deterministik kod bilan hisoblanadi.

### 0.1. Dalil manbalari (shu audit uchun qayta bajarilgan yoki mavjud loglar)

| Dalil | Natija | Qayerda |
|---|---|---|
| Backend testlari, lokal (`uv run pytest -q -rA`, Postgres+pgvector) | **423 passed**, 15 deselected | shu auditda, kod `97a160d` |
| CI, PR #12 (head `ed853a7`, run `pull_request`) | 7/7 job yashil: Backend 423 passed; Academic APIs (`-m live`) 12 passed; Docling 1 passed; DOCX LibreOffice 2 passed; golden 9+3 passed; Frontend; Compose e2e smoke ALL PASSED + Playwright 9 passed | GitHub Actions |
| Namoyish 3 marta, `--expect-llm --render --deep`, `gemma4:e4b` CPU | 3/3, **0 WARN, 0 FAIL** | `logs/2026-12-20-warnfix-demo-x3-b3f4c45.log` |
| Namoyish 3 marta (tuzatishlardan oldin) | 3/3, 3 WARN, 0 FAIL | `logs/2026-12-20-stage6-demo-x3-0a9deec.log` |
| Smoke `--expect-llm` (lokal stek; `.env` dagi model `gemma4:e4b`, log model nomini chiqarmaydi) | 68 PASS, ALL PASSED | `logs/2026-12-20-stage6-smoke-0a9deec.log` |
| Brauzer e2e (Playwright), lokal | 9/9 | `logs/2026-12-20-stage6-e2e-0a9deec.log` |
| Oflayn kesh tekshiruvi | o‘tdi | `logs/2026-12-20-offline-check.log` |
| **Yuklash va izolyatsiya bo‘yicha real sinov (shu auditda)** | ilova A da to‘liq | ishlab turgan compose stek |

---

## 1. Loyiha haqida umumiy ma’lumot

| Konsepsiya | Amalda | Holat |
|---|---|---|
| Nom: EconoAI (Economic Intelligence & Research Platform) | `CLAUDE.md`, UI (`apps/web/src/i18n/uz.ts`) | IMPLEMENTED |
| Maqsad: ilmiy tadqiqot + iqtisodiy muammo tahlili | ikki modul (A va B); boshqa modul qo‘shilmagan | IMPLEMENTED |
| Auditoriya: o‘qituvchi, tadqiqotchi, magistrant, talaba | o‘zbekcha UI; hisoblar email/parol bilan | IMPLEMENTED (texnik). Auditoriyada sinalmagan (6-bo‘lim) |

**Muvofiqlik:** yuqori. Bo‘lim deklarativ, kod bilan zid joy yo‘q.

## 2. Dolzarbligi

Bo‘lim funksional talab emas, asoslash. Unda sanalgan muammolar (manba izlash, adabiyot tahlili, metodologiya,
statistik ishlov, xulosa) 3.1-bo‘limda alohida tekshirilgan. Sanalgan mavzulardan **investitsiya va iqtisodiy o‘sish**
real ma’lumot bilan namoyishda bor. Inflyatsiya faqat ilmiy qidiruv va PDF orqali bor. Ishsizlik, ishlab chiqarish
samaradorligi va hududiy rivojlanish uchun tayyor modul yo‘q, faqat umumiy vositalar bor (3.2-bo‘lim).

---

## 3.1. Scientific Research AI

| # | Konsepsiya talabi | Holat | Dalil (kod → endpoint → test → real ishga tushirish) | LLM |
|---|---|---|---|---|
| 1 | Mavzu shakllantirish, dolzarb muammolar | **IMPLEMENTED** | `app/research/topics.py` → `POST /api/research/topics` → `test_topics_full_flow_with_query_builder`, `test_invalid_markers_and_invented_numbers_fail_the_check` (passed) → demo 4-ssenariy 6/6: `topics check: ok=True` | [LLM-real] |
| 2 | Xalqaro bazalardan izlash | **IMPLEMENTED** (OpenAlex, Crossref, arXiv); **PARTIAL** (Semantic Scholar, Scopus) | `app/connectors/{openalex,crossref,arxiv}.py`, `app/search/` → `POST /api/search`, `POST /api/search/query-builder` → `test_search_merges_sources_with_provenance`, live: `test_keyless_source_returns_real_works`, `test_golden_query_returns_works_with_doi` (CI live 12 passed) → demo: «at least 10 works with DOI (17 of 28)». S2: `semantic_scholar.py` kalitsiz 429, kalit bilan sinalmagan. Scopus: `scopus.py` → `test_scopus_without_key_sends_nothing_and_says_not_configured` (faqat `not_configured`) | so‘rov generatori [LLM-real] |
| 3 | Maqola, dissertatsiya, akademik materiallar tahlili | **PARTIAL** | Faqat PDF: `app/documents/service.py:store_upload` (`:76` `%PDF-` tekshiruvi) → `POST /api/documents`, `POST /api/documents/ask` → `test_process_document_stores_chunks_embeddings_and_fts`, `test_ask_answers_with_numbered_sources_and_pages`, Docling: `test_docling_extracts_text_tables_and_pages` (CI 1 passed) → demo: 2 PDF Docling bilan ajratildi, javoblar [n] bilan; ilova A: PDF `ready`, 2 sahifa, 7 bo‘lak. **DOCX rad etiladi** (ilova A: HTTP 415). Skan PDF uchun OCR o‘chiq (`config.py:87` `docs_ocr_enabled=False`). Hajm chegarasi 50 MB (`config.py:86`); katta dissertatsiya hajmida sinalmagan | Q&A [LLM-real] |
| 4 | Literature review | **IMPLEMENTED** (real model bilan faqat 1 marta) | `app/references/review.py` → `POST /api/library/review` → `test_review_streams_and_checks_citations`, `test_review_section_in_gost_report` → smoke (lokal stek): «review streamed by the local model and checked», tekshiruv `uncited_paragraphs=1` (ogohlantirish bilan). Chuqur tadqiqot ham sharh vazifasini bajaradi (4.1) | [LLM-real] ×1 |
| 5 | Metodologiyani tanlash va asoslash | **IMPLEMENTED** (tanlash va asoslash); hisob — 3.1.1 ga qarang | `app/research/methodology.py` (LLM faqat katalogdan `id` va `why` tanlaydi, `:167`), `app/research/methods_kb.py` → `GET /api/research/methods`, `POST /api/research/methodology` → `test_every_method_has_a_doi_and_a_known_tool`, `test_validate_answer_keeps_catalogue_methods_and_resolves_columns`, `test_methods_catalogue` → demo 6/6: «methods only from the catalogue, hypotheses with H0/H1» | [LLM-real] |
| 6 | Gipoteza va tadqiqot savollari | **IMPLEMENTED** | `methodology.py` (`research_questions`, H0/H1 kodda) → `POST /api/research/hypotheses/test` → `test_h0_h1_and_params_are_built_by_code`, `test_panel_verdict_follows_hausman`, `test_methodology_validates_against_dataset_then_hypothesis_is_tested` → demo: «verdict computed», «model chosen by Hausman: fe» | savollar [LLM-real]; test [LLM kerak emas] |
| 7 | Statistik va ekonometrik hisob | **IMPLEMENTED** (5 vosita) | `app/analysis/tools.py:24` `TOOLS`: describe, correlation, ols, panel, forecast → `POST /api/analysis/runs` → golden: `test_ols_matches_nist_longley`, `test_panel_matches_baltagi_grunfeld` (CI golden 9+3 passed) → demo: panel FE/RE + Hausman, prognoz | [LLM kerak emas] |
| 8 | Natijalarni tahlil qilish, xulosa | **IMPLEMENTED** | `app/analysis/assistant.py:interpret`, `app/analysis/numbers.py:check_numbers` → `POST /api/analysis/ask`, `POST /api/analysis/runs/{id}/interpret` → `test_plan_compute_interpret_and_flag_invented_number`, `test_numbers_in_plan_text_never_become_results` → demo 6/6: «AI interpretation in Uzbek streamed», `number check: 6 numbers, unverified=[]` | [LLM-real] |
| 9 | Maqola, dissertatsiya, konferensiya materiali tayyorlashga yordam | **PARTIAL** | `app/reports/` → `POST /api/reports/docx` (jadval, grafik, AI sharhi, sharh, chuqur tadqiqot bo‘limi, bibliografiya) → `test_docx_report_contents_apa`, `test_libreoffice_opens_report` → demo: APA/GOST DOCX, LibreOffice PDF 5 sahifa. To‘liq maqola yoki dissertatsiya matni yozilmaydi; maqola tuzilmasi va jurnal talablari bo‘yicha yordam yo‘q | sharh qismlari [LLM-real] |
| 10 | Iqtiboslarni standart bo‘yicha rasmiylashtirish | **IMPLEMENTED** | `app/references/` (APA 7, GOST R 7.0.100-2018) → `POST /api/library`, `POST /api/library/doi` → `test_apa_article`, `test_gost_cyrillic_labels_and_author_rules`, live `test_lookup_doi_live` → demo: «bibliography with saved works, data source and software» | [LLM kerak emas] |

### 3.1.1. Metodologiya katalogidagi 8 usul

Manba: `app/research/methods_kb.py` (`Method.tool`), `GET /api/research/methods` (`available`), test
`test_every_method_has_a_doi_and_a_known_tool`, demo log: «catalogue: 8 methods, 4 computed by EconoAI, the rest marked as not computed».

| Usul (`id`) | EconoAI hisoblaydimi | Vosita | Gipoteza testida | Holat |
|---|---|---|---|---|
| Tavsifiy statistika va korrelyatsiya (`descriptive_correlation`) | **Ha** | `describe`, `correlation` (`descriptive.py`) | yo‘q | real hisob |
| OLS, robust xatolar (`ols_robust`) | **Ha** | `ols` (`regression.py`) | **ha** (`methodology.py:89` `tool: ols|panel`) | real hisob, golden test |
| Panel FE/RE + Hausman (`panel_fe_re`) | **Ha** | `panel` (`panel.py`, linearmodels) | **ha** | real hisob, golden test |
| ARIMA / ETS (`arima_ets`) | **Ha** | `forecast` (`forecast.py`, statsmodels) | yo‘q | real hisob |
| Birlik ildiz — Dickey–Fuller (`unit_root`) | **Ha** (P1-2, 2026-12-20; audit paytida yo‘q edi) | `unit_root` (`timeseries.py`, statsmodels) | yo‘q | real hisob, mustaqil numpy tekshiruvi |
| Kointegratsiya, ECM (`cointegration`) | **Yo‘q** | `None` | — | faqat tavsiya |
| VAR va Granger (`granger_var`) | **Qisman** (P1-2, 2026-12-20): faqat juft Granger F testi | `granger` (`timeseries.py`, statsmodels) | yo‘q | real hisob; to‘liq VAR/IRF yo‘q |
| Farqlar farqi (`difference_in_differences`) | **Yo‘q** | `None` | — | faqat tavsiya |

*Yangilanish 2026-12-20 (P1-2):* ADF va Granger testlari qo‘shildi — `docs/audit/2026-12-20-p1-adf-granger.md`.
Katalogda endi 6 usul hisoblanadi (Granger — faqat juft F testi). Kointegratsiya va DiD hali hisoblanmaydi.

UI hisoblanmaydigan usulni «EconoAI da hisoblanmaydi» deb ko‘rsatadi (`as_dict()["available"]`). Bu holat namoyishda
yashirilmasligi kerak.

**3.1 xulosasi.**
- Bajarilgan: 10 banddan 8 tasi IMPLEMENTED, 2 tasi PARTIAL (3 va 9).
- Kamchiliklar: DOCX va skan PDF tahlili yo‘q; Scopus va Semantic Scholar tasdiqlanmagan; maqola yozishga yordam faqat
  hisobot darajasida; literature review real model bilan bir marta sinalgan.
- **Funksional muvofiqlik: yuqori (≈ 90%, 9/10 ball; PARTIAL = 0.5).** Sifat jihatidan esa hamma real sinov bitta
  modelda (`gemma4:e4b`, CPU) va ekspert yoki foydalanuvchi bahosisiz o‘tgan.

## 3.2. Economic Problem Analysis AI

| # | Konsepsiya talabi | Holat | Dalil | LLM |
|---|---|---|---|---|
| 1 | Makro va mikro muammolarni aniqlash va tahlil qilish | **PARTIAL** | Umumiy vositalar (`tools.py`) va World Bank (`app/datasources/worldbank.py`, `POST /api/datasets/worldbank`, `test_import_creates_dataset_with_provenance_then_uses_cache`, live `test_uzbekistan_inflation_real_values`). Mikro darajada faqat foydalanuvchi yuklagan ma’lumot. «Muammoni aniqlash» uchun alohida vosita yo‘q | — |
| 2 | Inflyatsiya, ishsizlik, o‘sish, daromad dinamikasi | **PARTIAL** | WDI ko‘rsatkichini import qilib (live test: O‘zbekiston inflyatsiyasi), `describe`/`forecast` bilan tahlil qilish mumkin. Bu mavzular uchun tayyor ssenariy yoki panel yo‘q. Namoyishda faqat YHM va investitsiya | — |
| 3 | Hudud va tarmoqlarni baholash | **PARTIAL** | Hududlar: SIAT namoyish paneli (14 hudud × 16 yil, `demo/data/`, ADR-015), `panel` vositasi, demo 2-ssenariy. SIAT jonli connector yo‘q. *Yangilanish 2026-12-23:* SIAT jonli connectori qo‘shildi (ADR-019, 15.1). Tarmoq kesimidagi namoyish ma’lumoti yo‘q | — |
| 4 | Investitsiya, ishlab chiqarish, eksport-import, mehnat bozori | **PARTIAL** | Investitsiya — real ma’lumot bilan (demo). Qolganlari WDI yoki yuklangan fayl bilan tahlil qilinishi mumkin, lekin sinalmagan | — |
| 5 | Ko‘rsatkichlar orasidagi bog‘liqlik | **IMPLEMENTED** | `correlation`, `ols` → `test_correlation_detects_linear_relation`, `test_ols_matches_nist_longley` | [LLM kerak emas] |
| 6 | Statistik va ekonometrik modellar | **PARTIAL** | OLS va panel FE/RE + Hausman (golden testlar). VAR, kointegratsiya, birlik ildiz, DiD yo‘q (3.1.1) | [LLM kerak emas] |
| 7 | Prognoz | **IMPLEMENTED** (statistik) | `forecast.py` (ARIMA AIC to‘ri, ETS, naive bazasi, holdout, ishonch oralig‘i) → `GET /api/analysis/runs/{id}/chart.svg` → `test_forecast_trend_series_with_interval_and_naive_baseline`, `test_forecast_chart_svg_with_interval` → demo: «forecast 2026–2028 with confidence interval». ML prognoz — 4.6 ga qarang | [LLM kerak emas] |
| 8 | Sabab va oqibatni aniqlash | **NOT IMPLEMENTED** | Sababiyat usullari (DiD, IV, Granger) kodda yo‘q. Tizim aksincha ogohlantiradi: `recommendations.py` qoida 3, metodlar katalogi «korrelyatsiya sababiyatni isbotlamaydi» | — |
| 9 | Muqobil iqtisodiy ssenariylarni modellashtirish | **NOT IMPLEMENTED** | Kodda «what-if» yoki ssenariy vositasi yo‘q (`tools.py` registri; `scenario` so‘zi bo‘yicha qidiruv natija bermadi) | — |
| 10 | Ilmiy asoslangan yechim va tavsiyalar | **IMPLEMENTED** | `app/research/recommendations.py` → `POST /api/research/recommendations` → `test_recommendations_cite_result_and_sources_and_are_checked`, `test_uncited_recommendation_and_invented_number_fail` → demo 6 marta: 5 tasida `recommendations check: ok=True`, bittasida ogohlantirish (PR #11 dan oldin); PR #11 dan keyin 3/3 toza | [LLM-real] |

**3.2 xulosasi.**
- Bajarilgan: hisob yadrosi (bog‘liqlik, regressiya, panel, prognoz) va dalilga asoslangan tavsiyalar.
- Kamchiliklar: sabab-oqibat va ssenariy modellashtirish yo‘q; mavzular (inflyatsiya, ishsizlik, tarmoqlar, eksport)
  uchun tayyor ma’lumot va ssenariylar yo‘q; ochiq ma’lumot faqat World Bank.
- **Funksional muvofiqlik: o‘rtacha (≈ 55%, 5.5/10 ball).**

---

## 4. Intellektual imkoniyatlar

| # | Imkoniyat | Holat | Dalil |
|---|---|---|---|
| 4.1 | Deep Research | **IMPLEMENTED** | `app/research/deep/graph.py` (LangGraph: plan → search → write → synthesize → check → revise → assemble; ADR-016), worker vazifasi → `POST/GET/DELETE /api/research/deep` → `test_worker_runs_the_job_end_to_end`, `test_research_section_in_docx_report` (soxta LLM) → **[LLM-real]** 6 marta yakunlangan; PR #11 dan keyin 3/3 `ok=True`, har safar birinchi tekshiruvda 1–2 qism revise bilan tuzatilgan. Brauzer e2e faqat navbatga qo‘yish va o‘chirishni tekshiradi |
| 4.2 | Open Data Integration (World Bank, IMF, UN, OECD, O‘zbekiston rasmiy statistikasi) | **PARTIAL** | World Bank: IMPLEMENTED (`worldbank.py`, v2 + Data360 zaxirasi, live test CI). **IMF, UN, OECD: NOT IMPLEMENTED** (`app/datasources/` da faqat `worldbank.py`). O‘zbekiston statistikasi: faqat namoyish fayllari (`scripts/make_demo_data.py`, SIAT SDMX, CC BY 4.0, ADR-015), jonli connector yo‘q, foydalanish shartlari aniqlanmagan |
| 4.3 | Document Intelligence (PDF, DOCX, XLSX, CSV) | **PARTIAL** | 4.3.1 ga qarang: PDF, XLSX, CSV IMPLEMENTED; **DOCX NOT IMPLEMENTED** |
| 4.4 | Data Analysis (katta hajm, tozalash, statistik ko‘rsatkichlar, grafiklar) | **PARTIAL** | Tozalash hisoboti: `app/datasets/` → `test_uzbek_csv_semicolon_decimal_comma_space_thousands`, `test_invalid_numbers_are_counted_not_hidden`. Grafiklar: `app/analysis/charts.py` (SVG). «Katta hajm» sinalmagan; yuklash chegarasi 50 MB |
| 4.5 | Econometric Analysis (regressiya, korrelyatsiya, vaqt qatorlari, panel) | **IMPLEMENTED** (sanalgan usullar uchun) | `tools.py`; golden testlar NIST Longley, Baltagi Grunfeld. «Boshqa ekonometrik usullar» (3.1.1 dagi 4 usul) yo‘q |
| 4.6 | Economic Forecasting (statistik va ML, aniqlik va noaniqlik) | **PARTIAL** | Statistik prognoz, ishonch oralig‘i va holdout bor (`forecast.py`). **Machine Learning modellari yo‘q**: `scikit-learn` `pyproject.toml` da yo‘q |
| 4.7 | Report Generation | **IMPLEMENTED** | `app/reports/` → `POST /api/reports/docx` → `test_docx_report_contents_apa`, `test_docx_report_gost_numbered_and_citation_number`, CI `docx_render` 2 passed → demo: DOCX → LibreOffice PDF. **MS Word da tekshirilmagan** |

### 4.3.1. Fayl yuklash va tahlil (har bir format alohida)

| Format | Endpoint | Kod | Test (natija) | Real sinov | Holat |
|---|---|---|---|---|---|
| **XLSX** (`.xlsx`, `.xlsm`) | `POST /api/datasets` | `datasets/service.py:18` `ALLOWED_EXT` | `test_xlsx_upload_with_sheet`, `test_xlsx_typed_cells_and_sheet_choice` (passed) | ilova A: HTTP 201, 16 qator, 9 ustun → `describe` natijasi; demo: 224 qatorli panel → FE/RE | **IMPLEMENTED** |
| **CSV** (`.csv`, `.tsv`, `.txt`) | `POST /api/datasets` | shu | `test_csv_upload_types_report_and_preview`, `test_uzbek_csv_semicolon_decimal_comma_space_thousands`, `test_cp1251_cyrillic_csv` (passed) | ilova A: HTTP 201, 16 qator → `describe` natijasi | **IMPLEMENTED** |
| **PDF** | `POST /api/documents` → worker `parse_document` → `POST /api/documents/ask` | `documents/service.py:store_upload`, `documents/parser.py:parse_pdf` | `test_upload_stores_file_and_queues_parse_job`, `test_retrieval_hybrid_finds_relevant_chunk_with_page`, Docling testi (CI 1 passed) | ilova A: `ready`, 2 sahifa, 7 bo‘lak (birinchi sinovda 70 s); demo: 2 PDF + iqtibosli javob [LLM-real] | **IMPLEMENTED** (raqamli PDF). Skan PDF — OCR o‘chiq |
| **DOCX** | — | `documents/service.py:76`: faqat `%PDF-` qabul qilinadi | — | ilova A: `/api/documents` → **HTTP 415** «Hozircha faqat PDF fayllar qabul qilinadi.»; `/api/datasets` → **HTTP 422** «XLSX faylni ochib bo‘lmadi» | **NOT IMPLEMENTED** |

**4-bo‘lim xulosasi.** 7 banddan 3 tasi IMPLEMENTED, 4 tasi PARTIAL. **Muvofiqlik: ≈ 71% (5/7 ball).**

---

## 5. Ishlash prinsipi

| Qadam | Holat | Dalil |
|---|---|---|
| 1. Topshiriqni kiritish | IMPLEMENTED | har bir modulda o‘z shakli (web: `/search`, `/documents`, `/analysis`, `/research`, `/reports`, `/chat`) |
| 2. AI topshiriq maqsadini aniqlaydi | **PARTIAL** | Yagona «topshiriq → vosita» marshrutlash yo‘q. Modul ichida bor: so‘rov generatori [LLM-real]; tahlilda vosita tanlash (`assistant.py:parse_plan/validate_plan`; `test_plan_is_repaired_once`) — **faqat mock bilan tasdiqlangan**: namoyish va smoke vositani aniq beradi («explicit tool: no planning needed»), real model bilan rejalashtirish logi yo‘q. AI suhbat (`app/chat/`) vositalarni chaqirmaydi |
| 3. Manba va ma’lumot izlaydi | IMPLEMENTED | qidiruv (3.1-2), World Bank (4.2), chuqur tadqiqot (4.1) |
| 4. Qayta ishlaydi va tekshiradi | IMPLEMENTED | tozalash hisoboti; raqam tekshiruvi (`numbers.py`); iqtibos tekshiruvi (`references/review.py:check_review`, `deep/checks.py:check_part`) |
| 5. Hisob-kitob qiladi | IMPLEMENTED | `tools.py`, golden testlar |
| 6. Xulosa shakllantiradi | IMPLEMENTED | sharh, tavsiyalar, chuqur tadqiqot [LLM-real] |
| 7. Grafik, jadval, manba, tavsiya bilan taqdim etadi | IMPLEMENTED | SVG grafiklar, DOCX hisobot |
| Bir nechta ixtisoslashgan AI agentlari | **PARTIAL** | Faqat chuqur tadqiqotda: LangGraph tugunlari (reja, izlash, yozish, tekshirish, qayta ishlash; ADR-005, ADR-016). Mustaqil agentlar tizimi yoki orkestrator yo‘q |

**Xulosa:** jarayon modul ichida ishlaydi. Konsepsiyadagi «bitta kirish, AI o‘zi vosita tanlaydi» tamoyili yo‘q.
**Muvofiqlik: ≈ 88% (7/8 ball)** qadamlar bo‘yicha. Lekin markaziy marshrutlash yo‘qligi muhim farq.

## 6. Foydalanuvchilar

| Talab | Holat | Dalil |
|---|---|---|
| 10–30 foydalanuvchi uchun hisoblar | IMPLEMENTED (texnik) | `POST /api/auth/register` (taklif kodi bilan), CLI `create-user` → `test_registration_closed_without_invite_code`, `test_cli_create_user` |
| To‘rt foydalanuvchi guruhi uchun ishlatilishi | **NOT IMPLEMENTED** (sinov) | Hech bir professor, tadqiqotchi, magistrant yoki talaba platformani sinamagan. Barcha sinovlar vaqtinchalik `@example.invalid` hisoblari bilan dasturiy o‘tkazilgan |

**Muvofiqlik:** texnik tayyorlik bor, foydalanuvchi tasdig‘i yo‘q.

## 7. Texnologik va infratuzilmaviy yechim

Almashtirishlar kamchilik deb baholanmaydi: ular ADR orqali asoslangan va foydalanuvchi tomonidan tasdiqlangan
qarorlar. Faqat ADR va'dasi kodda bajarilmagan joy kamchilik sifatida qayd etiladi.

| Konsepsiya | Amalda | Asos | Muvofiqlik |
|---|---|---|---|
| Frontend: Next.js + TypeScript | `apps/web` (Next.js 16) | ADR-008 | mos |
| Backend va AI Core: Python + FastAPI | `services/api` (Python 3.11, FastAPI); Go ishlatilmaydi | ADR-001 | mos |
| Orkestratsiya: LangGraph | `app/research/deep/` (faqat ko‘p bosqichli oqim) | ADR-005, ADR-016 | mos (doirasi cheklangan) |
| PostgreSQL | PostgreSQL 16 | ADR-003 | mos |
| Vector DB: Qdrant | **pgvector** | ADR-003 (qabul qilingan, 2026-12-19) | asoslangan almashtirish |
| Kesh va navbat: Redis | **Postgres navbati** (`SELECT … FOR UPDATE SKIP LOCKED`) | ADR-004 | asoslangan almashtirish |
| S3-mos ombor | **lokal volume** | ADR-007 | asoslangan almashtirish. **Lekin** ADR-007 va'da qilgan `Storage` interfeysi kodda yo‘q: fayllar to‘g‘ridan-to‘g‘ri diskka yoziladi (`documents/service.py:34 upload_dir`, `datasets/service.py:28 datasets_dir`). S3 ga o‘tish kodni o‘zgartirishni talab qiladi |
| Lokal ochiq vaznli LLM | Ollama + `gemma4:e4b`, `bge-m3` embedding | ADR-009, ADR-010 | mos |
| Inference: vLLM yoki boshqa | **Ollama** (native adapter); vLLM OpenAI-mos adapter orqali ulanishi mumkin, sinalmagan | ADR-002, ADR-009 | asoslangan almashtirish |
| Gibrid AI (lokal + bulut) | `app/llm/` Ollama, OpenAI, Anthropic adapterlari; local-first marshrut; bulut sukut bo‘yicha o‘chiq | ADR-002, ADR-009 | **PARTIAL**: bulut adapterlari faqat mock bilan (`test_llm_adapters.py`); haqiqiy kalit bilan sinalmagan |
| SciPy, Statsmodels, Scikit-learn | SciPy, statsmodels, linearmodels bor; **scikit-learn yo‘q** | ADR-008, ADR-012 | PARTIAL (ML prognoz yo‘q, 4.6) |

**Qo‘shimcha cheklov:** RTX 3060 (6 GB) noutbukda hech bir model sinalmagan. `scripts/bench_llm.py` tayyor, natija
yo‘q. CPU dagi o‘lchov (2.2–3.7 tok/s, `logs/2026-12-20-bench-cpu-no-gpu.log`) GPU benchmarki emas.

## 8. Axborot xavfsizligi

| Da’vo | Holat | Kod | Test (natija) / real tekshiruv |
|---|---|---|---|
| Autentifikatsiya | **IMPLEMENTED** | `app/auth/service.py`, `app/api/auth.py` | `test_password_is_argon2id_hash`, `test_login_sets_httponly_cookie_and_me_works`, `test_session_token_is_stored_hashed`, `test_logout_revokes_server_side_session`, `test_expired_session_is_rejected`, `test_lockout_after_repeated_failures`, `test_inactive_user_cannot_login`, `test_cross_site_post_is_refused` (hammasi passed); smoke: «session cookie is HttpOnly + SameSite=Lax», «cross-site login POST is refused (CSRF)» |
| Ro‘yxatdan o‘tishni cheklash | **IMPLEMENTED** | taklif kodi | `test_registration_closed_without_invite_code`, `test_registration_with_invite_code` |
| **Rollarni boshqarish** | **NOT IMPLEMENTED** (audit paytida; *yangilanish 2026-12-20:* P1 bandi 2 bajarildi, 9-bo‘limga qarang) | `users.role` ustuni (`db/models.py:74`, cheklov `:81`), CLI `--admin` (`cli.py:44`), `/api/auth/me` rolni qaytaradi (`api/auth.py:32`) | **Hech bir endpoint rolni tekshirmaydi** (`role` bo‘yicha qidiruv: avtorizatsiyada ishlatilgan joy yo‘q). Admin uchun alohida imkoniyat yoki UI yo‘q. Rol bo‘yicha test yo‘q |
| **Ruxsatlar (ma’lumotga kirish)** | **PARTIAL** | har bir obyekt `user_id` bilan; `get_owned_*` (masalan `documents/service.py:101`) | `test_documents_are_private_to_owner`, `test_owner_only_patch_and_delete`, `test_owner_only_and_cascade_delete`, `test_users_cannot_see_each_others_conversations`, `test_foreign_run_and_works_are_404`, `test_login_required_and_own_runs_only` (passed); ilova A: B foydalanuvchi A ning dataset, hujjat va tahlil natijasiga → **404**. Faqat «egasi ko‘radi» modeli bor. Ulashish, guruh, kafedra darajasidagi ruxsat yo‘q |
| **Maxfiylik** (tashqi AI ga yuborishdan oldin) | **IMPLEMENTED** (mock provayderlar bilan tasdiqlangan; bulut real sinalmagan) | `app/llm/router.py`, maxfiylik detektori, `LLM_CLOUD_ENABLED` sukut bo‘yicha `false` | `test_local_only_plans_never_contain_cloud`, `test_local_only_never_falls_back_to_cloud`, `test_cloud_keys_alone_do_not_enable_cloud`, `test_confidential_dataset_never_reaches_cloud`, `test_ask_confidential_document_never_goes_to_cloud`, `test_sensitive_data_makes_conversation_local_only_and_never_reaches_cloud`, `test_sensitive_area_is_rejected_before_anything_leaves_the_server` (passed); smoke: «cloud APIs are off by default», «sensitive data -> conversation becomes local-only» |
| **Zaxira nusxa (backup)** | **NOT IMPLEMENTED** | Compose da backup xizmati, skript yoki hujjatlashtirilgan tartib yo‘q (`backup`/`pg_dump` bo‘yicha qidiruv natija bermadi). `docker compose down -v` ma’lumotni butunlay o‘chiradi | — |
| Natija manba, metodologiya va tekshiruv bilan | **IMPLEMENTED** | `Provenance` (source, retrieved_at, is_sample), raqam va iqtibos tekshiruvlari | `test_search_merges_sources_with_provenance`, `test_plan_compute_interpret_and_flag_invented_number`, `test_invalid_markers_and_invented_numbers_fail_the_check`; demo: har AI matni uchun `check: ok=…` |
| Maxfiy kalitlar repozitoriyda yo‘q | IMPLEMENTED | `.env` git da yo‘q, `.env.example` bo‘sh qiymatlar bilan | PR diff tekshiruvlari (`2026-12-20-stage6-acceptance.md` §4) |

**8-bo‘lim xulosasi.** Autentifikatsiya, egasiga asoslangan kirish va maxfiylik marshrutlash yaxshi tasdiqlangan.
Konsepsiyada aniq aytilgan **rollar va ruxsatlarni boshqarish** hamda **zaxira nusxa** yo‘q.
**Muvofiqlik: ≈ 58% (3.5/6 ball: autentifikatsiya, maxfiylik, manbali natija — 1; ruxsatlar — 0.5; rollar, backup — 0).**

## 9. Amalga oshirish bosqichlari: ehtiyotkor qayta baho

Avvalgi qisqa javobda «1–4-bosqichlar bajarilgan» deyilgan edi. Bu **ortiqcha umumlashtirish**. To‘g‘risi:
1–4-bosqichlarning **MVP yadrosi** bor, lekin har bir bosqichda konseptual talablarning bir qismi bajarilmagan.

| Konsepsiya bosqichi | Holat | Bajarilgan | Bajarilmagan |
|---|---|---|---|
| 1. Talablar va texnik loyiha | **IMPLEMENTED** | audit (`2026-12-19-repository-audit.md`), arxitektura, 17 ADR | — |
| 2. Asosiy AI platformasi | **PARTIAL** | foydalanuvchilar tizimi, LLM qatlami, web UI, hujjatlar, ma’lumotlar bazasi | rollar va ruxsatlar (8), backup, S3/`Storage` interfeysi |
| 3. Ilmiy tadqiqot moduli | **PARTIAL** (MVP yadrosi bor) | Deep Research, qidiruv, PDF tahlili, mavzu, metodologiya, sharh | DOCX tahlili, skan PDF, Scopus, Semantic Scholar kaliti, maqola yozishga yordam |
| 4. Iqtisodiy tahlil moduli | **PARTIAL** | statistik tahlil, OLS/panel, prognoz, World Bank | IMF, UN, OECD, jonli SIAT; sabab-oqibat; ssenariylar; ML prognoz; 4 katalog usuli |
| 5. Sinov va takomillashtirish (o‘qituvchilar bilan) | **NOT IMPLEMENTED** | faqat dasturiy sinovlar (423 test, e2e, namoyish 3×) | foydalanuvchi sinovi, ekspert bahosi |
| 6. Joriy etish | **NOT IMPLEMENTED** | lokal `docker compose` | server profili (`search`, `server`/Caddy) yo‘q; kafedrada ishlatilmagan |

**Muvofiqlik: ≈ 42% (2.5/6 ball: 1-bosqich 1, 2–4-bosqichlar 0.5 dan).**

## 10. Kutilayotgan natijalar

| # | Natija | Holat | Izoh |
|---|---|---|---|
| 1 | Kafedra uchun ixtisoslashgan AI platforma | PARTIAL | MVP lokal ishlaydi; kafedrada joriy etilmagan |
| 2 | AI dan ilmiy tadqiqotda foydalanish imkoniyati | PARTIAL | imkoniyat bor; foydalanuvchilar sinamagan |
| 3 | Manba izlash va tahlil takomillashadi | IMPLEMENTED (texnik) | 3.1-2, 3.1-3 |
| 4 | Hisob-kitobni avtomatlashtirish | IMPLEMENTED (5 vosita) | 3.1-7 |
| 5 | Real ma’lumot asosida muammo o‘rganish | PARTIAL | World Bank va SIAT namoyish fayllari |
| 6 | Prognoz va modellar | PARTIAL | statistik prognoz bor; ML va ssenariy yo‘q |
| 7 | Xulosa va tavsiya tayyorlash | IMPLEMENTED | 3.2-10, [LLM-real] |
| 8 | Raqamli infratuzilma | PARTIAL | lokal stek; backup va server yo‘q |

## 11. Istiqbol

Bu bo‘lim kelajak haqida, joriy bajarilish bahosi berilmaydi. Kengaytirishga to‘sqinlik qiladigan texnik nuqtalar:
- foydalanuvchi soni oshganda rollar va backup zarur bo‘ladi;
- S3 ga o‘tish uchun `Storage` interfeysi kerak;
- serverda ishlash uchun deploy profili kerak.

## 12. Xulosa bo‘limi bilan solishtirish

Konsepsiya xulosasidagi «yagona intellektual platforma» va «prognoz, xulosa va tavsiyalarni birlashtirish» MVP
darajasida bor, lekin modullar alohida sahifalarda ishlaydi (5-bo‘lim). «Tahlil markazi» darajasi uchun 5–6-bosqichlar
(sinov va joriy etish) bajarilishi kerak.

---

## 13. Yakuniy baholar

**Ball hisobi:** IMPLEMENTED = 1, PARTIAL = 0.5, NOT IMPLEMENTED = 0. 7-bo‘lim (texnologiyalar) ballga kiritilmagan,
chunki almashtirishlar ADR qarorlari.

| Bo‘lim | Band | Ball | Foiz |
|---|---|---|---|
| 3.1 Scientific Research AI | 10 | 9.0 | 90% |
| 3.2 Economic Problem Analysis AI | 10 | 5.5 | 55% |
| 4 Intellektual imkoniyatlar | 7 | 5.0 | 71% |
| 5 Ishlash prinsipi | 8 | 7.0 | 88% |
| 8 Xavfsizlik | 6 | 3.5 | 58% |
| 9 Bosqichlar | 6 | 2.5 | 42% |
| **Jami** | **47** | **32.5** | **≈ 69%** |

- **Umumiy konsepsiyaga muvofiqlik:**
  - funksional qamrov MVP darajasida **≈ 69%**;
  - konsepsiyaning to‘liq bajarilishi (foydalanuvchi sinovi, joriy etish, xavfsizlik to‘liqligi bilan) bundan
    **ancha past**: 5- va 6-bosqichlar boshlanmagan, AI sifati ekspert tomonidan baholanmagan, GPU da sinalmagan.
- **Scientific Research AI:** **yuqori (≈ 90%)**. Asosiy zanjir (mavzu → izlash → PDF → sharh → metodologiya →
  gipoteza → hisob → hisobot) haqiqiy model bilan ishlagan. Bo‘shliqlar: DOCX va skan PDF, Scopus, maqola yozish.
- **Economic Problem Analysis AI:** **o‘rtacha (≈ 55%)**. Hisob yadrosi va tavsiyalar kuchli. Sabab-oqibat,
  ssenariylar, ochiq ma’lumot manbalari va mavzuga oid tayyor ma’lumotlar yo‘q.

### 13.1. Haqiqiy LLM bilan sinalgan funksiyalar (alohida ro‘yxat)

| Funksiya | Model | Necha marta | Log |
|---|---|---|---|
| Ilmiy so‘rov generatori | `gemma4:e4b` CPU | 6 (namoyish 2×3) | `warnfix-demo-x3`, `stage6-demo-x3` |
| PDF bo‘yicha iqtibosli javob | `gemma4:e4b` CPU | 6×2 savol + smoke | shu + `stage6-smoke` |
| Tahlil natijasini sharhlash (raqam tekshiruvi bilan) | `gemma4:e4b` CPU | 6 + smoke | shu |
| Mavzu takliflari | `gemma4:e4b` CPU | 6 | shu |
| Metodologiya (usul va gipoteza tanlash) | `gemma4:e4b` CPU | 6 + smoke | shu |
| Dalilga asoslangan tavsiyalar | `gemma4:e4b` CPU | 6 + smoke (PR #11 dan keyin 3/3 toza) | shu |
| Chuqur tadqiqot (to‘liq yakunlangan) | `gemma4:e4b` CPU | 6 (4 tasida `ok`; PR #11 dan oldin 2 tasida qismlar o‘tmagan, keyin 3/3 `ok`) | shu |
| Adabiyotlar sharhi | `gemma4:e4b` CPU | 1 (smoke; tekshiruv 1 iqtibossiz xatboshi topgan) | `stage6-smoke` |
| AI suhbat (oqim, tarix) | `gemma4:e4b` CPU; CI da `qwen2.5:0.5b` | smoke + Playwright `06-chat-llm` | `stage6-smoke`, `stage6-e2e`, CI |

**Faqat mock bilan sinalgan yoki real tasdig‘i yo‘q:**
- tahlilda AI vosita tanlashi (rejalashtirish): real model bilan log yo‘q;
- OpenAI va Anthropic adapterlari: kalit yo‘q;
- maxfiylik marshrutining bulutga **yubormaslik** xatti-harakati: soxta bulut provayderi bilan;
- chuqur tadqiqot web tabida natijani kutish: brauzerda sinalmagan.

**LLM kerak bo‘lmagan, deterministik:** gipoteza testi, barcha hisoblar, prognoz, iqtiboslar, DOCX.

## 14. Eng muhim 10 ta kamchilik

1. **Foydalanuvchi sinovi yo‘q** (konsepsiya 5-bosqichi). AI matnlarining o‘zbekcha sifati ekspert tomonidan baholanmagan.
2. **GPU da sinalmagan.** Barcha real LLM natijalari CPU va bitta modelga (`gemma4:e4b`) tegishli. Chuqur tadqiqot CPU da ~23–24 daqiqa.
3. **Ochiq ma’lumot faqat World Bank.** IMF, UN, OECD va jonli O‘zbekiston statistikasi yo‘q. *Yangilanish 2026-12-23:* SIAT connectori qo‘shildi (15.1).
4. **Sabab-oqibat tahlili va ssenariy modellashtirish yo‘q** (3.2-8, 3.2-9).
5. **Rollar va ruxsatlarni boshqarish yo‘q.** Rol saqlanadi, lekin hech qayerda tekshirilmaydi.
6. **Zaxira nusxa (backup) yo‘q.**
7. **DOCX hujjat tahlili yo‘q** (real 415). Skan PDF uchun OCR o‘chiq.
8. **Ekonometrika va prognoz doirasi tor:** 8 usuldan 4 tasi hisoblanmaydi; ML prognoz yo‘q.
9. **Markaziy «topshiriq → vosita» marshrutlash yo‘q.** AI vosita tanlashi real model bilan tasdiqlanmagan. Suhbat vositalarni chaqirmaydi.
10. **Joriy etishga tayyor emas:**
    - server deploy profili yo‘q;
    - ADR-007 dagi `Storage` interfeysi yo‘q;
    - Scopus, Semantic Scholar va bulut modellari kalit bilan sinalmagan;
    - DOCX MS Word da tekshirilmagan.

## 15. Keyingi ishlar (P0/P1/P2)

Har qanday yangi funksiya alohida tasdiq, test va (kerak bo‘lsa) ADR bilan qilinadi. Doira faqat A va B modullari.

**P0 — namoyish uchun majburiy (yangi funksiya emas, tekshiruv va tayyorlik):**
1. RTX 3060 noutbukda `bench_llm.py`, `warm_cache.py`, namoyish `--expect-llm --deep`, Wi‑Fi o‘chiq holatda
   sinov (`docs/user-guide/namoyish-noutbuk.md`).
2. Tahlilda AI vosita tanlashini (vositasiz savol) real model bilan sinash. O‘tmasa, namoyishda vositani aniq tanlash.
   *Bajarildi 2026-12-20:* PASS 13 · WARN 5 · FAIL 0. Panel savolida AI 3/3 holatda OLS ni tanladi (ikki marta
   logarifm bilan), shuning uchun namoyishda vosita aniq tanlanadi. Qo‘lda hisoblangan panel + «AI sharhi» real
   model bilan 4/4 o‘tdi. Batafsil: `docs/audit/2026-12-20-p0-ai-planning-real.md`.
   *Tuzatishlardan keyin:* D1–D3 (PR #15) va yaxlitlash tuzatishi bilan qayta sinov: PASS 18 · WARN 0 · FAIL 0
   (§6–§7). Panel savolida AI hali ham OLS tanlaydi; uni dastur panelga almashtiradi.
3. DOCX hisobotlarni MS Word da ochib tekshirish.
4. `develop` → `main` PR (faqat foydalanuvchi ruxsati bilan, yashil CI bilan) va reliz tegi.
5. Namoyish kuni ro‘yxati bo‘yicha to‘liq repetitsiya (`docs/user-guide/namoyish-kuni.md`).

**P1 — namoyishdan oldin, vaqt va tasdiq bo‘lsa (kichik, mavjud kutubxonalar bilan):**
1. Oddiy backup skripti (`pg_dump` + yuklangan fayllar) va tiklash yo‘riqnomasi.
   *Bajarildi 2026-12-20:* `scripts/backup.py` va `docs/user-guide/backup.md`. Real o‘chirish/tiklash sinovi
   `scripts/backup_check.py` bilan o‘tdi va CI e2e ga qo‘shildi. Windows da sinalmagan.
2. Rolni kamida bitta joyda ishlatish (masalan, admin uchun foydalanuvchilar ro‘yxati) va unga testlar.
   *Bajarildi 2026-12-20:* `/api/admin/users` (ro‘yxat, faollashtirish/faolsizlantirish, rol) faqat
   administrator uchun (boshqalarga 403), web `/admin` sahifasi, CLI `set-role`. Integratsiya testlari
   (`test_admin.py`) va Playwright e2e `08-admin` real stekda o‘tdi. Kafedra/guruh darajasidagi ruxsat yo‘q.
3. DOCX hujjat yuklash (Docling DOCX ni qo‘llab-quvvatlaydi), real sinov bilan.
   *Bajarildi 2026-12-20:* PDF va DOCX qabul qilinadi (tur mazmunidan aniqlanadi). Real Docling, compose smoke
   (ALL PASSED) va haqiqiy model bilan savol-javob sinovi o‘tdi: `docs/audit/2026-12-20-p1-docx-upload.md`.
   MS Word ning o‘zida yaratilgan fayl sinalmagan.
4. Birlik ildiz (ADF) va Granger testlarini statsmodels orqali hisoblash (katalogda «hisoblanadi»ga o‘tadi).
   *Bajarildi 2026-12-20:* `unit_root` va `granger` vositalari, web forma, e2e test. Haqiqiy model bilan AI
   rejalashtirish va sharh: PASS 9 · WARN 0 · FAIL 0 (`docs/audit/2026-12-20-p1-adf-granger.md`).
5. Bitta qo‘shimcha ochiq manba (IMF yoki OECD SDMX API), foydalanish shartlarini tekshirgan holda.
   *O‘rniga 2026-12-22–23 (foydalanuvchi tasdig‘i bilan):* O‘zbekiston rasmiy statistikasi — SIAT connectori
   (ADR-019; PR #54 backend, #55 web, #56 va #58 ustun ma’nolari). IMF va OECD ulanmagan; namoyishdan keyinga
   qoldirish taklif qilingan. 15.1 ga qarang.

**P2 — namoyishdan keyin:**
1. 10–30 foydalanuvchi bilan pilot sinov va ekspert bahosi (konsepsiya 5-bosqichi).
2. Sabab-oqibat usullari (DiD, IV) va ssenariy modellashtirish.
3. ML prognoz (scikit-learn; yangi ADR).
4. `Storage` interfeysi va S3; server deploy profili (ADR-007).
5. Scopus (institutsional ruxsat bilan), Semantic Scholar kaliti, bulut modellari, skan PDF uchun OCR.

### 15.1. Holat yangilanishi (2026-12-23, `develop` = `d3ca22c`)

Bu bo‘lim yuqoridagi baholarni qayta hisoblamaydi (13-bo‘limdagi foizlar 2026-12-20 holatidagi audit natijasi).
U faqat 2026-12-20 dan keyin `develop` ga qo‘shilgan ishlarni va ularning dalilini sanaydi.

**P0 holati:**

| Band | Holat 2026-12-23 |
|---|---|
| P0-1 RTX 3060 noutbukda sinov | **Bajarildi (2026-12-23, keyinroq):** `100% GPU`, 79–95 tok/s; smoke ALL PASSED; demo `--deep --render` 137 s; `--repeat 3 --deep --render` 3/3 (`31b79e6`, `08b7da5`); Wi‑Fi o‘chiq demo 50 s. Playwright GPU da bajarilmagan (`logs/2026-12-23-rtx3060/README.md`) |
| P0-2 AI vosita tanlashi | Bajarilgan (yuqorida) |
| P0-3 DOCX ni MS Word da ochish | **Bajarilmagan.** Faqat LibreOffice (`--render`) |
| P0-4 `develop` → `main`, reliz tegi | Rejaga ko‘ra 10–14 yanvar, foydalanuvchi ruxsati bilan |
| P0-5 To‘liq repetitsiya | Rejaga ko‘ra 15–16 yanvar |

**2026-12-20 dan keyin qo‘shilgan, 14-bo‘limdagi kamchiliklarga tegishli ishlar:**

| 14-bo‘lim bandi | Nima o‘zgardi | Dalil |
|---|---|---|
| 3. Ochiq ma’lumot faqat World Bank | **Qisman yopildi.** SIAT connectori: 3277 ko‘rsatkichli katalog qidiruvi, hudud × yil importi, Postgres kesh + stale-if-error, CC BY 4.0 provenance va DOCX atributsiyasi (ADR-019). Web: «Ma’lumot tahlili» sahifasidagi SIAT bloki (qidirish → belgilash → import). AI promptlari `siat_<id>` ustunlarining ma’nosini (agentlik metama’lumoti) oladi, web ustun tanlovida va natija kartasida ko‘rsatkich nomini ko‘rsatadi. IMF, UN, OECD yo‘q | PR #54, #55, #56, #58; `tests/integration/test_siat_import.py`, live `tests/live/test_siat_live.py`; Playwright `16-siat-import`; real model o‘lchovi `logs/2026-12-22-siat-column-labels-probe/README.md` |
| 5. Rollar tekshirilmaydi | Yopildi (P1-2, yuqorida) | `test_admin.py`, Playwright `08-admin` |
| 6. Backup yo‘q | Yopildi (P1-1, yuqorida) | `scripts/backup_check.py` CI e2e da |
| 7. DOCX hujjat tahlili yo‘q | DOCX yopildi (P1-3); skan PDF uchun OCR hali o‘chiq | `2026-12-20-p1-docx-upload.md` |
| 8. Ekonometrika doirasi tor | Qisman: ADF va Granger (P1-4), ARIMA `d` ADF/KPSS bilan tanlanadi (PR #51). VAR/IRF, kointegratsiya, DiD, ML prognoz yo‘q | `2026-12-20-p1-adf-granger.md`, PR #51 testlari |

**Real model bilan topilgan va tuzatilgan sifat xatolari (2026-12-22–23):**
- SIAT savolida AI reja y va x ni almashtirgan, sharh teskari regressiyani «investitsiya YaIMni oshiradi» deb
  yozgan. Ustun ma’nolari va hisoblangan y/x yo‘nalishi promptga berilgach: odatiy savol rejasi 8/8 to‘g‘ri,
  sharh 4/4 hisoblangan yo‘nalishga mos. **Cheklov:** teskari yo‘nalishdagi savolni model baribir «YaIM = y» deb
  rejalashtiradi (0/8) — foydalanuvchi rejadagi y/x ni tekshirishi kerak (PR #56, probe README).
- Chuqur tadqiqot: faqat iqtibos belgilaridan iborat qatorlar («[5]») iqtibos hisoblangan. Endi ular iqtibos
  hisoblanmaydi va matndan olib tashlanadi; adabiyotlar sharhi va tavsiyalar tekshiruvida ham (PR #57). Tuzatish
  real run `f6ee588d` chiqishini qayta o‘ynatish va testlar bilan tekshirilgan; yangi real runda model bunday
  qator yozmagan (`logs/2026-12-23-deep-citation-only-lines/README.md`).
- Web: prognoz/regressiya formasida y sukut bo‘yicha `Yil` emas, birinchi ko‘rsatkich (PR #59).

**Regressiya (haqiqiy stek, CPU, `gemma4:e4b`):**

| Sana va kod | Tekshiruv | Natija | Log |
|---|---|---|---|
| 2026-12-22, `04916f1` | `demo_scenarios.py --repeat 3 --expect-llm --deep` | 3/3 o‘tdi (4695 s, 2562 s, 3756 s), ogohlantirishsiz | `logs/2026-12-22-regress-demo-x3-deep-04916f1.log` |
| 2026-12-22, `2c2650d` | `demo_scenarios.py --expect-llm --deep` | 1/1 o‘tdi (2780 s), ogohlantirishsiz | `logs/2026-12-22-regress-2c2650d-demo-deep.log` |
| 2026-12-22, `2c2650d` | Playwright (to‘liq) | 33 passed, 1 skipped | `logs/2026-12-22-regress-2c2650d-playwright.log` |
| 2026-12-23, `fde5572` (PR #57) | `demo_scenarios.py --expect-llm --deep --render` | 1/1 o‘tdi (2283 s), 66 PASS / 0 FAIL / 0 WARN | `logs/2026-12-23-deep-citation-only-lines/2-demo-deep-fde5572.log` |

PR #58 (faqat web): to‘liq Playwright 33 passed / 1 skipped lokal stekda. PR #59: to‘liq Playwright
33 passed / 1 skipped `5500fd0` da; oxirgi commit `e9a13f7` dan keyin faqat `03`, `15`, `16` spec’lari (11/11)
qayta bajarilgan. Ikkala PR da CI yashil.
Bu sanalardan keyin `demo_scenarios.py --deep` `d3ca22c` da qayta bajarilmagan (backend kodi `fde5572` bilan bir xil).

**RTX 3060 noutbuk (GPU, `gemma4:e4b`, `c8758df`; foydalanuvchi bajargan, loglar terminaldan ko‘chirilgan):**

| Tekshiruv | Natija | Log (`logs/2026-12-23-rtx3060/`) |
|---|---|---|
| `smoke_test.py --expect-llm` | ALL PASSED (81 PASS) | `1-smoke-c8758df.log` |
| `bench_llm.py --runs 3` | `100% GPU`; 78.9 / 95.2 / 86.9 tok/s; sovuq start 6.45 s; 4706/6144 MiB | `2-bench-c8758df.log` |
| `warm_cache.py` | cache warmed (SIAT katalogi, 1299, 1326 bilan) | `3-warm-cache-c8758df.log` |
| `demo_scenarios.py --expect-llm --render --deep` | 1/1 o‘tdi, 137 s; 66 PASS / 0 FAIL / 1 WARN | `4-demo-deep-render-c8758df.log` |
| Wi‑Fi o‘chiq: `demo_scenarios.py --expect-llm` | 1/1 o‘tdi, 50 s; 55 PASS / 0 FAIL / 0 WARN | `5-demo-offline-c8758df.log` |
| `31b79e6`: `demo_scenarios.py --repeat 3 --expect-llm --render --deep` | 3/3 o‘tdi (142, 127, 158 s); 198 PASS / 0 FAIL / 2 WARN (ikkalasi to‘g‘ri topilgan: sharhda ahamiyatsiz koeffitsient «ijobiy ta’sir» deb yozilgan; chuqur tadqiqot xulosasida iqtibossiz paragraf) | `6-demo-x3-31b79e6.log` |
| `08b7da5`: xuddi shu buyruq (PR #64, #65 dan keyin) | 3/3 o‘tdi, lekin sekin (663, 772, 332 s); 198 PASS / 0 FAIL / 2 WARN (chuqur tadqiqot bo‘limida iqtibossiz xatboshi — to‘g‘ri; tavsiyalardagi «ahamiyati tasdiqlanmagan» — soxta signal, PR #66 da tuzatildi). Sharhni qayta yozish ishga tushmadi (ziddiyat yo‘q) — GPU da sinalmagan; tavsiyalarni qayta yozish 3/3 ishladi. Run’dan keyingi `bench_llm.py` normal (73.6–96.1 tok/s, 100% GPU) — sekinlik sababi aniqlanmagan | `7-demo-x3-08b7da5.log`, `8-bench-after-x3-08b7da5.log` |

WARN — `claims.py` ning soxta signali: «…ahamiyatli ta'sirini 5% dalilida ko‘rsatishga yetarli emas» dagi inkor
«ahamiyatli» dan 6 so‘z keyin, tekshiruvchi esa 4 so‘zgacha qaraydi (jumla bilan qayta o‘ynatib tasdiqlangan;
tuzatish alohida PR). Oflayn sinovda kesh o‘sha kuni to‘ldirilgan — muddati o‘tgan kesh noutbukda sinalmagan.

**Hali ochiq (namoyishgacha):** P0-3, P0-4, P0-5 (P0-1 — 2026-12-23 da bajarildi, yuqorida).
*Yangilanish 2026-12-23 (keyinroq):* `warm_cache.py` SIAT katalogini va namoyish ko‘rsatkichlarini keshlaydi;
SIAT qidiruvi va importi API tashqi tarmoqsiz holatda keshdan ishladi (`logs/2026-12-23-siat-offline/README.md`).
Noutbukda Wi‑Fi o‘chiq holatda namoyish ssenariylari (`--deep` siz) o‘tdi; SIAT importi u yerda alohida sinalmagan.

### 15.2. Holat yangilanishi (2026-12-24, `develop` = `911c445`)

15.1 dan keyin `develop` ga 4 ta PR qo‘shildi (har biri alohida PR, yashil CI):

| PR | Nima | Avtomatik test | Haqiqiy stek va model (`logs/2026-12-24-regress-911c445/README.md`) |
|---|---|---|---|
| #68 | Chuqur tadqiqot: qayta yozishlardan keyin ham iqtibossiz qolgan xatboshi olib tashlanadi va ogohlantiriladi; `scripts/gpu_monitor.py` | 4 + 5 yangi unit test | `gemma4:e4b` CPU: demo `--deep` da 1 xatboshi olib tashlandi, yakuniy tekshiruv `ok=True`. `gpu_monitor.py` haqiqiy GPU da **sinalmagan** |
| #69 | VAR, impuls javoblari (IRF), Johansen kointegratsiya testi (statsmodels), planner, `claims.py`, DOCX, web | golden: R `vars`, JMulTi, Johansen (mustaqil numpy hisob) | planner 6/6 to‘g‘ri vosita (IMF ma’lumotida, 2 urinish); sharh raqamlari tasdiqlangan. Dastur tutmagan sifat xatolari bor (pastda) |
| #70 | IMF World Economic Outlook connectori (SDMX 2.1, kalitsiz, kesh + stale-if-error, ADR-021); OECD rad etilgan | integratsiya + `-m live` | jonli import (UZB, 34 yil, `is_sample=False`); oflayn — keshdan, `stale=True` |
| #71 | Skanerlangan PDF uchun Tesseract OCR (ADR-020), migratsiya 0011 | Docling testlari (sun’iy skan) | sun’iy 1 betlik skan: `ocr_pages=1`, 5 s, «oʻ» to‘g‘ri, iqtibosli javob. Haqiqiy skan **sinalmagan** |

**14-bo‘lim bandlariga ta’siri:**
- 3 (ochiq ma’lumot): IMF WEO qo‘shildi; UN va OECD yo‘q (OECD da O‘zbekiston ma’lumoti yo‘q — ADR-021).
- 7 (hujjatlar): skanerlangan PDF endi OCR bilan o‘qiladi (sukut bo‘yicha yoqilgan, `DOCS_OCR_*`).
- 8 (ekonometrika): VAR, IRF, Johansen hisoblanadi; usullar katalogida faqat DiD «hisoblanmaydi». VECM, SVAR,
  FEVD, Engle–Granger, ML prognoz yo‘q.

**Regressiya `911c445` (CPU, `gemma4:e4b`):** smoke `--expect-llm` ALL PASSED (82 PASS); demo
`--expect-llm --deep --render` 1/1 (2922 s), 66 PASS / 1 WARN / 0 FAIL — WARN: panel sharhida p = 0.074 bo‘lgan
koeffitsient «ijobiy bog‘liqlik» deb yozilgan (dastur to‘g‘ri belgilagan, qayta yozishdan keyin ham qolgan).
Oflayn: 304 ta kesh yozuvining hammasi muddati o‘tgan, API tashqi tarmoqsiz — ilmiy qidiruv, Crossref, mavzu
yordamchisi, SIAT va IMF oxirgi nusxadan ishladi; keshda yo‘q IMF ko‘rsatkichi aniq o‘zbekcha xato berdi.
Playwright (`E2E_EXPECT_LLM=1`, haqiqiy stek): 35 passed, skip yo‘q (`03b-var-irf` bilan); IMF va OCR uchun
brauzer spec’i yo‘q.

**Dastur tekshiruvi tutmagan model xatolari (VAR/IRF/Johansen sharhlari, matnni o‘qib topilgan):** bitta jumlada
ADF bo‘yicha zid xulosa («rad etilmadi … rad etildi»); yillik IRF davrlari «oy»/«chorak» deb atalgan; inflyatsiya
darajada statsionar bo‘lsa ham (vosita ogohlantiradi) sharh «uzoq muddatli muvozanat mavjud» deb xulosa qilgan.
Namoyishda VAR/IRF/Johansen sharhini ko‘rsatsa, vosita ogohlantirishlarini ham ko‘rsatish kerak.

### 15.3. Holat yangilanishi (2026-12-26, `develop` = `34b12d1`)

15.2 dan keyin `develop` ga 7 ta PR qo‘shildi (har biri alohida PR, yashil CI):

| PR | Nima | Avtomatik test | Haqiqiy stek va model |
|---|---|---|---|
| #72 | Hujjatlar holati (2026-12-24) | — | — |
| #73 | Admin: web orqali foydalanuvchi yaratish (vaqtinchalik parol bir marta), parolni tiklash; `/account` — o‘z parolini o‘zgartirish | API + web unit, Playwright | CI compose e2e |
| #74 | Hujjat RAG: `bge-m3` vektor qidiruvi sukut bo‘yicha (ADR-022), `reembed-documents` | 50 savollik baholash: top-6 da topish FTS 0.60 → gibrid 0.94 | stekda `retrieval=hybrid` (smoke) |
| #75 | IMF va OCR brauzer spec’lari (17, 18), `warm_cache.py` ga IMF va World Bank, World Bank stale belgisi; **Docling skan sahifani «rasm» deb belgilaganda OCR matni yo‘qolishi tuzatildi** (spec 18 CI da topdi) | Docling regressiya fixture (CI yaratgan skan) | stale belgisi stekda: `logs/2026-12-26-wb-stale-stack/README.md` |
| #76 | FEVD, Engle–Granger, farqlar-farqi (DiD) vositalari (ADR-023) | golden: R `vars`, Stata `egranger`, numpy OLS + CR1 | planner 6/6 to‘g‘ri vosita |
| #77 | Sharh tekshiruvlari: bir H0 — ikki xulosa, vaqt birligi, Johansen ogohlantirishi va rang xulosasi, natijada yo‘q test; qayta yozishga «nima yozish kerak» ko‘rsatmasi | 53 unit test (haqiqiy model gaplari) | 6 ta sharh: tasdiqlanmagan raqam 0, ziddiyat 0 |
| #78 | Integratsiya regressiyasi; demo skriptidagi eskirgan katalog tekshiruvi va spec 16 poygasi tuzatildi (test/skript, mahsulot emas) | — | `logs/2026-12-25-regress-4bf84fb/README.md` |

**14-bo‘lim bandlariga ta’siri:**
- 7 (hujjatlar): gibrid qidiruv (FTS + `bge-m3`) sukut bo‘yicha; kirill va rus savollari endi topiladi.
- 8 (ekonometrika): usullar katalogidagi 8 ta usulning hammasi hisoblanadi (DiD qo‘shildi); FEVD va Engle–Granger bor.
  VECM, SVAR, ML prognoz yo‘q.
- Rollar: admin web orqali foydalanuvchi qo‘shadi va parolni tiklaydi.

**Regressiya `4bf84fb` (CPU, `gemma4:e4b`, `bge-m3`):** smoke `--expect-llm` 82 PASS, ALL PASSED;
demo `--expect-llm --deep --render` 66 PASS / 0 WARN / 0 FAIL (1959 s) — 15.2 dagi panel sharhi WARN i bu safar
qaytmadi (1 takrorlash); Playwright (LLM + havolalar) 37 passed + spec 16 poygasi tuzatilgach CI da 38/38.
World Bank stale belgisi stekda: oflayn import oxirgi haqiqiy nusxadan, `stale=True`, o‘zbekcha ogohlantirish;
keshda yo‘q ko‘rsatkich — aniq xato.

**Hali ochiq:** P0-3 (MS Word), P0-4 (`main`, foydalanuvchi ruxsati bilan), P0-5 (repetitsiya); GPU noutbukda
`bge-m3` (VRAM) va yangi vositalar sinalmagan; haqiqiy skaner skani sinalmagan; FEVD / Engle–Granger / DiD sharhlari
uchun alohida tekshiruv yo‘q (ishlanmoqda); ADR-007 dagi `Storage` interfeysi yo‘q (ishlanmoqda).

### 15.4. Holat yangilanishi (2026-12-26, `develop` = `466eae3`)

| PR | Nima | Avtomatik test | Haqiqiy stek va model |
|---|---|---|---|
| #79 | Hujjatlar holati (15.3); World Bank stale belgisi stekda | — | `logs/2026-12-26-wb-stale-stack/README.md` |
| #80 | `Storage` interfeysi (ADR-024, `STORAGE_BACKEND=local`); `delete-user` endi foydalanuvchi fayllarini ham o‘chiradi (avval diskda qolardi) | storage unit testlari, 2 ta CLI testi | smoke 82 PASS, `backup_check.py` PASSED: `logs/2026-12-26-storage-stack/` |
| #81 | Sharh tekshiruvlari: Engle–Granger xulosasi, DiD δ ishorasi/ahamiyati/CI/oldingi trend, FEVD juftligi/davri/ulushi, VAR koeffitsienti ahamiyati, imkonsiz p-qiymat | 83 unit test | probe (har vosita 2 ta sharh): develop o‘tkazib yuborgan FEVD va DiD xatolari endi topiladi; `2026-12-26-claims-new-tools.md` |

**Regressiya `466eae3` (CPU, `gemma4:e4b`, `bge-m3`):** smoke `--expect-llm` 82 PASS, ALL PASSED, `retrieval=hybrid`;
demo `--expect-llm --deep --render` 66 PASS / 0 WARN / 0 FAIL (3199 s; chuqur tadqiqot 1973 s, 4 bo‘lim, 20 manba);
Playwright (LLM + havolalar) **38/38**. Loglar: `logs/2026-12-26-regress-466eae3/README.md`.

**Hali ochiq:** P0-3 (MS Word), P0-4 (`main`, foydalanuvchi ruxsati bilan), P0-5 (repetitsiya); GPU noutbukda
`bge-m3` (VRAM) va yangi vositalar sinalmagan; haqiqiy skaner skani sinalmagan; sharhda kasrni
foiz qilib yozish va IRF qiymatlari avtomatik tekshirilmaydi.

*Yangilanish:* eski `delete-user` qoldirgan yetim fayllar uchun `python -m app.cli cleanup-orphan-files` qo‘shildi
(sukut dry-run; ADR-024 qo‘shimchasi). Namoyish stekidagi 99 ta yetim fayl (10 PDF, 89 to‘plam fayli) zaxiradan
keyin o‘chirildi: `logs/2026-12-26-orphan-cleanup-stack/README.md`.

## 16. 28 kunlik namoyishga tayyorgarlik rejasi (2026-12-20 → 2027-01-17)

> **Yangilandi (2026-12-27):** namoyish **2027-01-03** ga ko‘chdi. Amaldagi jadval: 31-dekabr – 1-yanvar — to‘liq
> regressiya va kod muzlatish, 2-yanvar — noutbukda repetitsiya, 3-yanvar — namoyish. `develop` → `main` faqat
> foydalanuvchi ruxsati bilan. Quyidagi jadval tarixiy.

| Davr | Ish | Natija mezoni |
|---|---|---|
| 20–27 dekabr | P0-1 GPU sinovi; P0-2 AI vosita tanlashi real sinovi; P0-3 MS Word | loglar `docs/audit/logs/` da; qabul mezonlari `namoyish-noutbuk.md` bo‘yicha |
| 28 dekabr – 5 yanvar | Tasdiqlangan P1 bandlari (har biri alohida PR, test, yashil CI) | har PR uchun real sinov logi |
| 6–9 yanvar | Namoyish 3× GPU noutbukda (`--expect-llm --deep`); oflayn sinov | 3/3, FAIL yo‘q, WARN tahlil qilingan |
| **10 yanvar** | **Kod muzlatish**: faqat xato tuzatiladi | — |
| 10–14 yanvar | `develop` → `main` (ruxsat bilan), reliz tegi; kesh yangilash (`warm_cache.py`) | `main` da yashil CI |
| 15–16 yanvar | To‘liq repetitsiya; zaxira reja (oldindan yaratilgan chuqur tadqiqot natijasi, DOCX lar) | `namoyish-kuni.md` ro‘yxati to‘liq |
| 17 yanvar | Namoyish | — |

## 17. Namoyishda ko‘rsatish

**Ko‘rsatish mumkin (real sinov bilan tasdiqlangan):**
- 1-ssenariy: AI so‘rov generatori → OpenAlex, Crossref, arXiv natijalari (DOI bilan) → PDF yuklash → iqtibosli javob.
- 2-ssenariy: XLSX panel → FE/RE + Hausman → o‘zbekcha sharh (raqam tekshiruvi bilan) → prognoz va ishonch oralig‘i.
- 3-ssenariy: APA va GOST DOCX hisobot (jadval, grafik, bibliografiya).
- 4-ssenariy: mavzu → metodologiya (8 usul, 4 tasi «hisoblanmaydi» belgisi bilan) → gipoteza testi → tavsiyalar → chuqur tadqiqot.
  CPU da ~23 daqiqa; GPU vaqti noma’lum, shuning uchun oldindan ishga tushirilgan natija ham tayyor tursin.
- CSV yuklash va tozalash hisoboti; World Bank importi (internet bo‘lsa).
- Maxfiylik: shaxsiy ma’lumot bo‘lsa, suhbat faqat lokal modelda qoladi.
- Internet uzilsa, keshdan javob («keshdan» belgisi bilan).
- Scopus — faqat «ruxsat kutilmoqda» holati sifatida.

**Hali ko‘rsatmaslik kerak (yoki «rejada» deb aytish kerak):**
- DOCX hujjat yuklash va tahlili (real 415).
- IMF, UN, OECD, jonli SIAT ma’lumotlari.
- Sabab-oqibat tahlili va ssenariy modellashtirish; regressiya natijasini «sababiyat» deb taqdim etish.
- ML prognoz.
- Katalogdagi 4 usulni (ADF, kointegratsiya, VAR/Granger, DiD) hisoblanadigan qilib ko‘rsatish.
- Rollar va admin boshqaruvi; backup.
- Bulut modellari (OpenAI, Anthropic); Semantic Scholar; Scopus natijalari.
- Skan PDF (OCR).
- Tahlilda vositani AI o‘zi tanlashi — panel savolida AI hali ham OLS tanlaydi, dastur esa uni panelga almashtiradi
  (P0-2 tuzatishidan keyin). Namoyishda qo‘lda sozlangan panel + «AI sharhi» ishlatiladi.
- GPU tezligi haqidagi har qanday raqam — noutbukda o‘lchanmaguncha.

*Yangilanish 2026-12-24 (`911c445`, 15.1–15.2):* yuqoridagi ro‘yxatdan endi ko‘rsatish mumkin — DOCX hujjat
tahlili (P1-3), jonli SIAT importi, IMF WEO importi, birlik ildiz (ADF), Granger, VAR/IRF va Johansen hisobi,
rollar/admin va backup, sun’iy skanli PDF OCR. GPU tezligi noutbukda o‘lchangan (15.1). Hali ko‘rsatmaslik
kerak: UN va OECD; DiD; VECM/SVAR/FEVD; haqiqiy sifatsiz skan (sinalmagan); VAR/IRF/Johansen AI sharhini vosita
ogohlantirishlarisiz (dastur tutmagan model xatolari bor, 15.2); sabab-oqibat va ML prognoz.

---

## Ilova A. Yuklash va izolyatsiya bo‘yicha real sinov (shu audit)

Ishlab turgan compose stekida, web proxy (`http://localhost:3000`) orqali, ikkita vaqtinchalik foydalanuvchi bilan
(oxirida CLI bilan o‘chirilgan).

Ishlatilgan fayllar:
- `demo/data/respublika_2010_2025.xlsx` va undan pandas bilan olingan CSV (SIAT, CC BY 4.0);
- `demo/docs/pul_massasi_inflyatsiya.pdf`;
- 3× namoyishda yaratilgan `chuqur_tadqiqot.docx`.

Stek image lari `b3f4c45` dan qurilgan. Ilova kodi `dea0fc1` bilan bir xil. Natija:

```
# 2026-12-20T09:51:18Z code: dea0fc1 (stack images built from b3f4c45, same app code)
CSV dataset upload: HTTP 201 rows=16 columns=9 confidential=False
CSV -> describe run: HTTP 201 tool=describe result_tables=['numeric']
XLSX dataset upload: HTTP 201 rows=16 columns=9 confidential=False
XLSX -> describe run: HTTP 201 tool=describe result_tables=['numeric']
DOCX as document (/api/documents): HTTP 415 "Hozircha faqat PDF fayllar qabul qilinadi."
DOCX as dataset (/api/datasets): HTTP 422 "XLSX faylni ochib bo‘lmadi (buzilgan yoki parol bilan himoyalangan)."
PDF document upload: HTTP 201 {"status": "queued"}
PDF after worker parse (5 s): HTTP 200 {"status": "ready", "pages": 2, "chunks": 7, "error": null}
user B reads user A's dataset: HTTP 404 "Ma’lumotlar to‘plami topilmadi."
user B reads user A's document: HTTP 404 "Hujjat topilmadi."
user B reads user A's analysis run: HTTP 404 "Tahlil natijasi topilmadi."
temporary user removed: rc=0
temporary user removed: rc=0
EXIT=0
```

Shu sinovning birinchi bajarilishida PDF ajratish 70 s davom etgan, boshqa natijalar bir xil bo‘lgan. Ikkinchisi
(yuqorida) 5 s davom etgan.

## Ilova B. API endpointlari (OpenAPI, 54 ta)

`auth` (5), `chat` (6), `datasets` (6, shu jumladan `worldbank`), `documents` (6), `analysis` (8), `search` (3),
`library` (5, shu jumladan `review`), `reports` (1), `research` (9: `topics`, `methodology`, `methods`,
`hypotheses/test`, `recommendations`, `deep` ×4), `system`/`health`/`jobs` (5).
Ro‘yxat ilovaning `app.openapi()` chiqishidan olingan.
