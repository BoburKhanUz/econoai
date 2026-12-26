# EconoAI — Overnight Completion Sprint: yakuniy hisobot

Sana: 2026-12-20. Tech Lead (Claude Code) 6 parallel jamoa (agent) bilan ishladi.
Barcha raqamlar haqiqiy ishga tushirishlardan olingan. Bajarilmagan narsa «bajarilmadi», tekshirilmagan narsa «sinalmagan»
deb yozilgan. Barcha LLM sinovlari **CPU** da bajarilgan (4 vCPU, GPU yo‘q), bu GPU sinovi emas.

## Yangilanish (2026-12-21) — foydalanuvchi qarorlaridan keyin

- **M-1 bajarildi.** BoburKhanUz/econoai#22–#27 tavsiya etilgan tartibda `develop` ga merge qilindi (`9216697`).
  Natijaviy `develop` daraxti integratsiya `d93ae82` bilan bir xil (`50610d0`), shuning uchun 5–6-bo‘limlardagi stek
  natijalari shu holatga tegishli. `develop` push CI: 7/7 yashil. #28 yopildi (branch saqlangan).
- **M-2:** birlashgan `develop` da namoyish ×3 alohida qayta o‘tkazilmadi — daraxt `d93ae82` bilan bir xilligiga
  tayanildi.
- **D-01 hal qilindi** (foydalanuvchi: 2-variant). BoburKhanUz/econoai#30 merge qilindi (`02d4ba4`):
  `python -m app.cli rescan-confidential [--apply]`, ADR-018. Stek bazasida dataset 0 ta edi — tuzatadigan haqiqiy
  soxta belgi topilmadi; buyruq sintetik dataset bilan stekda oxirigacha sinaldi. Hujjat va suhbatlar uchun
  qayta tekshiruv backlogda qoldi.
- `main` ga tegilmagan (`c254955`).

## 1. Repozitoriy va boshlang‘ich holat

