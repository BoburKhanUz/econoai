# CLAUDE.md — EconoAI loyiha qoidalari

Bu fayl Claude Code (va boshqa AI yordamchilar) uchun EconoAI repozitoriysida ishlash qoidalarini belgilaydi.
Manba: asosiy loyiha topshirig‘i (2026-12-19) va `docs/audit/2026-12-19-repository-audit.md`.

## Loyiha
EconoAI — Economic Intelligence & Research Platform. Iqtisodiyot kafedrasi o‘qituvchilari, tadqiqotchilar,
doktorant/magistrant va talabalar uchun (dastlab 10–30 foydalanuvchi). MVP namoyishi: **2027-01-03**.
Tamoyil: «Ko‘rsatilmaydi! Bajariladi.»

## Qat’iy doira — faqat ikkita yo‘nalish
- **A. Scientific Research AI** — mavzu, ilmiy qidiruv, PDF tahlili, literature review, metodologiya,
  gipoteza, statistik/ekonometrik hisob, natijalarni sharhlash, iqtiboslar.
- **B. Economic Problem Analysis AI** — makro/mikro tahlil, ko‘rsatkichlar dinamikasi, hududlar va tarmoqlar,
  bog‘liqliklar, ekonometrik modellar, prognoz, sabab-oqibat, ssenariylar, dalilga asoslangan tavsiyalar.

Uchinchi modul qo‘shilmaydi. Doirani kengaytirish faqat foydalanuvchi tasdig‘i bilan.

## Ish qoidalari
1. Mavjud kodni tushunmasdan qayta yozma; ishlaydigan funksiyani o‘chirma.
2. Tasdiqlanmagan texnologiyani qo‘shma. Yangi dependency — avval litsenziya, faollik va testlarni tekshir,
   `docs/decisions/` da qisqa ADR yoz.
3. Tayyor ochiq kodli kutubxonalardan foydalanish birinchi o‘rinda (statsmodels, linearmodels, docling, ...).
4. Katta vazifani kichik bosqichlarga bo‘l; har bosqichda kod va test natijasini ko‘rsat.
5. Ishlamaydigan funksiyani ishlayapti deb ko‘rsatma. Sinalmagan narsa — "sinalmagan" deb yoziladi.
6. **Mock data va haqiqiy API natijasi hech qachon aralashtirilmaydi.** Mock/fixture faqat `tests/` ichida,
   UI da namuna ma’lumot bo‘lsa, aniq "namuna" belgisi bilan.
7. API kalitlari, `.env`, tokenlar GitHub ga joylanmaydi. Faqat `.env.example` (bo‘sh qiymatlar bilan).
   Repozitoriy **public** — buni doim yodda tut.
8. Har bir yangi modul uchun hujjat (README yoki docs/) va test yoziladi.
9. Foydalanuvchiga chiqadigan matn va natijalar — **o‘zbek tilida** (lotin). Kod, izoh, commit — ingliz tilida bo‘lishi mumkin.
10. Raqamli natija (statistika, koeffitsient, prognoz) faqat haqiqiy hisob-kitobdan olinadi — LLM raqam o‘ylab topmaydi.
    LLM hisoblash vositalarini chaqiradi va natijani sharhlaydi.
11. Har bir ilmiy da’vo manbaga (DOI/URL) bog‘lanadi; manbasiz iqtibos ko‘rsatilmaydi.

## Litsenziya qoidalari
- LICENSE fayli yo‘q repozitoriy kodi ko‘chirilmaydi (faqat g‘oya sifatida o‘rganiladi).
- AGPL (masalan SearXNG) — faqat alohida, o‘zgartirilmagan konteyner sifatida ishlatiladi; kodiga o‘zgartirish kiritilsa,
  manba kodini ochish majburiyati yuzaga keladi.
- FSL / "source-available" litsenziyalar (masalan FSL-1.1) — ishlatilmaydi.
- MinerU — Apache-2.0 + qo‘shimcha shartlar (onlayn xizmatda MinerU ishlatilganini ko‘rsatish majburiyati).

## Ma’lumot manbalari
- Scopus: faqat rasmiy Elsevier API va institutsional ruxsat orqali. **Scraping taqiqlanadi.**
  CiteScore ko‘rsatilganda Scopus sarlavha sahifasiga havola beriladi (Elsevier talabi).
- Scopus funksiyasi API kaliti va obuna tasdiqlanmaguncha "ishlaydi" deb e’lon qilinmaydi.
- Ochiq manbalar: OpenAlex, Crossref, Semantic Scholar, arXiv — har birining foydalanish shartlari va limitlari hurmat qilinadi.

