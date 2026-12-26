# services/api — EconoAI backend

Python 3.11 + FastAPI. Bitta kod bazasidan ikki jarayon: **api** (HTTP) va **worker** (fon vazifalari).
Arxitektura: `docs/architecture/mvp-architecture.md`, qarorlar: `docs/decisions/`.

## Tuzilma
| Papka | Vazifa |
|---|---|
| `app/core/` | sozlamalar (env), logging, CSRF tekshiruvi |
| `app/auth/` | email/parol, argon2id, server tomondagi sessiyalar |
| `app/llm/` | LLM adapterlari (Ollama, OpenAI, Anthropic), maxfiylik detektori, marshrutlash |
| `app/chat/` | chat xizmati: SSE oqimi, tarix, tizim prompti |
| `app/connectors/` | OpenAlex, Crossref, Semantic Scholar, arXiv, Scopus (holat); Postgres kesh, birlashtirish |
| `app/search/` | so‘rov generatori: LLM tushunchalarni ajratadi, so‘rovlarni kod yig‘adi |
| `app/documents/` | PDF saqlash, Docling parser (lazy), bo‘laklash, embeddinglar, gibrid retrieval, iqtibosli Q&A |
| `app/datasets/` | CSV/XLSX o‘qish va tozalash (hisobot bilan), saqlash, maxfiylik tekshiruvi |
| `app/datasources/` | World Bank WDI: v2 API, Data360 zaxirasi, Postgres kesh |
| `app/reports/` | DOCX hisobot: natijalar, PNG grafiklar, AI sharhi va tekshiruvi, adabiyotlar (ADR-014) |
| `app/research/` | tadqiqot yordamchilari: mavzu (A1), metodologiya va gipotezalar (A5/A6, `methods_kb.py`), gipoteza testi, tavsiyalar (B10) |
| `app/research/deep/` | chuqur tadqiqot: LangGraph grafi, `research_runs`, `deep_research` vazifasi (ADR-016) |
| `app/references/` | manbalar kutubxonasi: Crossref DOI metama’lumoti, APA 7 va GOST R 7.0.100-2018 formatlash |
| `app/analysis/` | ekonometrika vositalari (`tools.py` registri), SVG grafiklar, natijalarni saqlash, AI yordamchi, raqam tekshiruvi |
| `app/cli.py` | admin CLI: `create-user`, `delete-user` |
| `app/db/` | SQLAlchemy modellar, sessiya |
| `app/jobs/` | Postgres navbati (ADR-004), handlerlar |
| `app/api/` | HTTP endpointlar |
| `app/worker.py` | worker: `python -m app.worker` |
| `migrations/` | Alembic migratsiyalar |
| `tests/unit` | tarmoq/DB siz testlar |
| `tests/integration` | haqiqiy PostgreSQL + pgvector bilan testlar |
| `tests/live` | haqiqiy tashqi API lar (`-m live`), 5 ta golden so‘rov |