- Repozitoriy: `BoburKhanUz/econoai` (public).
- Boshlang‘ich commit: `develop` = `07148cd1e12178e3530d0e54db80ed21e5b69471` (PR #21 merge).
- `main` = `c254955`, **tegilmagan**.
- Sprint davomida `develop` va `main` ga to‘g‘ridan-to‘g‘ri hech narsa yozilmadi va hech narsa merge qilinmadi.
- Muhit: bulut konteyner, lokal Ollama, model `gemma4:e4b`.
  Docker Compose stek: Postgres+pgvector, api, worker (Docling), web.

## 2. Jamoalar va ular bajargan ishlar

Har jamoa `07148cd` dan alohida worktree va branchda ishladi.

Umumiy fayllarga egalik oldindan belgilandi:

| Fayl | Egasi |
|---|---|
| `uz.ts` | frontend |
| `reports/labels.py` | research |
| `llm/privacy.py`, `core/config.py`, compose, CI | devops |
| `demo_scenarios.py` | QA |

Boshqa jamoaning fayliga tegadigan topilma Tech Lead orqali o‘sha fayl egasiga yuborildi (masalan, yangi diagnostika
kalitlari economic-ai → frontend va research). Jamoalar haqiqiy LLM chaqirmadi va stekka tegmadi. Stek va haqiqiy
model bilan faqat Tech Lead ishladi.

| Jamoa | Branch (HEAD) | Commit | Asosiy natija |
|---|---|---|---|
| A — Scientific Research AI | `overnight/research` (`0c4c9f7`) | 10 | Iqtibos tekshiruvi (sarlavha, ro‘yxat, muallif-yil); deep research lifecycle; hujjat Q&A `[1, 2]` va raqam tekshiruvi; metodologiyani uzilishda bekor qilish; `llm_timeout` xabari; DOI normallashtirish; DOCX yorliqlari |
| B — Economic Problem Analysis AI | `overnight/economic-ai` (`832ae3a`) | 7 | OLS diagnostikasi (Breusch–Pagan, Jarque–Bera, VIF, shart soni); prognozda naive interval tuzatildi, holdout RMSE/MAPE, Ljung–Box; robust OLS t(n−k) bo‘yicha; golden testlar; `docs/methodology/diagnostics.md` |
| C — Economic Data Engineering | `overnight/data` (`c4bd14a`) | 8 | WB metama’lumoti va qamrov; soxta «maxfiy» bayroq tuzatildi; CSV/XLSX parsing; uzun format (opt-in); IMF/OECD baholandi, boshlanmadi |
| D — Frontend va UX | `overnight/frontend` (`e0b82d5`) | 10 | SSE `stream_cut`; 401 → `/login?next=`; o‘zbekcha xatolar; tashlab ketilgan maydonlar ko‘rsatildi; proxy 504; unit testlar; e2e `09-session` |
| E — QA | `overnight/qa` (`51a5465`) | 6 (2 tasi Tech Lead) | 43 kontrakt testi; mustaqil ekonometrik tekshiruvlar; marshrut qamrovi; demo skriptida xato payload’i |
| F — DevOps va xavfsizlik | `overnight/devops` (`3b3315b`) | 19 | Request-id va sirlarni yashirish; worker heartbeat va healthcheck; image pin; `CancelOnDisconnectMiddleware`; LLM uchun birinchi token va pauza timeoutlari; auth enumeration himoyasi; 10 MB limit; o‘zbekcha 422/404/405 |
| Tech Lead | `audit/demo-regression-07148cd`, `overnight/integration`, `overnight/report` | — | Namoyish regressiyasi va root cause; jamoalararo topilmalarni taqsimlash; integratsiya; stek va haqiqiy LLM sinovlari; ushbu hisobot |

Har jamoaning batafsil hisoboti o‘z branchidagi `docs/audit/overnight/<jamoa>.md` da. Unda audit (dalil bilan),
commitlar, aniq test buyruqlari, boshqa jamoalar uchun topilmalar va backlog bor.

## 3. O‘zgartirilgan fayllar

Yangi dependency va yangi migratsiya yo‘q (Alembic head `0008`).

- **A — research (28 fayl):**
  - kod: `app/references/review.py`, `app/research/{methodology,recommendations,topics,streaming}.py`,
    `app/research/deep/{checks,graph,runs}.py`, `app/api/{research,deep_research}.py`, `app/documents/qa.py`,
    `app/reports/{docx_builder,labels,service,spec}.py`, `app/connectors/{service,types}.py`;
  - testlar, `docs/audit/overnight/research.md`.
- **B — economic-ai (8 fayl):**
  - kod: `app/analysis/{diagnostics (yangi),forecast,frame,panel,regression}.py`;
  - test: `tests/unit/test_analysis_diagnostics.py`;
  - hujjat: `docs/methodology/diagnostics.md`.
- **C — data (14 fayl):**
  - kod: `app/api/datasets.py`, `app/datasets/{parsing,service}.py`, `app/datasources/{service,worldbank}.py`;
  - fixture va testlar;
  - hujjat: `docs/data/datasets-va-worldbank.md`.
- **D — frontend (23 fayl):**
  - proxy: `apps/web/src/app/api/[...path]/route.ts`;
  - kutubxona: `src/lib/{chatStream,proxyError (yangi),api,analysisStream,askStream}.ts`;
  - 8 komponent;
  - `src/i18n/uz.ts`, `globals.css`;
  - testlar: `test/*`, `e2e/09-session.spec.ts`.
- **E — qa (11 fayl):**
  - `services/api/tests/contract/*` (yangi), `tests/qa_route_coverage.py`,
    `tests/unit/test_qa_independent_econometrics.py`;
  - `scripts/demo_scenarios.py` — faqat xato chiqishi, mezonlar o‘zgarmagan.
- **F — devops (43 fayl):**
  - konfiguratsiya: `.env.example`, `docker-compose.yml`, `.github/workflows/ci.yml`;
  - core: `app/core/{disconnect,errors,limits,request_id (yangi),logging,config}.py`;
  - LLM: `app/llm/{http,ollama,openai,anthropic,privacy,registry}.py`;
  - auth, jobs, worker, CLI: `app/auth/*`, `app/api/{auth,system}.py`, `app/jobs/*`, `app/worker.py`, `app/cli.py`, `app/main.py`;
  - skriptlar: `scripts/{backup,bench_llm}.py`;
  - hujjatlar: `docs/user-guide/{backup,namoyish-noutbuk}.md`;
  - testlar.
- **Tech Lead:**
  - `docs/audit/2026-12-20-demo-regression-07148cd.md`, regressiya loglari va `docs/audit/probes/demo_log_table.py`
    (`audit/demo-regression-07148cd`);
  - QA testlarida 2 ta tuzatish (`cff24bf`, `51a5465`);
  - ushbu hisobot.

## 4. PR va branchlar

| PR | Branch | CI | Holat |
|---|---|---|---|
| BoburKhanUz/econoai#22 | `overnight/research` | 7/7 yashil | ochiq, merge qilinmagan |
| BoburKhanUz/econoai#23 | `overnight/economic-ai` | 7/7 yashil | ochiq, merge qilinmagan |
| BoburKhanUz/econoai#24 | `overnight/data` | 7/7 yashil | ochiq, merge qilinmagan |
| BoburKhanUz/econoai#25 | `overnight/frontend` | 7/7 yashil | ochiq, merge qilinmagan |
| BoburKhanUz/econoai#26 | `overnight/qa` | 7/7 yashil | ochiq, merge qilinmagan |
| BoburKhanUz/econoai#27 | `overnight/devops` | 7/7 yashil | ochiq, merge qilinmagan |
| BoburKhanUz/econoai#28 | `overnight/integration` | 7/7 yashil | qoralama, faqat birgalikdagi CI uchun, **merge qilinmaydi** |
| ushbu hisobot PR | `overnight/report` | — | ochiq |
| — | `audit/demo-regression-07148cd` | — | regressiya hisoboti va loglari (`c795cf3`), PR ochilmagan |

CI joblari: Backend (lint + tests), Frontend (lint + typecheck + build), Econometrics golden tests, Academic APIs
(real calls), Document parsing (Docling), DOCX reports open in LibreOffice, Docker Compose end-to-end smoke test
(haqiqiy Ollama bilan). Barcha PR’lar `mergeable_state: clean`.

Devops PR’i (#27) CI va compose’da `pgvector/pgvector:1.0.0-pg16` image’ini qotiradi. U CI’da yuklab olindi va
compose e2e o‘tdi.

**Tavsiya etilgan merge tartibi** (integratsiyada sinalgan, konfliktsiz):
research → economic-ai → data → frontend → qa → devops.

## 5. Test natijalari

### 5.1 Jamoalar (har biri o‘z branchida, `07148cd` asosida, Postgres+pgvector haqiqiy, LLM — `tests/fakes.py`)

| Jamoa | To‘liq backend to‘plami | Boshqa |
|---|---|---|
| A | 498 passed, 16 deselected (`320f2ae`) | live 10 passed + 1 skipped (xizmat `rate_limited`); docx_render 2 passed; keyingi commitlar maqsadli testlandi |
| B | 492 passed, 16 deselected (`c429cff`) | `e5f5f7e` dan keyin maqsadli testlar: 40 + 97 passed |
| C | 496 passed, 17 deselected | live World Bank 2 passed |
| D | backend o‘zgarmagan | lint, typecheck, build OK; `test/lib.test.ts` 10/10 |
| E | 531 passed, 16 deselected (`07148cd` dagi 474 testning hammasi o‘tdi) | live 12, docx_render 2, docling 2 passed |
| F | 528 passed, 1 failed (`542343f`; o‘z yangi testi, `165d816` da tuzatildi) | keyin barcha integratsiya fayllari maqsadli: 63 + 88 + 38 + 5 passed; unit 362 passed |

### 5.2 Integratsiya kodi (`overnight/integration` = `d93ae82`, oltita branch birga)

Birinchi urinishda 2 ta QA testi yiqildi, ikkalasi ham boshqa branchlar bilan birga ishga tushganda:
- naive interval testi eski sigma formulasini kutardi (economic-ai uni tuzatgan);
- kontrakt testi `startsWith("/api/auth/")` satrini endpoint yo‘li deb oldi.

Ikkalasi `51a5465` da tuzatildi. Endi testlar merge tartibiga bog‘liq emas.

| Tekshiruv | Natija |
|---|---|
| `uv run pytest -q` | **680 passed, 17 deselected** (87 s) |
| `uv run pytest -q -m live` | **13 passed** (haqiqiy OpenAlex, Crossref, arXiv, World Bank) |
| `uv run pytest -q -m docx_render` | **2 passed** (LibreOffice) |
| `ruff check` + `ruff format --check` | toza, 211 fayl |
| `npm ci && npm run lint && npm run typecheck && npm run build` | o‘tdi |
| `test/lib.test.ts` | 10/10 |
| GitHub CI (BoburKhanUz/econoai#28) | 7/7 yashil |

### 5.3 Docker stek integratsiya kodi bilan (haqiqiy Ollama `gemma4:e4b`, CPU)

Stek `overnight/integration` dan `docker compose -p econoai up -d --build --wait` bilan qurildi. Postgres image
`pgvector/pgvector:1.0.0-pg16`. Docker Hub 429 qaytargani uchun u `mirror.gcr.io` dan yuklab olindi va shu nom bilan
teglandi; ichida `vector--1.0.0` va PostgreSQL 16.16 bor. Konteynerlarda integratsiya kodi borligi tekshirildi.

| Tekshiruv | Natija |
|---|---|
| `up --wait` | 4 konteyner `healthy`, jumladan **worker** (yangi healthcheck) |
| `X-Request-ID` javob header’ida | bor (`/api/health` web proxy orqali) |
| `scripts/smoke_test.py --expect-llm` | **72 PASS, 0 WARN, 0 FAIL — ALL PASSED** |
| Playwright `npx playwright test --trace off`, `E2E_EXPECT_LLM=1` | **13/13 passed** (39.6 s): 01-auth, 02-navigation (390px bilan), 03-analysis (panel, ADF/Granger), 04-methodology, 05-search, 06-chat-llm, 07-deep-research, 08-admin (2), **09-session** (yangi) |
| `scripts/backup_check.py` (drill: zaxira → hammasini o‘chirish → tiklash) | **BACKUP CHECK PASSED**: barcha jadvallar qator soni mos, 59/59 fayl sha256 mos; qayta kirish, dataset, run, hujjat va yangi hisob tiklangan bazada ishladi |
| Namoyish ssenariylari ×3 integratsiya kodida | **3/3 PASS, 189 / 1 / 0** (5.5) |

### 5.4 Namoyish regressiyasi `develop` = `07148cd` da (sprintdan oldingi kod)

Batafsil: `docs/audit/2026-12-20-demo-regression-07148cd.md` (`audit/demo-regression-07148cd` branchida).

- **1-ishga tushirish** (parallel jamoalar CPU’ni band qilgan, load average 10–19): **55 / 1 / 1**, 1-urinishda to‘xtadi.
  Root cause zanjiri:
  1. metodologiya oqimsiz, web proxy 300 s `headersTimeout` da uzdi (502 «Backend bilan aloqa yo‘q»);
  2. API va Ollama generatsiyani to‘xtatmadi: Ollama log’ida so‘rov proxy uzgandan ~5.5 daqiqa keyin `200 | 10m30s`
     bilan tugagan;
  3. navbatdagi tavsiyalar so‘rovi 120 s ichida birinchi tokenni ololmadi → FAIL.
- **2-ishga tushirish** (bo‘sh mashina, xuddi shu commit): **3/3 PASS, 63 / 1 / 0 ×3** (2173, 2209, 2045 s).
  Uchala WARN ham AI matnidagi iqtibossiz bitta xatboshi (chuqur tadqiqot «Kirish», mavzular, tavsiyalar).
  Tekshiruv ularni to‘g‘ri belgilagan.
- Asos `b3f4c45` (63/0/0 ×3) ga nisbatan **kod regressiyasi yo‘q**. Deterministik natijalar aynan bir xil. WARN’lar
  model chiqishining nostabilligi: tegishli promptlar va tekshiruv kodi o‘zgarmagan. `0a9deec` da ham 3 urinishda
  3 WARN bo‘lgan.

### 5.5 Namoyish ssenariylari ×3 integratsiya kodida (`d93ae82`)

Buyruq: `demo_scenarios.py --repeat 3 --expect-llm --deep --render`, bo‘sh mashinada (20:15:53Z – 22:08Z).
Mezonlar o‘zgarmagan: QA PR faqat xato payload’ini chop etadi. Skript natijasi:
`RESULT: all 3 repetitions passed (2061 s, 1941 s, 2736 s); 1 warning(s)`, `EXIT=0`. Ollama’da 4xx/5xx yo‘q.

| Ssenariy | 1-urinish | 2-urinish | 3-urinish | `07148cd` (2-ishga tushirish) | Asos `b3f4c45` |
|---|---|---|---|---|---|
| Kirish | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 ×3 | 1 / 0 / 0 ×3 |
| 1 — Tadqiqotchi | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 ×3 | 15 / 0 / 0 ×3 |
| 2 — Iqtisodchi | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 ×3 | 8 / 0 / 0 ×3 |
| 3 — Hisobot | 16 / 0 / 0 | 16 / 0 / 0 | 16 / 0 / 0 | 16 / 0 / 0 ×3 | 16 / 0 / 0 ×3 |
| 4 — Tadqiqot yordamchisi | 22 / 0 / 0 | 22 / **1** / 0 | 22 / 0 / 0 | 22 / 1 / 0 ×3 | 22 / 0 / 0 ×3 |
| Tozalash | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 ×3 | 1 / 0 / 0 ×3 |
| **Jami** | **63 / 0 / 0** | **63 / 1 / 0** | **63 / 0 / 0** | 63 / 1 / 0 ×3 | 63 / 0 / 0 ×3 |
| Davomiylik | 2061 s | 1941 s | 2736 s | 2173 / 2209 / 2045 s | 2214–2438 s |

**Jami: 189 PASS / 1 WARN / 0 FAIL. Regressiya yo‘q.**
- Deterministik natijalar `07148cd` va asos bilan aynan bir xil:
  - 28 natijadan 17 tasida DOI;
  - FE `ln_Investitsiya` = 0.116, Hausman p = 3.50e-24;
  - gipoteza β = 0.1158, p = 0.07385 → «Tasdiqlanmadi»;
  - katalogda 8 usul, 6 tasi hisoblanadi;
  - APA/GOST DOCX → 5 sahifali PDF.
- Iqtibos tekshiruvi qat’iyroq bo‘lsa ham (research PR), uchala urinishda mavzular, tavsiyalar (1- va 3-urinish)
  va chuqur tadqiqot to‘liq o‘tdi. Chuqur tadqiqot har safar `rounds=2` dan keyin `ok=True`.
- Metodologiya 3/3 PASS.
- Panel sharhi: 4, 9 va 7 son, `unverified=[]`.

**Yagona WARN (2-urinish, tavsiyalar):** `unverified_numbers=['3.50124']`. Model Hausman p-qiymatini LaTeX’da yozgan:
`$p = 3.50124\mathrm{e}-24 < 0.05$`. Raqam tekshiruvi `\mathrm{e}-24` ni o‘qimaydi, shuning uchun haqiqiy sonni
«tasdiqlanmagan» dedi. Bu N-1 topilmasining ikkinchi haqiqiy holati. `0a9deec` qabul sinovidagi WARN 1 ham aynan
`unverified_numbers=['3.50124']` edi va o‘shanda sababi tasdiqlanmagan edi. Endi sabab aniq.

3-urinish uzoqroq davom etdi (2736 s); WARN yoki xato yo‘q. Sabab alohida tahlil qilinmadi: Ollama so‘rovlari
davomiyligi evidence log’ida.

Loglar (shu branchda, `docs/audit/logs/overnight/`):
- `2026-12-20-integration-demo-x3-d93ae82.log` va `-demo-evidence-`;
- `-smoke-`, `-playwright-`, `-backup-check-`;
- `-probe-features-`, `-probe-disconnect-`.

Probe skriptlari: `docs/audit/probes/probe_features.py`, `docs/audit/probes/probe_disconnect.sh`.

## 6. Haqiqiy LLM bilan natijalar (Ollama `gemma4:e4b`, CPU; Tech Lead)

| Nima | Kod | Natija |
|---|---|---|
| Namoyish ×3 (2-ishga tushirish) | `07148cd` | 3/3 PASS, 189/3/0; WARN’lar 5.4 da |
| Smoke `--expect-llm` | `d93ae82` | 72/0/0. Chat, hujjat Q&A, tahlil sharhi (18 son, `unverified=[]`), adabiyot sharhi, metodologiya va deep research oqimi model bilan ishladi |
| Playwright `06-chat-llm` | `d93ae82` | passed |
| **OLS sharhi** (respublika qatori, `ln_YHM ~ ln_Investitsiya + Mehnat_ulushi`, HC1), yangi diagnostika bilan, ×3 | `d93ae82` | 2/3 da `unverified=[]` (8 son). 1/3 da `unverified=['1.18','1.25']`: model p-qiymatlarni LaTeX’da yozgan (`$1.18\text{e-}16$`), raqam tekshiruvi bu formatni o‘qimaydi. Qiymatlar haqiqiy (F p = 1.18e-16, p = 1.25e-06), lekin tekshiruv ularni to‘g‘ri ravishda «tasdiqlanmagan» dedi. Shu javobda Breusch–Pagan uchun H0 teskari ifodalangan («gomoskedastik emasligi haqidagi H0»). Yangi topilmalar N-1 va N-2 |
| **Prognoz sharhi** (ETS damped, holdout va Ljung–Box bilan) ×3 | `d93ae82` | 3/3 `unverified=[]` (9, 11, 12 son). Ljung–Box H0 to‘g‘ri ifodalangan. Har safar «qator qisqa» ogohlantirishi bor |
| **Metodologiya: mijoz uzilsa bekor qilish** | `d93ae82` | **To‘g‘ridan-to‘g‘ri API (:8000):** ishlaydi. 45 s da uzildi → API log `client disconnected before the response: POST /api/research/methodology cancelled`, Ollama so‘rovi shu soniyada tugadi (`44.99s`). **Web proxy (:3000) orqali, ya’ni brauzer yo‘li:** **ishlamaydi**. Proxy mijoz uzilganini API’ga uzatmaydi (`route.ts` da `req.signal` yo‘q), API generatsiyani oxirigacha bajardi (`200`, 2m0s). Proxy o‘zining 300 s chegarasida uzadigan holat (regressiyadagi zanjir) haqiqiy stekda **sinalmagan**; devops buni haqiqiy ilova va soxta Ollama bilan testlagan |
| `llm_timeout` (model band) xabari | — | haqiqiy stekda **sinalmagan** (faqat FakeProvider testlari) |
| World Bank importi (haqiqiy API) | `d93ae82` | `FP.CPI.TOTL.ZG, NY.GDP.MKTP.KD.ZG` × `UZB, KAZ, TJK`, 2018–2025: 24 qator, `confidential: false`, `privacy_flags: null`. Provenance’da `indicator_meta` (nom, manba tashkiloti), `data_version`, `request_urls`. Qamrov bo‘shlig‘i haqida qator chiqmadi; bo‘shliq bo‘lmagani yoki ko‘rsatilmagani alohida tekshirilmagan |
| DOCX (OLS + prognoz run’lari) | `d93ae82` | «Model diagnostikasi», «Multikollinearlik (VIF)», «Shart soni», RMSE, MAPE, Ljung–Box yorliqlari bor; xom kalitlar yo‘q |

## 7. Mock va real integratsiyalar

| Integratsiya | Holat | Qanday tekshirildi |
|---|---|---|
| OpenAlex, Crossref, arXiv | **real** | live testlar (13 passed), CI «Academic APIs», demo ssenariylari |
| World Bank (v2 WDI, Data360 zaxira) | **real** | live testlar, haqiqiy stekda import (6-bo‘lim) |
| Semantic Scholar | `not_configured` (kalit yo‘q) | namuna natija qaytarmaydi |
| Scopus | `not_configured` (API kaliti va obuna yo‘q) | «ishlaydi» deb e’lon qilinmaydi (ADR-006) |
| SIAT ma’lumotlari | real fayllar `demo/data` (CC BY 4.0), oflayn | demo ssenariylari |
| IMF, OECD | **yo‘q**, faqat baholandi | `docs/audit/overnight/data.md` §7 (`overnight/data`) |
| LLM: Ollama `gemma4:e4b` | **real** (lokal, CPU) | 6-bo‘lim |
| LLM: bulut provayderlar | kod bor, sukut bo‘yicha o‘chiq (`LLM_CLOUD_ENABLED`) | faqat mock testlar, haqiqiy chaqiruv yo‘q |
| Docling (PDF, DOCX) | **real** | `-m docling`, CI, smoke, demo |
| LibreOffice (DOCX → PDF) | **real** | `-m docx_render`, CI, demo `--render` |
| Unit/integratsiya testlaridagi LLM | **mock** (`tests/fakes.py`) | faqat `tests/` ichida |
| Unit testlardagi tashqi HTTP | **mock** (`httpx.MockTransport`, yozib olingan javoblar) | faqat `tests/` ichida |

UI va API’da mock natija haqiqiy natija bilan aralashtirilmaydi; namuna ma’lumot `is_sample` bilan belgilanadi.

## 8. Topilgan muammolar

**Sprint davomida tuzatilganlar** (jamoalar PR’larida, haqiqiy stekda tekshirilgani belgilangan):

| # | Muammo (`07148cd` da) | Tuzatish | Haqiqiy stekda |
|---|---|---|---|
| 1 | WDI kasr qiymatlari JSHSHIR deb topilib, WB datasetlari soxta «maxfiy» bo‘lardi | data `16999ae`, devops `98bedcf` | ✔ `confidential: false` |
| 2 | Prognozdagi naive interval formulasi noto‘g‘ri | economic `67aaa52` | golden testlar |
| 3 | Robust OLS p-qiymatlari normal taqsimotdan olinardi (Stata va R t(n−k) ishlatadi) | economic `e5f5f7e` | golden testlar |
| 4 | OLS va prognozda diagnostika yo‘q edi (BP, JB, VIF, Ljung–Box, RMSE/MAPE) | economic, research, frontend | ✔ API, DOCX, AI sharhi |
| 5 | Oqimsiz endpoint mijoz ketgandan keyin ham LLM’ni band qilardi | devops `b6f10a5`, research `d44dd1b` | ✔ to‘g‘ridan-to‘g‘ri; ✘ brauzer/proxy yo‘li (N-6) |
| 6 | Birinchi token kutish (navbat, model yuklash) va oqimdagi pauza bitta 120 s edi | devops `4be250d` | sinalmagan (sekin holat qayta yaratilmadi) |
| 7 | Proxy timeout «Backend bilan aloqa yo‘q» deb noto‘g‘ri aytardi | frontend `dd6fc0b` | unit test (haqiqiy undici timeout) |
| 8 | SSE yakuniy hodisasiz tugasa UI buni sezmasdi | frontend `9966180` | unit testlar |
| 9 | Deep research run’lari «running» holatida osilib qolishi mumkin edi | research `8641f1d` | integratsiya testlari |
| 10 | Iqtibos tekshiruvi sarlavha ostidagi va ro‘yxat matnini o‘tkazib yuborardi | research `35a3418` | demo ×3 (5.5) |
| 11 | XLSX’da bo‘sh katakli son ustuni matnga aylanardi | data `b48902b` | unit testlar |
| 12 | Anonim foydalanuvchi har qanday job natijasini va model nomini ko‘rardi | devops `a701c4c`, `2b8a5b4` | route-auth testi |
| 13 | Email enumeration (noma’lum email bloklanmasdi) | devops `10a9cb5` | integratsiya testlari |
| 14 | 422/404/405 inglizcha edi | devops `e32047d` | kontrakt testlari |

**Ochiq muammolar** (shu jumladan bu kecha haqiqiy stekda topilganlar):

- **N-1** — AI sharhida LaTeX (`$…$`, `\text{e-}16`, `\mathrm{e}-24`):
  - raqam tekshiruvi bunday sonlarni o‘qimaydi va ular «tasdiqlanmagan» deb chiqadi;
  - kuzatilgan holatlar: OLS sharhi (1/3), integratsiya demo’sidagi yagona WARN va `0a9deec` dagi WARN 1;
  - web’da matematik formatlash kutubxonasi (KaTeX yoki MathJax) yo‘q, shuning uchun UI’da xom `$` belgilar chiqadi
    (kod bo‘yicha xulosa, brauzerda ko‘rilmagan).
- **N-2** — Diagnostika testi sharhida H0 teskari ifodalangan (Breusch–Pagan, 1/3). D4 dagi H0 qoidasi faqat
  koeffitsient p-qiymatlarini qamraydi.
- **N-3** — Iqtibos WARN’lari: har urinishda bitta AI xatboshisi manbasiz (regressiya 3/3). Tekshiruv uni belgilaydi,
  ammo ulush o‘lchanmagan.
- **N-4** — Manba metadata’sida HTML belgilari (`&amp;`) va buzuq muallif nomlari («Khamdamov, S. (.-J.»).
- **N-5** — Tavsiyada 5% darajada ahamiyatsiz natija «ijobiy ta’sir kuzatiladi» deb yozilgan; «Cheklovlar» qismi
  esa to‘g‘ri.
- **N-6** — Web proxy mijoz uzilishini API’ga uzatmaydi (FE-9 / F-03). Brauzer yopilganda yoki «To‘xtatish»
  bosilganda oqimsiz so‘rov oxirigacha ishlaydi.
- **R-1 / FE-1** — Metodologiya hali oqimsiz. CPU band bo‘lsa 300 s chegarasidan oshadi (regressiyaning 1-ishga
  tushirishi). Bo‘sh mashinada 1m20s–1m30s.
- **D-01** — Stek bazasida ilgari import qilingan WB datasetlarida soxta «maxfiy» bayroq qolgan bo‘lishi mumkin.
  Tuzatish ADR-009 ga istisno bo‘ladi, shuning uchun **foydalanuvchi qarori kerak**.
- **Mavzular so‘rovi CPU’da 6–7.5 daqiqa** davom etadi (bo‘sh mashinada ham). Oqimli (SSE) bo‘lgani uchun yiqilmaydi,
  lekin namoyishda uzoq.
- Jamoa hisobotlaridagi boshqa ochiq bandlar 11-bo‘limdagi backlogda.

## 9. Bajarilmagan vazifalar

- Hech qaysi PR merge qilinmadi (foydalanuvchi ko‘rsatmasi). `main` ga tegilmadi.
- GPU va namoyish noutbuki sinovi bajarilmadi: noutbuk kerak.
- MS Word’da DOCX ochish sinovi bajarilmadi; faqat LibreOffice.
- `llm_timeout` xabari, proxy 300 s yo‘li orqali bekor qilish va worker’ni ish paytida qayta ishga tushirish
  (`requeue_stale`) haqiqiy stekda sinalmadi.
- Yangi UI elementlari brauzerda ko‘z bilan ko‘rilmadi (Playwright o‘tdi, skrinshot sharhi yo‘q): manba izohlari,
  WB so‘rov URL lari, diagnostika jadvallari.
- VAR, IRF va kointegratsiya qo‘shilmadi. Asos: 16 yillik qatorda testlar kuchi past, ~20 soat ish (economic §7).
  P2 backlog.
- IMF va OECD connectorlari qo‘shilmadi (data §7). MVP gacha tavsiya etilmaydi.
- Metodologiyani SSE ga o‘tkazish (R-1) API shartnomasini o‘zgartiradi, shuning uchun backlog’ga o‘tkazildi.
- `docs/user-guide/README.md`, `CLAUDE.md` va ADR-012 ga jamoalar taklif qilgan matnlar kiritilmadi. Ular merge
  qilingan kodga bog‘liq, merge’dan keyin kiritiladi (B-03).

## 10. Namoyish va production tayyorligi

**Namoyish (MVP, 10–30 foydalanuvchi, lokal stek):**
- **1–3-ssenariylar:** tayyor. `07148cd` ning ikki ishga tushirishida (yuklama ostida ham) va integratsiya kodida
  (×3) bir xil va to‘g‘ri natija berdi.
- **Integratsiya kodi (oltita PR birga):**
  - stek sinovlari: smoke 72/0/0, Playwright 13/13, backup drill PASS;
  - namoyish ×3: 189/1/0.
  Yagona WARN — LaTeX formatidagi haqiqiy son (N-1).
- **4-ssenariy:** bo‘sh mashinada tayyor. AI matnida bittadan «tekshiruvdan o‘tmagan» belgi chiqishi kutiladi.
  Mashina band bo‘lsa metodologiya yiqiladi. Namoyish kuni mashinada boshqa yuk bo‘lmasligi va `warm_cache.py`
  ishlatilishi shart.
- **GPU’da sinalmagan:** javob vaqtlari noutbukda o‘lchanishi kerak (F-11).
- PR’lar merge qilingandan keyin `develop` da shu regressiya yana bir bor o‘tkazilishi kerak.

**Production (server):** tayyor emas.
- `--profile server` yo‘q: Caddy, HTTPS, Secure cookie (F-06).
- Resurs limitlari yo‘q (F-09).
- AI endpointlarida per-user limit yo‘q (F-07).
- Upload kvotasi yo‘q (F-10).
- Scopus ruxsati yo‘q.

Lokal namoyish uchun bu bandlar shart emas.

## 11–12. Ertangi backlog (P0 / P1 / P2, taxminiy vaqt)

Manbalar: jamoa hisobotlari (`R-*`, `B-*`, `D-*`, `FE-*`, `QA-*`, `F-*`) va Tech Lead topilmalari (`N-*`).
Bu kecha bajarilganlar ro‘yxatdan chiqarildi:
- F-01: stek, smoke, healthcheck, backup;
- FE-2: Playwright (shu jumladan 390px);
- QA-5: demo FAIL tahlili;
- B-01: yorliqlar;
- B-02: OLS va prognoz sharhi ×3;
- D-02: privacy regex;
- QA-2: o‘zbekcha xatolar;
- QA-3: `use_t`.

### P0 — namoyishdan oldin

| ID | Vazifa | Soat | Qabul mezoni |
|---|---|---|---|
| M-1 | Foydalanuvchi qarori: PR #22–#27 ni tavsiya tartibida merge qilish; har biridan keyin CI | 1 | `develop` da CI yashil |
| M-2 | Merge’dan keyin `develop` da `demo_scenarios.py --repeat 3 --expect-llm --deep --render` va smoke | 2.5 | 3/3 PASS, FAIL yo‘q, WARN’lar tahlil qilingan |
| F-11 | Noutbukda (GPU): `bench_llm.py`, `OLLAMA_NUM_PARALLEL=1`, `ufw`, demo ×3 | 2 | `namoyish-noutbuk.md` qabul jadvali bajarilgan |
| R-2 | Haqiqiy LLM’da muallif-yil detektori va yangi qat’iy tekshiruv ta’sirini o‘lchash (10 ta topics/deep research) | 2 | Noto‘g‘ri ijobiylar ≤ 1; `ok:false` ulushi hisobotda |
| D-01 | Foydalanuvchi qarori: soxta «maxfiy» WB bayroqlari (ADR-009 istisnosi); tanlansa `rescan-confidential --dry-run/--apply` CLI (F-05) | 0.5 + 2 | Qaror yozilgan; dry-run ro‘yxati hisobotda |
| N-1 | AI sharhida LaTeX taqiqi (prompt) va raqam tekshiruvi `\text{e-}`, `\times 10^{}` ni tanishi | 1.5 | Golden test; 3 ta haqiqiy OLS sharhida `unverified=[]` |

### P1

| ID | Vazifa | Soat | Qabul mezoni |
|---|---|---|---|
| R-1 / FE-1 | Metodologiyani SSE yoki fon ishiga o‘tkazish (+ `MethodologyTab`) | 4–5 | CPU’da 6 daqiqalik so‘rov ham natija beradi; e2e yashil |
| N-6 / FE-9 / F-03 | Proxy’da `signal: req.signal`, uzilishni haqiqiy stekda tekshirish | 1 | Brauzer yopilganda API logida `cancelled`, Ollama so‘rovi tugaydi |
| N-2 | H0 qoidasini diagnostika testlariga ham kengaytirish (BP, JB, Ljung–Box) | 1 | Unit test; haqiqiy sharh ×3 da teskari ifoda yo‘q |
| N-3 | Iqtibos WARN ulushini kamaytirish: tavsiya va mavzularda bitta avtomatik qayta yozish, tuzilma jumlasi uchun prompt misoli | 3 | 10 urinishda WARN ulushi o‘lchangan va kamaygan; mezon yumshatilmagan |
| B-14 | Panel klaster SE: G/(G−1) tuzatishi va t(G−1) | 3 | Stata yoki R etaloni bilan golden; gipoteza verdikti qayta tekshirilgan |
| B-03 | User guide, `CLAUDE.md`, ADR-012 ni yangilash (jamoalar taklif qilgan matn) | 1 | Katalog, qo‘llanma va kod bir xil narsani aytadi |
| B-04 | ARIMA’da d ni ADF/KPSS bilan tanlash | 3 | Golden: AR(1) va random walk |
| R-3 | `ErrorKind="timeout"` (devops bilan) | 1 | Unit testlar, xabarlar o‘zgarmaydi |
| R-4 | Topics kalit so‘z bosqichiga SSE keep-alive | 1 | 15 s da ping |
| R-5 | SIAT dataset iqtibosi DOCX’da (CC BY 4.0) | 2 | Manba ro‘yxatda |
| R-6 | Q&A UI: `invalid_markers`, `numbers.unverified` ogohlantirishi | 1.5 | UI va e2e |
| D-03 | UI’da `long_format` katakchasi | 1.5 | SIAT ko‘rinishidagi XLSX UI dan yuklanadi; e2e |
| D-04 | Ko‘p qatorli (birlashtirilgan) sarlavhalar | 3 | 2 qatorli sarlavhali XLSX to‘g‘ri o‘qiladi |
| D-05 | DOCX manbasida birlik va `data_version` | 1 | WB run’li hisobotda bor |
| D-07 | Run’da dataset snapshot xeshi (migratsiya) | 3 | Run → aniq ma’lumot xeshi; downgrade bor |
| F-04 | Hujjat upload’idagi sinxron ishni threadpool’ga o‘tkazish (dataset upload bu kecha o‘tkazildi) | 1 | 50 MB yuklanayotganda `/api/health` < 200 ms |
| F-06 | `--profile server` (Caddy, HTTPS, Secure cookie) | 3 | `compose --profile server config` OK; staging |
| FE-3 | `lib.test.ts` ni CI’ga ulash | 0.5 | CI’da 10/10 |
| FE-4 | Oqimlar uchun «Qayta urinish» tugmasi | 2 | Uzilgan javob bir bosishda qayta yuboriladi |
| QA-4 | `/documents` va `/reports` e2e (LLM’siz) | 3 | CI e2e’da 2 yangi spec |
| UI-1 | Yangi UI elementlarini brauzerda ko‘z bilan tekshirish (desktop va 390px skrinshot) | 1 | Skrinshotlar hisobotda, siljish yo‘q |

### P2

| ID | Vazifa | Soat |
|---|---|---|
| N-4 | Manba metadata’sini tozalash (HTML belgilari, muallif nomlari) | 1.5 |
| N-5 | Tavsiyada ahamiyatsiz natijani «ijobiy ta’sir» deb atamaslik qoidasi va tekshiruvi | 1 |
| B-05..B-13 | Breusch–Godfrey (vaqt ustuni), Engle–Granger, Johansen, VAR+IRF, panel Wooldridge/Pesaran, Mundlak Hausman, rolling-origin, R² nomlari, ko‘p taqqoslash izohi | 0.5–10 tadan, jami ~37 |
| R-7..R-11 | Gipoteza yorliqlari, SciPy iqtibosi, mijoz Work provenance’i, DOCX parametr nomlari, gipoteza ishorasi tekshiruvi | jami ~4.5 |
| D-06, D-08..D-12 | Kesh tozalash, tezlik, manfiy son va yil formatlari, kun/oy, WB fon ishi, IMF connector (faqat ADR va ruxsat bilan) | jami ~19 |
| F-07..F-10, F-12 | Rate limit va per-user parallel limit, restore’dan oldin xavfsizlik zaxirasi, resurs limitlari, upload kvotasi, timeout xabaridagi soniya | jami ~8 |
| FE-5..FE-8 | `useRequireUser` + `next`, birlik tarjimalari, `privacy_findings`, bosh sahifada connectorlar | jami ~2 |
| QA-1 qoldig‘i, QA-6..QA-9 | Anonim `worker-check` (navbat cheklangan, lekin ochiq), 500 testi, ARIMA testlari tezligi, diagnostika testlari, qamrov artefakti | jami ~7 |

**Jami taxmin:** P0 ≈ 11.5 soat (shundan 2 tasi foydalanuvchi qarori), P1 ≈ 41 soat, P2 ≈ 80 soat.
Batafsil qabul mezonlari jamoa hisobotlarida.