## Arxitektura (qabul qilingan — `docs/architecture/mvp-architecture.md`, `docs/decisions/`)
- `apps/web` — Next.js + TypeScript (asosiy UI; Streamlit asosiy UI emas).
- `services/api` — Python 3.11 + FastAPI, yagona backend; `worker` jarayoni shu koddan.
- **Go MVP da ishlatilmaydi** (ADR-001).
- **LLM provayderi almashtiriladigan** (ADR-002): `app/llm/` interfeysi orqali; Ollama (lokal) va tashqi API lar bitta qatlamdan.
  Kodda provayder yoki model nomini qattiq yozma — faqat konfiguratsiya.
- PostgreSQL + pgvector (ADR-003). Redis — faqat o‘lchov bilan tasdiqlangan ehtiyojda; MVP navbati Postgres da (ADR-004).
- LangGraph — faqat ko‘p bosqichli research workflow uchun, `research/` ichida (ADR-005).
- Scopus — alohida connector; ruxsatsiz `not_configured`, namuna natija qaytarmaydi (ADR-006).
- Har bir tashqi natijada `Provenance` (source, retrieved_at, is_sample) bo‘ladi.
- Avval lokal namoyish (`docker compose up`), keyin serverga — faqat `.env` va compose profile farqi bilan (ADR-007).
- Yangi muhim texnik qaror — `docs/decisions/` da yangi ADR.

## Branch strategiyasi
- `main` — barqaror, sinovdan o‘tgan. `develop` — integratsiya. `feature/...` — alohida vazifa.
- Testdan o‘tmagan kod `main` ga qo‘shilmaydi.

## Buyruqlar
Butun stek (Docker): `cp .env.example .env` (POSTGRES_PASSWORD ni to‘ldiring), so‘ng
- `docker compose up -d --build --wait` — ishga tushirish (worker image ~4.8 GB: Docling, uning modellari va Tesseract OCR tillari image ichida); `python3 scripts/smoke_test.py [--expect-llm]` — e2e tekshiruv
- `docker compose exec api python -m app.cli create-user --email ...` — foydalanuvchi yaratish (`--admin`);
  `set-role --email ... --role admin|user`; admin sahifasi `/admin`, API `/api/admin/users` (`AdminUser` dependency)
  — web orqali ham: `POST /api/admin/users`, `POST /api/admin/users/{id}/password` (vaqtinchalik parol javobda bir marta);
  o‘z parolini o‘zgartirish `POST /api/auth/password`, sahifa `/account`
- `docker compose exec api python -m app.cli cleanup-orphan-files [--apply]` — qatorsiz (yetim) fayllar; sukut dry-run (ADR-024)
- `docker compose exec api python -m app.cli rescan-confidential [--apply]` — detektor qo‘ygan «maxfiy» belgisini qayta tekshirish (ADR-018)
- LLM: model nomi faqat `.env` da (`LLM_OLLAMA_MODEL`, ...); bulut default o‘chiq (`LLM_CLOUD_ENABLED`); ADR-009
- `docker compose down` — to‘xtatish (`-v` — ma’lumotlar bilan birga)
- Namoyish (4-bosqich): `python3 scripts/demo_scenarios.py --repeat 3 --expect-llm --render`; ma’lumotlar `demo/`
  (SIAT, CC BY 4.0; yangilash `cd services/api && uv run python ../../scripts/make_demo_data.py`)
- Hisobot/iqtiboslar: `app/references/` (APA/GOST, sharh), `app/reports/` (DOCX); `uv run pytest -q -m docx_render` — LibreOffice kerak
- Tahlil (3-bosqich): vositalar `services/api/app/analysis/tools.py` registrida; LLM faqat vosita tanlaydi,
  sharhdagi raqamlar `app/analysis/numbers.py` bilan tekshiriladi (ADR-012, ADR-013)
  Vaqt qatorlari (P1): `unit_root` (ADF) va `granger` — `app/analysis/timeseries.py`; `var`, `irf`, `cointegration`
  (Johansen) — `app/analysis/vector_ar.py` (`docs/user-guide/var-irf-kointegratsiya.md`); VECM/SVAR yo‘q;
  `fevd` (Cholesky, IRF tartibi) va `engle_granger` (2 qator, ikkala yo‘nalish) — o‘sha `vector_ar.py` da
  Farqlar farqi: `did` — `app/analysis/did.py` (2×2 yoki TWFE, obyekt bo‘yicha CR1 klaster, parallel trendlar;
  Callaway–Sant’Anna yo‘q; ADR-023, `docs/user-guide/farqlar-farqi.md`)
  Foyda va rentabellik: `profitability` — `app/analysis/profitability.py` (xo‘jalik/korxona; ADR-025,
  `docs/user-guide/foyda-rentabellik.md`)
- O‘qilgan maqolalar xotirasi (ADR-043): `docker compose exec api python -m app.cli read-articles --topic "..."` — mavzu
  bo‘yicha ochiq litsenziyali maqolalarni oldindan o‘qib saqlaydi; o‘chirish `SEARCH_MEMORY=false`