## Endpointlar
| Endpoint | Vazifa |
|---|---|
| `GET /api/health` | API jarayoni tirikligi (DB ga tegmaydi) |
| `GET /api/system/status` | DB, pgvector, worker holati — faqat haqiqiy tekshiruvlar. Ochiq (bosh sahifa, smoke test); `connectors` faqat tizimga kirganlarga |
| `GET /api/system/llm` | har bir LLM adapteri: `not_configured · disabled · ok · unreachable · unauthorized · model_missing · error` (tizimga kirish kerak) |
| `POST /api/system/worker-check` | diagnostik `ping` vazifasini navbatga qo‘yadi; kutilayotgan tekshiruv qayta ishlatiladi (tizimga kirish kerak) |
| `GET /api/jobs/{id}` | faqat diagnostik `ping` vazifasining holati (tizimga kirish kerak). `jobs` jadvalida egasi ustuni yo‘q: istalgan foydalanuvchi istalgan `ping` ni o‘qiy oladi; hujjat va chuqur tadqiqot vazifalari faqat egasi tekshiriladigan endpointlar orqali |
| `GET /api/auth/config` | ro‘yxatdan o‘tish ochiqmi |
| `POST /api/auth/register` · `login` · `logout`, `GET /api/auth/me` | autentifikatsiya (httpOnly cookie) |
| `GET/POST /api/chat/conversations`, `GET/PATCH/DELETE /api/chat/conversations/{id}` | suhbatlar (faqat egasiga) |
| `POST /api/chat/conversations/{id}/messages` | xabar yuborish, javob **SSE**: `meta`, `start`, `delta`, `done` / `error` |
| `GET /api/search/sources` | manbalar: `configured` / `not_configured` (sababi bilan) |
| `POST /api/search` | `{text, year_from?, year_to?, limit?, sources?}` → har manba holati + birlashtirilgan natijalar (`provenance` bilan) |
| `POST /api/search/query-builder` | tadqiqot savoli → tushunchalar, qidiruv matni, Scopus so‘rov **matni** |
| `POST /api/documents?filename=&title=&confidential=` | PDF yuklash (xom body, `application/pdf`); tahlil worker da |
| `GET /api/documents`, `GET/PATCH/DELETE /api/documents/{id}` | hujjatlar (faqat egasiga); `confidential` faqat yoqiladi |
| `POST /api/documents/ask` | `{question, document_ids?}` → **SSE**: `meta` (raqamlangan manbalar, bo‘lim, sahifa), `start`, `delta`, `done` (`cited`) / `error`. Saqlanmaydi (MVP) |
| `POST /api/datasets?filename=&title=&sheet=&confidential=` | CSV/XLSX yuklash (xom body) → turlar, tozalash hisoboti, 20 qator ko‘rinish |
| `POST /api/datasets/worldbank` | `{indicators ≤5, countries, year_from, year_to}` → World Bank to‘plami (provenance, CC BY 4.0) |
| `GET /api/datasets`, `GET/PATCH/DELETE /api/datasets/{id}` | to‘plamlar (faqat egasiga); `confidential` faqat yoqiladi |
| `GET /api/analysis/tools` | vositalar va parametrlar JSON Schema’si |
| `POST /api/analysis/runs` | `{dataset_id, tool, params}` → hisob natijasi (saqlanadi) |
| `GET /api/analysis/runs?dataset_id=`, `GET/DELETE /api/analysis/runs/{id}` | natijalar |
| `GET /api/analysis/runs/{id}/chart.svg` | grafik (prognoz + ishonch oralig‘i, scatter, koeffitsientlar, korrelyatsiya) |
| `POST /api/analysis/ask` | `{dataset_id, question}` yoki `{tool, params}` → **SSE**: `meta`, `plan`, `result`, `start`, `delta`, `done` (`check`: raqamlar + `claims` — test xulosasi va koeffitsiyent ahamiyatiga zid gaplar) / `error` |
| `POST /api/analysis/runs/{id}/interpret` | mavjud natijani AI sharhlashi (**SSE**), raqam va da’vo (`claims`, N-2) tekshiruvi saqlanadi |
| `GET /api/library?style=apa\|gost` | saqlangan manbalar, tanlangan uslubda formatlangan |
| `POST /api/library` | `{work}` (qidiruv natijasi) → saqlash; DOI bo‘lsa Crossref’dan to‘liq metama’lumot |
| `POST /api/library/doi` | `{doi}` → Crossref orqali qo‘shish (404 — topilmadi, 503 — Crossref javob bermadi) |
| `DELETE /api/library/{id}` | manbani o‘chirish |
| `POST /api/library/review` | `{work_ids (2–20), topic?}` → AI adabiyotlar sharhi, **SSE**: `meta` (raqamlangan manbalar), `start`, `delta`, `done` (`check`) / `error` |
| `POST /api/reports/docx` | `{title, author?, style, sections: [text\|run], references}` → `.docx` fayl (holatsiz) |
| `POST /api/research/topics` | `{area, year_from?, search_text?}` → **SSE**: `stage`, `query`, `meta` (OpenAlex trend, manbalar), `start`, `delta`, [`rewrite`, `delta`], `done` (`text`, `check`, `first_check`, `rewrites`) / `error`. Kalit so‘z bosqichida ham har 15 s `: ping` (keep-alive, R-4) |
| `GET /api/research/methods` | usullar katalogi (Crossref da tekshirilgan DOI; `available` — EconoAI hisoblaydimi) |
| `POST /api/research/methodology` | `{question, dataset_id?}` → katalogdan usullar, tadqiqot savollari, ustunlarga tekshirilgan gipotezalar |
| `POST /api/research/methodology/stream` | xuddi shu, SSE (web UI shuni ishlatadi, R-1): `meta`, `stage {plan\|repair, attempt}`, `start`, `delta`, `done {natija, latency_ms}` / `error`. Token va 15 s keep-alive tufayli CPU’dagi uzun javob web proxy’ning 300 s chegarasida uzilmaydi |
| `POST /api/research/hypotheses/test` | gipoteza (`y, x_main, controls, expected_sign, tool, entity?, time?, time_effects?, alpha?`) → vosita natijasi + deterministik xulosa |
| `POST /api/research/recommendations` | `{run_id, work_ids?, question?}` → **SSE**: `meta`, `start`, `delta`, [`rewrite`, `delta`], `done` (`text`, `check`: [R]/[n] dalil, raqamlar, `claims`; `first_check`, `rewrites`) / `error` |
| `POST /api/research/deep` | `{question}` (10–1000 belgi) → `201 {id, status}`; tadqiqot worker da (`deep_research`) |
| `GET /api/research/deep`, `GET/DELETE /api/research/deep/{id}` | chuqur tadqiqotlar (faqat egasiga): `progress`, `result`, `error` |
| `GET /api/docs` | OpenAPI hujjati |

## LLM sozlamalari (ADR-002, ADR-009)
Model nomi kodda yo‘q — faqat env, default model yo‘q. Spike 5 taklifi (ADR-010): `LLM_OLLAMA_MODEL=gemma4:e4b`.

| O‘zgaruvchi | Ma’nosi |
|---|---|
| `LLM_OLLAMA_BASE_URL`, `LLM_OLLAMA_MODEL`, `LLM_OLLAMA_MAX_CONTEXT` | lokal model (Ollama) |
| `LLM_OLLAMA_THINK` | `off` (default) · `on` · `model_default`. "O‘ylovchi" modellar (qwen3.x) default holatda o‘ylaydi: sekin, token limitida javob bo‘sh qolishi mumkin (Spike 5) |
| `LLM_ROUTING` | `local_first` (default) · `local_only` · `cloud_first` |
| `LLM_CLOUD_ENABLED` | bulutli API larning bosh kaliti (default `false`) |
| `LLM_CLOUD_ORDER` | bulutli adapterlar tartibi, masalan `anthropic,openai` |
| `LLM_OPENAI_API_KEY`, `LLM_OPENAI_MODEL`, `LLM_OPENAI_BASE_URL` | OpenAI yoki OpenAI-mos endpoint |
| `LLM_ANTHROPIC_API_KEY`, `LLM_ANTHROPIC_MODEL` | Anthropic |
| `LLM_MAX_OUTPUT_TOKENS`, `LLM_TEMPERATURE` | generatsiya (temperature bo‘sh = provayder defaulti) |

Maxfiylik: suhbat maxfiy deb belgilansa yoki xabarda JSHSHIR, pasport, karta, hisob raqami, telefon,
email yoki «maxfiy» belgisi topilsa, suhbat doimiy ravishda faqat lokal modelda ishlaydi. Lokal model
ishlamasa, xato qaytadi va so‘rov bulutga **yuborilmaydi**.

GPU (RTX 3060) uchun Ollama ni hostga native o‘rnatish tavsiya etiladi. Konteynerdagi Ollama
(`docker compose --profile ollama`) faqat CPU da ishlaydi.

## Ilmiy qidiruv (ADR-006, ADR-011)
| O‘zgaruvchi | Ma’nosi |
|---|---|
| `SEARCH_SOURCES` | yoqilgan manbalar ro‘yxati |
| `SEARCH_CACHE_TTL_HOURS`, `SEARCH_TIMEOUT_SECONDS` | Postgres kesh muddati, bitta manba uchun vaqt chegarasi |
| `OPENALEX_API_KEY` | ixtiyoriy; kalitsiz kunlik byudjet kichik |
| `CROSSREF_MAILTO` | Crossref «polite pool» uchun institutsional email (yuboriladi, saqlanmaydi) |
| `SEMANTIC_SCHOLAR_API_KEY` | kalitsiz manba `not_configured` (kalitsiz so‘rovlar 429 qaytardi) |
| `SCOPUS_API_KEY`, `SCOPUS_INSTTOKEN` | faqat kutubxona orqali; hozir faqat holat tekshiriladi, qidiruv amalga oshirilmagan |