- Zaxira (P1): `python3 scripts/backup.py create|verify|restore --yes|drill --yes` (`docs/user-guide/backup.md`);
  `python3 scripts/backup_check.py` — to‘liq o‘chirish/tiklash sinovi (CI e2e da ham)
- O‘zbekiston iqtisodiyot jurnallari (ADR-039): `docker compose exec api python -m app.cli harvest-journals` (`app/journals/`,
  OAI-PMH; infocom.uz — sonlar sahifasidan, ADR-046; yaxlit sonlar maqolalarga ajratiladi, ADR-048; yana 13 jurnal — ADR-047; buyruq berilmaguncha `uz_journals` manbasi `not_configured`)
- Hujjatlar: PDF va DOCX (tur mazmunidan aniqlanadi, `app/documents/service.py` `detect_kind`), Docling worker da;
  skanerlangan PDF — Tesseract OCR (`uzb+uzb_cyrl+rus+eng`, faqat matni yo‘q sahifada; `DOCS_OCR_*`, ADR-020, `docs/user-guide/ocr.md`)
- Hujjat embedding (ADR-022): `.env.example` da `EMBEDDING_MODEL=bge-m3` (`ollama pull bge-m3`), `EMBEDDING_NUM_GPU=0`; uzilishda FTS; eski hujjatlar — `python -m app.cli reembed-documents`; baho `scripts/eval_rag.py`, real model testlari `uv run pytest -q -m ollama`
- Oddiy chat avval hujjatlarga qaraydi (ADR-049): `tool_turn.books_about` savolni hujjat vektorlari bilan solishtiradi (`ABOUT=0.61`),
  mos kelsa javob hujjatdan; umumiy bilim alohida sarlavhada, manbasiz javob UI da belgilanadi
- Keyin o‘qilgan maqolalarga (ADR-050): `ArticleMemory.about` sarlavha+annotatsiya vektori bilan (`read_articles.embedding`, 0019);
  vektorsizlarini `reembed-documents` to‘ldiradi; javob — `tool_turn._from_memory`
- SIAT (stat.uz, ADR-019): `app/datasources/siat.py` + `siat_service.py` (katalog, import, kesh + stale-if-error),
  `/api/datasets/siat*`; web — `DataSources.tsx` SIAT bloki. Faqat portalning JSON API si (HTML scraping yo‘q),
  CC BY 4.0 provenance; `siat_<id>` ma’nosi promptlarga `app/datasets/column_labels.py` orqali (web: `lib/columnLabels.ts`)
- IMF WEO (ADR-021): `app/datasources/imf.py` + `imf_service.py` (SDMX 2.1, kalitsiz, kesh + stale-if-error),
  `/api/datasets/imf/...`; web — `ImfImport.tsx`; haqiqiy qiymat va IMF prognozi ajratiladi (`docs/user-guide/imf.md`).
  OECD rad etilgan (O‘zbekiston ma’lumoti yo‘q)
- Namoyishga tayyorgarlik (6-bosqich): `python3 scripts/bench_llm.py` (GPU/tezlik),
  `python3 scripts/gpu_monitor.py --out x.csv -- <buyruq>` (nvidia-smi: harorat, chastota, throttling sabablari), `python3 scripts/warm_cache.py`
  (oflayn namoyish uchun kesh, SIAT `--siat <id>...` bilan; API jonli so‘rov bajarilmasa oxirgi haqiqiy javobni beradi); `docs/user-guide/namoyish-kuni.md`
- Tadqiqot yordamchilari (5-bosqich): `services/api/app/research/` (mavzu, metodologiya, gipoteza, tavsiyalar);
  LangGraph faqat `app/research/deep/` da (ADR-016); namoyish: `python3 scripts/demo_scenarios.py --expect-llm --deep`

Backend (`services/api`, uv kerak):
- `uv sync` · `uv run pytest -q` (integratsiya testlari `TEST_DATABASE_URL` dagi Postgres+pgvector bilan)
- `uv run pytest -q -m live` — haqiqiy ilmiy API lar; `uv sync --extra docs && uv run pytest -q -m docling` — Docling
- `uv run ruff check . && uv run ruff format --check .`
- `uv run alembic upgrade head` · `uv run alembic revision -m "..."` (migratsiyani qo‘lda yozing, downgrade bilan)

Frontend (`apps/web`, Node ≥ 20.9):
- `npm ci` · `npm run dev` · `npm run lint && npm run typecheck && npm run build`
- Brauzer e2e (Playwright, ADR-017; ishlab turgan stek kerak): `npm run test:e2e` — `e2e/README.md`
- UI matnlari faqat `src/i18n/uz.ts` da.

CI (`.github/workflows/ci.yml`): backend, frontend, golden testlar, compose e2e — hammasi yashil bo‘lishi shart.