Natijada har bir ish faqat **bitta** manbadan olinadi (maydonlar aralashtirilmaydi), DOI dublikatlari
`sources` ro‘yxatiga qo‘shiladi. Qidiruv matnida shaxsiy ma’lumot bo‘lsa, so‘rov tashqariga yuborilmaydi (422).

## Hujjatlar (ADR-011)
- PDF `STORAGE_DIR/uploads/` ga saqlanadi (fayllar faqat `app/storage/` `Storage` interfeysi orqali, ADR-024);
  `parse_document` vazifasi worker da Docling bilan ishlaydi.
  Docling faqat `docs` extra da: `uv sync --extra docs` (CPU torch, ~1.7 GB).
- Bo‘laklar sarlavha va sahifa raqamini saqlaydi. Docling ba’zan bo‘lim nomini oddiy matn deb belgilaydi —
  qisqa, tinish belgisisiz qator sarlavha deb olinadi (`promote_headings`).
- Qidiruv: Postgres FTS + (bo‘lsa) pgvector, RRF bilan. Embedding faqat lokal Ollama orqali (`EMBEDDING_MODEL`).
  ADR-022: `.env.example` da `bge-m3`, `EMBEDDING_NUM_GPU=0` (CPU). Embedding modeli javob bermasa, hujjat FTS bilan
  tayyor bo‘ladi va savol FTS bilan javoblanadi. Embeddingsiz hujjatlar: `python -m app.cli reembed-documents`.
  Haqiqiy model bilan testlar: `EMBEDDING_MODEL=bge-m3 uv run pytest -q -m ollama`; qidiruv bahosi:
  `EMBEDDING_MODEL=bge-m3 uv run python ../../scripts/eval_rag.py` (`docs/audit/2026-12-25-rag-eval.md`).
- Maxfiy ma’lumot topilgan yoki belgilangan hujjat bo‘yicha javob faqat lokal modelda.
- OCR (ADR-020, `DOCS_OCR_ENABLED=true`): avval har bir PDF sahifaning matn qatlami tekshiriladi (pypdfium2,
  sahifasiga ~1 ms). Matnli PDF avvalgidek OCR siz o‘qiladi; matn qatlami yo‘q, lekin rasmi bor sahifa (skan)
  bo‘lsa, PDF Tesseract OCR bilan o‘qiladi (`uzb,uzb_cyrl,rus,eng`). `documents.ocr_pages` — OCR o‘qigan
  betlar soni. Lokal sinov: `apt-get install tesseract-ocr tesseract-ocr-uzb tesseract-ocr-uzb-cyrl
  tesseract-ocr-rus`, so‘ng `uv run pytest -q -m docling`. `false` bo‘lsa skan PDF «matn topilmadi» bilan tugaydi.
- Cheklov: worker bitta oqimda ishlaydi; juda katta PDF (CPU da 10 daqiqadan uzoq) tahlili paytida
  worker heartbeat yangilanmaydi va boshqa vazifalar kutadi.

## Foydalanuvchilar
```bash
docker compose exec api python -m app.cli create-user --email user@example.uz --name "Ism Familiya"
```

```bash
docker compose exec api python -m app.cli delete-user --email user@example.uz
```

O‘zi ro‘yxatdan o‘tish uchun `.env` da `AUTH_REGISTRATION_CODE` ni bering. Foydalanuvchilar shu kod bilan
`/register` sahifasida ro‘yxatdan o‘tadi. Bo‘sh bo‘lsa, ro‘yxatdan o‘tish yopiq.

## Lokal ishlab chiqish (Docker siz)
[uv](https://docs.astral.sh/uv/) kerak.

```bash
cd services/api && uv sync
```

```bash
uv run alembic upgrade head
```

```bash
uv run uvicorn app.main:app --reload
```

```bash
uv run python -m app.worker
```

## Ma’lumot tahlili (ADR-012, ADR-013)
- Raqamlar faqat statsmodels/linearmodels hisobidan. Golden testlar: NIST Longley (OLS), Grunfeld (Baltagi FE/RE/pooled).
- Panel `time_effects=true`: FE da linearmodels vaqt effektlari, pooled va RE da davr dummy o‘zgaruvchilari
  (jadvalda ko‘rsatilmaydi) — Hausman bir xil spetsifikatsiyani solishtiradi (golden: statsmodels `C(year)`, LSDV).
- Tozalash: o‘nlik vergul/nuqta, `%`, NA belgilari, bo‘sh qator/ustunlar — har biri hisobotda yoziladi, jimgina o‘zgartirilmaydi.
- AI yordamchi: LLM faqat `{tool, params}` tanlaydi (registr va ustunlar bo‘yicha tekshiriladi), hisobni kod bajaradi,
  sharhdagi har bir raqam natija bilan solishtiriladi (`app/analysis/numbers.py`); tasdiqlanmaganlari foydalanuvchiga ko‘rsatiladi.
- Maxfiy to‘plam yoki savolda shaxsiy ma’lumot → faqat lokal model. LLM bo‘lmasa vositalar qo‘lda ishlaydi.
- World Bank: kalit kerak emas; kesh `WORLDBANK_CACHE_TTL_HOURS` (168). SIAT (stat.uz, CC BY 4.0) — connector yo‘q,
  faqat namoyish ma’lumotlari `scripts/make_demo_data.py` orqali (ADR-015).

## Manbalar kutubxonasi (4-bosqich)
- Qidiruv natijasi saqlanganda DOI bo‘lsa Crossref `/works/{doi}` dan jild, son, sahifa, nashriyot olinadi
  (`meta_provenance.basis = crossref_doi`); Crossref javob bermasa qidiruv natijasining o‘z ma’lumoti ishlatiladi
  (`basis = search_result`, `enrichment_error`). Javob `connector_cache` da saqlanadi.
- Uslublar o‘zimizniki (`app/references/styles.py`): APA 7 va GOST R 7.0.100-2018. Sarlavha registri manbadagidek
  qoladi. GOST yorliqlari manba tiliga qarab (kirill: Т., №, С.; lotin: Vol., No., P.); murojaat sanasi —
  "murojaat sanasi". Testlar Crossref’ning yozib olingan javoblarida (`tests/fixtures/references/`).
- Metama’lumot tozalash (`app/connectors/text.py`, N-4): sarlavha, jurnal, muallif va annotatsiyadagi HTML
  entity (`&amp;`, `&amp;amp;`, `&#x2013;`) va teglar (`<i>`, `<sub>`, `<scp>`, JATS/MathML) olib tashlanadi —
  connector natijasida ham, saqlangan manba formatlanganda ham (eski yozuvlar ham toza chiqadi). Initsiallar:
  `Shoh-Jakhon`/`S.-J.` → `S.-J.`, qavsdagi qism (`S. (Shoh-Jakhon)` → `S.`) va `Jr.`/`III` e’tiborsiz;
  `Oʻ`/`Gʻ` apostrofi saqlanadi. `Sh`/`Ch` ikki harfli initsiallar va katta harfli familiyalar o‘zgartirilmaydi.
- Adabiyotlar sharhi (`app/references/review.py`): LLM faqat raqamlangan sarlavha va annotatsiyalardan yozadi.
  Kod tekshiradi: har bir `[n]` ro‘yxatdagi manbaga mosmi, har bir mazmunli xatboshida manba bormi, raqamlar
  annotatsiyalarda bormi. Sharh hisobotga `kind: review` bo‘limi bo‘lib kiradi; tekshiruv o‘sha paytda qayta
  hisoblanadi, `[n]` belgilari APA da «(Muallif, yil)», GOST da umumiy ro‘yxat raqamiga aylanadi.
  Annotatsiyasi yo‘q manbalargina tanlansa — 422. Mavzuda shaxsiy ma’lumot bo‘lsa — faqat lokal model.

## DOCX hisobot (ADR-014)
- Bo‘limlar: matn (`kind: text`), tahlil natijasi (`kind: run`) va adabiyotlar sharhi (`kind: review`). Natija bo‘limida ma’lumot manbai (provenance,
  World Bank uchun ko‘rsatkich/mamlakat/yil va CC BY 4.0), parametrlar, jadvallar, PNG grafik, izohlar va AI sharhi bor.
- AI sharhi «avtomatik yaratilgan» deb belgilanadi; tasdiqlanmagan raqamlar sariq, tekshiruvsiz sharh «tekshirilmagan».
- Adabiyotlar: tanlangan manbalar + World Bank WDI (ishlatilgan bo‘lsa) + statsmodels/linearmodels; APA (alifbo,
  osma xatboshi) yoki GOST (raqamlangan). Matnda: «(World Bank, 2026)» yoki «[n]».
- `uv run pytest -q -m docx_render` — LibreOffice (`soffice`) va `pdftotext` bilan PDF ga aylantirish testi (CI `reports`).
  Microsoft Word’da ochilishi lokal sinalmagan (muhitda Word yo‘q).

## Chuqur tadqiqot — Deep Research (S5-4, ADR-016)
- `app/research/deep/`: LangGraph `StateGraph` (LangGraph faqat shu papkada, ADR-005):
  `plan → search → write → synthesize → check ⇄ revise (≤2) → assemble`.
  - `plan`: LLM savolni 2–4 kichik savolga bo‘ladi (JSON: o‘zbekcha savol + inglizcha `search_text`), Pydantic bilan
    tekshiriladi, xato bo‘lsa bitta tuzatish so‘rovi;
  - `search`: har bir kichik savol uchun `run_search` (yoqilgan connectorlar, Postgres kesh); faqat annotatsiyasi bor ishlar,
    DOI yoki sarlavha+yil bo‘yicha takrorsiz, har savolga ≤5 ta, umumiy raqamlash `[1..n]`;
  - `write` / `synthesize`: bo‘limlar, kirish va xulosa — faqat berilgan manbalar raqamlari bilan;
  - `check`: `check_review` (iqtiboslar, manbasiz xatboshi, raqamlar annotatsiyada bormi) + qismga berilmagan manbaga ishora;
  - `revise`: faqat o‘tmagan qismlar, aniq kamchiliklar ro‘yxati bilan; kamchilik ko‘paygan variant qabul qilinmaydi.
    2 martadan keyin ham o‘tmagan qism `check.ok: false` bilan qoladi.
- Ishga tushirish: `POST /api/research/deep` → `research_runs` (migratsiya `0008`) + `deep_research` vazifasi
  (`max_attempts=1`). Worker har tugundan keyin `progress` ni yozadi:
  `{node, next, completed, sub_questions, sources, sections, revision_round, failing_parts}`; xatoda
  `status=failed` va o‘zbekcha `error`. Maxfiy ma’lumotli savol — 422 (tashqi bazalarga ketadi); bir foydalanuvchida
  ≤2 faol tadqiqot (429); hech bir qidiruv manbasi sozlanmagan bo‘lsa — 503.
- `result`: `question`, `sub_questions`, `parts` (`kind: intro|section|conclusion`, `heading`, `text`, `sources`,
  `check`, `revisions`), `sources` (`n`, `work` — o‘z `provenance` i bilan, `sub_questions`), `text` (Markdown),
  `check` (`ok`, `failed_parts`, `revision_rounds`, `invalid_markers`, `unverified_numbers`, `uncited_sources`),
  `searches`, `warnings`, `llm`.
- Hisobot: `{"kind": "research", "run_id": "...", "heading"?}` — qismlar sarlavhalari bilan, tekshiruv qayta hisoblanadi,
  manbalar adabiyotlar ro‘yxatiga (APA/GOST) qo‘shiladi.
- LangSmith tracing o‘chiq: graf `tracing_context(enabled=False)` ichida ishlaydi. Testlar: soxta LLM va soxta qidiruv
  (`tests/unit/test_deep_research_graph.py`), API/worker/hisobot — haqiqiy Postgres (`tests/integration/test_deep_research.py`).
  Haqiqiy lokal model bilan sifat hali baholanmagan.

## Testlar
Integratsiya testlari `TEST_DATABASE_URL` dagi bazadan foydalanadi
(default `postgresql+psycopg://econoai:econoai@localhost:5432/econoai_test`); baza bo‘lmasa — `skip`
(CI da skip xato hisoblanadi). LLM testlari soxta transport yoki soxta provayder bilan ishlaydi (faqat `tests/` ichida),
tarmoqqa chiqmaydi.

```bash
uv run pytest -q
```

Real tashqi API testlari va Docling testi default holatda tanlanmaydi (skip emas — deselect), CI da alohida job:

```bash
uv run pytest -q -m live
```

```bash
uv sync --extra docs && uv run pytest -q -m docling
```

```bash
uv run ruff check . && uv run ruff format --check .
```
