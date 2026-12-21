# Overnight QA hisoboti (Team E — QA va testlash)

- Branch: `overnight/qa` (worktree `/home/user/ov-qa`)
- Boshlang‘ich commit: `07148cd` (develop). Yakuniy commit: ushbu faylni qo‘shgan commit (`git log -1 overnight/qa`).
- Sana: 2026-12-20. Hech qanday LLM chaqirilmadi; ishlab turgan Docker stekka so‘rov yuborilmadi
  (faqat o‘qish uchun `docker ps`). Barcha buyruqlar `nice -n 19` bilan.

## 1. Testlar holati 07148cd da (audit)

Barcha raqamlar haqiqiy ishga tushirishdan olingan (taxmin emas).

| # | Buyruq (`services/api` yoki `apps/web` ichida) | Natija | Davomiylik | Turi |
|---|---|---|---|---|
| 1 | `uv run pytest -q -rs -m live -p no:cacheprovider` | **12 passed**, 478 deselected, 0 skipped | 22.7 s | haqiqiy tashqi API: OpenAlex, Crossref, arXiv, Crossref DOI, World Bank; Scopus — kalitsiz `not_configured` (tarmoqqa so‘rov yuborilmaydi) |
| 2 | `uv run pytest -q -rs -m docx_render -p no:cacheprovider` | **2 passed**, 488 deselected | 90.2 s | haqiqiy LibreOffice (`/usr/bin/soffice`): APA va GOST DOCX → PDF |
| 3 | `uv sync --extra docs && uv run pytest -q -rs -m docling -p no:cacheprovider` | **2 passed**, 488 deselected, 2 DeprecationWarning | 66.2 s | haqiqiy Docling (PDF va DOCX). Layout modellari `~/.cache/huggingface` da oldindan bor edi (yuklab olinmadi). So‘ng `uv sync` bilan extra olib tashlandi |
| 4 | `npm ci` | 348 paket, **0 vulnerabilities** (eslint 10 ↔ eslint-plugin-* peer ogohlantirishlari) | 12 s | — |
| 5 | `npm run lint` | **exit 0** | 19 s | — |
| 6 | `npm run typecheck` | **exit 0** | 11 s | — |
| 7 | `npm run build` | **exit 0**, 12 sahifa (11 statik + `/api/[...path]` dinamik) | 21 s | — |
| 8 | `PYTHONPATH=. uv run pytest -q -rs -p no:cacheprovider -p tests.qa_route_coverage --durations=15` (to‘liq backend to‘plami, **bir marta**, oxirida, QA testlari bilan) | **531 passed**, 16 deselected, **0 skipped, 0 failed** | 558 s (yuklama ~14 / 4 vCPU) | real PostgreSQL+pgvector (`econoai_test_qa`); LLM — faqat `tests/fakes.py` FakeProvider; tashqi HTTP — `httpx.MockTransport` fixture’lari |
| 9 | `uv run ruff check . && uv run ruff format --check .` | **All checks passed**, 192 files formatted | — | — |

Izohlar:
- 07148cd dagi to‘plam: 490 test (474 default + 16 deselected: 12 `live`, 2 `docx_render`, 2 `docling`).
  Mening branchimda +57 yangi test (43 kontrakt + 14 mustaqil ekonometrika) → 531 default.
  Demak 07148cd ning 474 ta default testi **hammasi o‘tdi** (regressiya yo‘q).
- Deselected testlar: `pyproject.toml` `addopts = "-m 'not live and not docling and not docx_render'"`; ular CI da alohida
  job’larda ishlaydi (`live-connectors`, `documents`, `reports`). Skipped test yo‘q (CI `grep -q SKIPPED` talabi bajarilgan).
- Eng sekin testlar: `test_qa_independent_econometrics::test_arima_interval_width…` 116.5 s va mavjud
  `test_analysis_tools::test_forecast_trend_series…` 113.7 s — yuqori yuklama ostida (alohida ishga tushirilganda ~25 s).
  ARIMA AIC to‘ri (15 model) har chaqiruvda qayta baholanadi.
- Flakiness: hech bir test yiqilmadi, shuning uchun qayta ishga tushirish kerak bo‘lmadi. Hech qanday test belgilanmadi/o‘tkazib yuborilmadi.
- Playwright e2e va `scripts/demo_scenarios.py` ishga tushirilmadi (taqiqlangan; Tech Lead o‘zi ishga tushirgan).

## 2. Qamrov xaritasi

### 2.1 API endpointlari

Qamrov `tests/qa_route_coverage.py` plagini bilan **ish vaqtida** yozib olindi (matn qidiruvi emas): har bir
OpenAPI operatsiyasining handler’iga qaysi pytest testlari yetib borgani va qaysi HTTP statuslar qaytgani.
smoke/demo/backup_check ustunlari — skript matnidagi yo‘l bo‘yicha (taxminiy, `{id}` yo‘llarda ortiqcha moslashishi mumkin).
Hammasi 56 operatsiya; **har biri kamida bitta mavjud integratsiya testida chaqiriladi** — qamrovsiz endpoint yo‘q.

| Endpoint | Integratsiya/unit testlari (pytest, ish vaqtida yozib olingan) | Kontrakt (yangi) | smoke | demo | backup_check |
|---|---|---|---|---|---|
| `GET /api/health` | test_health | ✓ | ✓ | — | — |
| `GET /api/auth/config` | test_auth | ✓ | — | — | — |
| `POST /api/auth/register` | test_auth | ✓ | — | — | — |
| `POST /api/auth/login` | test_admin, test_analysis_api, test_analysis_assistant, test_auth, test_chat, test_datasets, test_deep_research, test_documents, test_library_api, test_library_review, test_reports_api, test_research_methodology, test_research_recommendations, test_research_topics, test_search_api, test_stale_cache, test_worldbank_import | ✓ | ✓ | ✓ | ✓ |
| `POST /api/auth/logout` | test_auth | ✓ | ✓ | — | — |
| `GET /api/auth/me` | test_admin, test_auth | ✓ | ✓ | — | — |
| `GET /api/chat/conversations` | test_chat | ✓ | ✓ | — | — |
| `POST /api/chat/conversations` | test_chat | ✓ | ✓ | — | — |
| `GET /api/chat/conversations/{conversation_id}` | test_chat | ✓ | ✓ | — | — |
| `PATCH /api/chat/conversations/{conversation_id}` | test_chat | ✓ | ✓ | — | — |
| `DELETE /api/chat/conversations/{conversation_id}` | test_chat | ✓ | ✓ | — | — |
| `POST /api/chat/conversations/{conversation_id}/messages` | test_chat | ✓ | ✓ | — | — |
| `GET /api/search/sources` | test_search_api | ✓ | ✓ | — | — |
| `POST /api/search` | test_search_api | ✓ | ✓ | ✓ | — |
| `POST /api/search/query-builder` | test_search_api | ✓ | — | ✓ | — |
| `GET /api/library` | test_library_api | ✓ | ✓ | ✓ | — |
| `POST /api/library` | test_library_api, test_library_review, test_research_recommendations | ✓ | ✓ | ✓ | — |
| `POST /api/library/doi` | test_library_api, test_reports_api | ✓ | — | — | — |
| `POST /api/library/review` | test_library_review | ✓ | ✓ | — | — |
| `DELETE /api/library/{item_id}` | test_library_api | ✓ | ✓ | ✓ | — |
| `POST /api/documents` | test_documents | ✓ | ✓ | ✓ | ✓ |
| `GET /api/documents` | test_documents | ✓ | ✓ | ✓ | ✓ |
| `GET /api/documents/{document_id}` | test_documents | ✓ | ✓ | ✓ | ✓ |
| `PATCH /api/documents/{document_id}` | test_documents | ✓ | ✓ | ✓ | ✓ |
| `DELETE /api/documents/{document_id}` | test_documents | ✓ | ✓ | ✓ | ✓ |
| `POST /api/documents/ask` | test_documents | ✓ | ✓ | ✓ | — |
| `POST /api/datasets` | test_analysis_api, test_analysis_assistant, test_datasets, test_reports_api, test_research_methodology, test_research_recommendations | ✓ | ✓ | ✓ | ✓ |
| `GET /api/datasets` | test_datasets | ✓ | ✓ | ✓ | ✓ |
| `POST /api/datasets/worldbank` | test_stale_cache, test_worldbank_import | ✓ | — | — | — |
| `GET /api/datasets/{dataset_id}` | test_datasets | ✓ | ✓ | ✓ | ✓ |
| `PATCH /api/datasets/{dataset_id}` | test_datasets | ✓ | ✓ | ✓ | ✓ |
| `DELETE /api/datasets/{dataset_id}` | test_analysis_api, test_datasets | ✓ | ✓ | ✓ | ✓ |
| `GET /api/analysis/tools` | test_analysis_api | ✓ | — | — | — |
| `POST /api/analysis/runs` | test_analysis_api, test_analysis_assistant, test_reports_api, test_research_recommendations | ✓ | ✓ | ✓ | ✓ |
| `GET /api/analysis/runs` | test_analysis_api, test_analysis_assistant | ✓ | ✓ | ✓ | ✓ |
| `GET /api/analysis/runs/{run_id}` | test_analysis_api, test_analysis_assistant | ✓ | ✓ | ✓ | ✓ |
| `DELETE /api/analysis/runs/{run_id}` | test_analysis_api | ✓ | ✓ | ✓ | ✓ |
| `GET /api/analysis/runs/{run_id}/chart.svg` | test_analysis_api | ✓ | — | — | — |
| `POST /api/analysis/ask` | test_analysis_assistant | ✓ | ✓ | ✓ | — |
| `POST /api/analysis/runs/{run_id}/interpret` | test_analysis_assistant | ✓ | — | — | — |
| `POST /api/reports/docx` | test_deep_research, test_library_review, test_reports_api | ✓ | ✓ | ✓ | — |
| `GET /api/research/deep` | test_deep_research | ✓ | ✓ | ✓ | — |
| `POST /api/research/deep` | test_deep_research | ✓ | ✓ | ✓ | — |
| `GET /api/research/deep/{run_id}` | test_deep_research | ✓ | ✓ | ✓ | — |
| `DELETE /api/research/deep/{run_id}` | test_deep_research | ✓ | ✓ | ✓ | — |
| `POST /api/research/topics` | test_research_topics | ✓ | ✓ | ✓ | — |
| `GET /api/research/methods` | test_research_methodology | ✓ | ✓ | ✓ | — |
| `POST /api/research/methodology` | test_research_methodology | ✓ | ✓ | ✓ | — |
| `POST /api/research/hypotheses/test` | test_research_methodology | ✓ | ✓ | ✓ | — |
| `POST /api/research/recommendations` | test_research_recommendations | ✓ | ✓ | ✓ | — |
| `GET /api/system/status` | test_api_system, test_search_api | ✓ | ✓ | — | — |
| `POST /api/system/worker-check` | test_api_system | ✓ | ✓ | — | — |
| `GET /api/jobs/{job_id}` | test_api_system | ✓ | ✓ | — | — |
| `GET /api/system/llm` | test_chat | ✓ | ✓ | — | — |
| `GET /api/admin/users` | test_admin | ✓ | — | — | — |
| `PATCH /api/admin/users/{user_id}` | test_admin | ✓ | — | — | — |


Statuslar bo‘yicha qiziq faktlar (yozib olingan JSON dan): 500 javobi hech qayerda sinalmagan; `POST /api/datasets/worldbank`
faqat MockTransport bilan (endpoint darajasida haqiqiy WDI chaqiruvi yo‘q — live test faqat connector darajasida);
`/api/system/*` va `/api/jobs/{id}` faqat 200/202/404 bilan (401 yo‘q — ular ochiq, quyida 5-bo‘limga qarang).

### 2.2 Tahlil vositalari

| Vosita | Mustaqil (nashr qilingan yoki qo‘lda yozilgan formula) tekshiruv | Boshqa testlar | Brauzer e2e |
|---|---|---|---|
| `describe` | **yangi**: Anscombe (1973) o‘rtacha/dispersiya, qo‘lda std va kvartillar | test_analysis_tools, charts, API, reports | — |
| `correlation` | **yangi**: Anscombe r = 0.816, Pearson t-formula p, Spearman = ranglar Pearsoni (ties) | test_analysis_tools, structure, API | — |
| `ols` | mavjud: NIST Longley koef/SE/R² (golden). **yangi**: NIST F, adj R², AIC/BIC, t/p/CI, DW (numpy qoldiqlar), HC1/HC3 sandwich, robust Wald F | ko‘p | — |
| `panel` | mavjud: Baltagi Grunfeld koef (golden), time effects ↔ statsmodels LSDV. **yangi**: FE/RE SE, Hausman — numpy (within + Swamy–Arora) va Stata chiqishi; klaster sandwich | ko‘p | 03-analysis |
| `forecast` | **yangi**: naive interval formulasi, holdout MAE qo‘lda, ARIMA intervalining z-kvantil bilan masshtablanishi | test_analysis_tools, charts, API, docx | — |
| `unit_root` | mavjud: numpy ADF regressiyasi, MacKinnon kritik qiymatlari (mustaqil) | timeseries, API | 03-analysis |
| `granger` | mavjud: numpy F-test ikkala yo‘nalishda (mustaqil) | timeseries, API | 03-analysis |

### 2.3 Web sahifalar (Playwright, `apps/web/e2e`)

| Sahifa | Funksional e2e | Faqat navigatsiya (02) |
|---|---|---|
| `/login`, `/register` | 01-auth (login/logout; register UI — yo‘q) | ✓ |
| `/` | — | ✓ |
| `/analysis` | 03 (panel FE/RE, ADF, Granger) | ✓ |
| `/research` | 04 (metodlar katalogi), 07 (deep research navbat/o‘chirish) | ✓ |
| `/search` | 05 (haqiqiy API) | ✓ |
| `/chat` | 06 (LLM) | ✓ |
| `/admin` | 08 | ✓ |
| `/documents` | **yo‘q** (PDF/DOCX yuklash, hujjatdan savol) | ✓ |
| `/reports` | **yo‘q** (DOCX yuklab olish) | ✓ |

### 2.4 Eng xavfli bo‘shliqlar
1. `/documents` va `/reports` sahifalari uchun brauzer e2e yo‘q — namoyishdagi DOCX hisobot va PDF yuklash UI orqali
   avtomatik sinalmaydi (backend tomoni smoke/backup_check da bor).
2. Real-LLM SSE oqimlari (topics, recommendations, review, analysis interpret) faqat smoke/demo skriptlarida; pytest
   ularni faqat FakeProvider bilan sinaydi. Tech Lead regressiyasida `recommendations` FAIL bo‘lgan — aynan shu qatlam.
3. Kutilmagan istisno (500) holati hech qayerda sinalmagan: FastAPI matnli `Internal Server Error` qaytaradi, web
   `HTTP 500` ko‘rsatadi (o‘zbekcha emas).
4. 422 validatsiya xatolari inglizcha (5-bo‘lim, devops topilmasi).

## 3. Bajarilgan ishlar (commitlar)

| Commit | Nima | Nega |
|---|---|---|
| `9911f00` | `services/api/tests/contract/` (4 fayl, 43 test) + `tests/qa_route_coverage.py` | Web ↔ API kontrakti va autentifikatsiya matritsasi CI da avtomatik tekshirilsin |
| `7d9b05d` | `scripts/demo_scenarios.py`: AI qadam yiqilganda SSE `error` payload’ini chiqarish | Tech Lead so‘rovi: `recommendations` FAIL da sabab ko‘rinmagan |
| `8703f0c` | `services/api/tests/unit/test_qa_independent_econometrics.py` (14 test) | Ekonometrika natijalarini vositaning o‘z chiqishidan mustaqil manbalar bilan solishtirish |
| (shu commit) | `tests/qa_route_coverage.py` docstring (`PYTHONPATH=.`), ushbu hisobot | — |

### 3.1 Kontrakt testlari (`services/api/tests/contract/`)
- `test_auth_contract.py` (9): OpenAPI sxemasi tirik ilovadan olinadi, shuning uchun **yangi endpoint avtomatik qamraladi**:
  - har bir ochiq bo‘lmagan operatsiya sessiyasiz `401 "Tizimga kiring."` qaytaradi; ochiq ro‘yxat (`PUBLIC`, 9 ta) aniq
    yozilgan va sxema bilan solishtiriladi (yangi ochiq endpoint ataylab qo‘shilishi kerak);
  - noto‘g‘ri cookie → 401; har bir `/api/admin/*` oddiy foydalanuvchiga `403 "Bu amal faqat administrator uchun."`;
    admin boshqa foydalanuvchining ma’lumotlar to‘plamini ko‘rmaydi (404);
  - har bir POST/PATCH/DELETE begona `Origin` bilan `403` (CSRF), sessiya buzilmaydi;
  - `apps/web/src/lib/*.ts` dagi har bir `/api/...` yo‘li va `api.ts` dagi har bir chaqiruv metodi sxemada bor.
  - Mutatsion tekshiruv: `PUBLIC` dan `/api/jobs/{job_id}` olib tashlanganda test kutilganidek yiqildi.
- `test_response_shapes.py` (10): haqiqiy javoblar `api.ts`/`deepResearch.ts` dagi TypeScript interfeyslari bilan
  solishtiriladi (majburiy maydonlar bor, literal union qiymatlari ruxsat etilgan): User, SystemStatus, LlmStatus, JobInfo,
  AdminUserRow, Conversation, ChatMessage, SourceInfo, DatasetInfo/DatasetColumn, **7 ta vositaning har biri** uchun
  AnalysisRun/AnalysisResult/ResultTable (summary qiymatlari va jadval kataklari skalyar — UI shunday chizadi; grafik SVG),
  ResearchMethod/MethodRef, HypothesisTestResult, SavedWork, DOCX `Content-Disposition` (web regexlari bilan),
  DeepRunSummary/DeepRun, DocumentInfo, 422 shakli (`detail[0].msg`). `ToolName` union backend registri bilan aynan teng.
  Tarmoqqa chiqish taqiqlangan (`MockTransport` istalgan so‘rovda xato beradi).
- `test_error_messages.py` (22): 18 ta "topilmadi" javobi aniq o‘zbekcha matn bilan, upload limiti 413
  (`UPLOAD_MAX_MB=1`) datasets va documents uchun, noma’lum vosita, noto‘g‘ri fayl turi, login xatosi `code` bilan.
- `test_ts_types.py` (2): TypeScript o‘quvchisining o‘zi (DB siz).
- `ts_types.py` — yordamchi: faqat `export interface` va literal `export type` ni tushunadi (apps/web fayllari o‘zgartirilmaydi).

### 3.2 Mustaqil ekonometrik tekshiruvlar
Mavjud golden testlar auditi (`tests/unit/test_analysis_golden.py`, `spikes/03_econometrics/test_golden.py`):
**mustaqil** — kutilgan qiymatlar NIST va Baltagi/Stata nashrlaridan, vosita chiqishidan ko‘chirilmagan;
`test_analysis_timeseries.py` ham mustaqil (numpy regressiya, MacKinnon). Bo‘shliqlar: HC1 (standart rejim!) SE,
F/AIC/BIC/DW, panel SE va Hausman, describe/correlation/forecast hech qanday mustaqil manba bilan solishtirilmagan edi.
Ular yangi faylda yopildi (econ jamoasining fayllari o‘zgartirilmadi). Kutilgan qiymatlar manbalari fayl boshida.
Halollik izohi: Stata Grunfeld qiymatlari (FE SE .0118567/.0173545, RE SE 28.89893/.0104927/.0171805, Hausman 2.33,
p 0.3119) bugun tarmoqdan qayta yuklab tekshirilmadi — ular mening bilimimdagi nashr qilingan Stata chiqishi; ammo
xuddi shu fayldagi numpy (within + Swamy–Arora) amalga oshirish ularni 1e-6 aniqlikda takrorlaydi, ya’ni ikki mustaqil yo‘l mos.

### 3.3 `scripts/demo_scenarios.py` (diagnostika, mezonlar o‘zgarmagan)
```diff
+def sse_diag(events) -> str:
+    """Failure details for an SSE step: the `error` event's payload (Uzbek message, code) first, so the
+    400-character cut in step() never hides it, then the event names. Diagnostics only, not a criterion."""
+    kinds = [e for e, _ in events]
+    errors = [d for e, d in events if e == "error"]
+    return (f"error={json.dumps(errors[-1], ensure_ascii=False)} " if errors else "") + f"events={kinds}"
@@ def llm_step
-        step(desc, all(k in kinds for k in expect_kinds) and last[0] == "done", kinds)
+        step(desc, all(k in kinds for k in expect_kinds) and last[0] == "done", sse_diag(events))
@@ scenario_economist
-    step("panel regression computed by linearmodels (plan -> result)", kinds[:3] == ["meta", "plan", "result"], kinds)
+    step("panel regression computed by linearmodels (plan -> result)", kinds[:3] == ["meta", "plan", "result"],
+         sse_diag(events))
```
O‘zgargan narsa faqat `step()` ning uchinchi argumenti (xabar matni); shart ifodalari belgima-belgi bir xil.
O‘z-o‘zini tekshirish (stekka ulanmasdan, `ast` orqali funksiyalarni ajratib): 300 ta `delta` + `error` bo‘lgan oqimda
FAIL xabari `recommendations  (error={"code": "unavailable", "message": "Til modeli hozir mavjud emas."} events=[...`
bilan boshlanadi; `done` bilan tugagan oqim avvalgidek PASS. `python3 -m py_compile` — OK.
(`scripts/` ruff doirasidan tashqarida; u yerdagi 37 ta eski E501/S310 ogohlantirish oldindan bor edi.)

## 4. Ishga tushirilgan testlar — real va mock
- Real: PostgreSQL+pgvector (barcha integratsiya va kontrakt testlari), OpenAlex/Crossref/arXiv/World Bank (12 live),
  LibreOffice (2), Docling (2), NIST/Anscombe/Grunfeld ma’lumotlari (statsmodels bilan keladigan ochiq to‘plamlar).
- Mock/fixture (faqat `tests/` ichida): FakeProvider LLM, `httpx.MockTransport` (connector, Crossref, WDI),
  sintetik CSV/PDF fixture’lar. Real LLM — **ishga tushirilmadi** (taqiq).

## 5. Boshqa jamoalar uchun topilmalar

| # | Jamoa | Fayl:qator | Topilma | Taklif | Ustuvorlik |
|---|---|---|---|---|---|
| F1 | devops | `services/api/app/api/system.py:54-84` | `POST /api/system/worker-check`, `GET /api/jobs/{job_id}`, `GET /api/system/llm` sessiyasiz ochiq va web proxy (`apps/web/src/app/api/[...path]/route.ts`) orqali internetga chiqadi: anonim foydalanuvchi navbatga cheksiz `ping` vazifa qo‘shishi (rate limit yo‘q), ketma-ket id bilan istalgan vazifaning `result`/`error` ini o‘qishi (parse_document: sahifa/chunk soni; deep_research: run id), model va provayder nomlarini ko‘rishi mumkin | `worker-check` → `AdminUser`; `jobs/{id}` → `CurrentUser` (+ faqat o‘z hujjati/run’iga tegishli yoki faqat `ping`); `system/llm` → `CurrentUser`. `HomeDashboard.tsx` anonim holatda status panelini ko‘rsatadi — `/api/health` va qisqartirilgan `/api/system/status` ochiq qolsin. O‘zgarganda `tests/contract/test_auth_contract.py::PUBLIC` dan olib tashlang | P1 |
| F2 | devops | `services/api/app/main.py` (handler yo‘q) | 422 validatsiya xatolari pydantic inglizcha matni bilan (`"Field required"`, `"Value error, Savol kamida…"`); web `errorFrom` `detail[0].msg` ni foydalanuvchiga ko‘rsatadi. 404/405 standart `"Not Found"`/`"Method Not Allowed"`, 500 — matnli `Internal Server Error` | `RequestValidationError` va `StarletteHTTPException` uchun o‘zbekcha handler (maydon nomi + qisqa sabab), 500 uchun JSON `{"detail": "Ichki xato…"}`; kontrakt testi qo‘shiladi | P1 |
| F3 | devops | `/api/docs`, `/api/openapi.json` (`app/main.py:27`) | Proxy orqali ochiq — butun API sxemasi anonimga ko‘rinadi | Production profilida `docs_url=None` yoki faqat admin | P2 |
| F4 | economic-ai | `services/api/app/analysis/regression.py:61` | `model.fit(cov_type=p.robust)` — robust (standart HC1) rejimda statsmodels p-qiymat va CI uchun **normal** taqsimotdan foydalanadi (`use_t` berilmagan). Longley (n=16): GNPDEFL p = 0.8254 (z), t(9) bilan 0.8304. Stata `vce(robust)` va R `coeftest` t(n−k) ishlatadi; jadval ustuni esa `t` deb nomlangan | `model.fit(cov_type=p.robust, use_t=True)`; mening testim (`test_ols_robust_p_values…`) ikkala variantni qabul qiladi, faqat izchillikni talab qiladi | P1 |
| F5 | economic-ai | `services/api/app/analysis/panel.py:71-76` | Klasterli SE `linearmodels` standarti bilan: faktor NT/(NT−K), **G/(G−1) tuzatishsiz**. Grunfeld (G=10): FE value SE 0.014414 (Stata uslubida 0.015156, ~5% katta). O‘zbekiston 14 hududi uchun ham kam klaster | `fit(cov_type="clustered", cluster_entity=True, group_debias=True)` (linearmodels API — sinalmagan) va G < 30 bo‘lsa izoh; mening testim faktor [1, Stata faktori] oralig‘ida bo‘lishini tekshiradi, shuning uchun tuzatish testni buzmaydi | P1 |
| F6 | economic-ai | `regression.py`, `forecast.py` | Diagnostikalar: geteroskedastiklik testi (Breusch–Pagan/White) yo‘q — faqat robust SE; qoldiq normalligi (Jarque–Bera) yo‘q; avtokorrelyatsiya faqat DW (Breusch–Godfrey/Ljung–Box yo‘q); prognoz aniqligi faqat MAE (RMSE/MAPE yo‘q), prognoz qoldiq diagnostikasi yo‘q. Robust rejimdagi `f_statistic` — robust Wald F (to‘g‘ri, lekin UI/izohda ko‘rsatilmagan) | Mavjud bo‘lmaganlarni UI da nom sifatida ko‘rsatmaslik; qo‘shilsa — statsmodels funksiyalari + test | P2 |
| F7 | research | `services/api/app/api/reports.py:22-23` (`filename_for`) | `[^\w\- ]` o‘zbekcha `‘`/`ʻ` ni olib tashlaydi: "o‘zbekcha" → "ozbekcha" fayl nomida | Regexga `‘ʻ’` ni qo‘shish (`filename*` UTF-8 ga ruxsat beradi; ASCII `filename=` da baribir tushib qoladi) | P2 |
| F8 | frontend | `apps/web/e2e/` | `/documents` (yuklash → holat → savol) va `/reports` (DOCX yuklab olish) uchun funksional e2e yo‘q; `/register` UI ham | Ikkita spec (LLM shart emas: yuklash/holat va DOCX fayl nomi/hajmi) | P1 |

## 6. Bajarilmagan / ochiq muammolar
- Real LLM, Playwright va demo skripti ishga tushirilmadi (taqiq bo‘yicha). SSE oqimlarining real model bilan kontrakti sinalmagan.
- 500 (kutilmagan istisno) va yuklama/parallel so‘rovlar testlari yozilmadi.
- `POST /api/datasets/worldbank` endpoint darajasida haqiqiy WDI bilan sinalmagan (data jamoasi doirasi).
- ARIMA/ETS nuqtaviy prognozlari mustaqil manba bilan solishtirilmadi (faqat interval masshtabi va naive formulasi).
- Kontrakt testlari `apps/web/src/lib` ni o‘qiydi: backend Docker image ichida ishga tushirilsa (apps/web yo‘q) yiqiladi;
  CI `backend` job’ida butun repo checkout qilinadi, shuning uchun muammo yo‘q.

## 7. Ertangi backlog

| ID | Vazifa | Ustuvorlik | Taxmin (soat) | Qabul mezoni |
|---|---|---|---|---|
| QA-1 | F1: system/jobs endpointlarini himoyalash (devops) va `PUBLIC` ni qisqartirish | P1 | 1.5 | `test_auth_contract` yangilangan `PUBLIC` bilan yashil; anonim `POST /api/system/worker-check` → 401 |
| QA-2 | F2: o‘zbekcha 422/404/405/500 handler + kontrakt testi | P1 | 2 | Har bir xato javobi `detail` string, o‘zbekcha; web’da inglizcha matn yo‘q |
| QA-3 | F4/F5: `use_t=True` va `group_debias=True` (econ), metodologik izoh | P1 | 1.5 | Mustaqil testlar yashil; golden testlar yashil; Grunfeld klaster SE Stata bilan 1e-4 |
| QA-4 | F8: `/documents` va `/reports` e2e (LLM siz) | P1 | 3 | CI e2e job’ida 2 yangi spec yashil |
| QA-5 | Real-LLM SSE kontrakti: `--expect-llm` smoke’da har bir `error` hodisasi `code`+`message` bilan; demo FAIL sababini tahlil | P0 (namoyish) | 2 | 3 marta takroriy demo PASS yoki sabab hujjatlangan |
| QA-6 | 500 holati: majburiy istisno bilan test (dependency override) — JSON o‘zbekcha javob | P2 | 1 | Test yashil |
| QA-7 | ARIMA testlarini tezlashtirish (qisqaroq qator) yoki `forecast` AIC to‘rini keshlash | P2 | 1 | Ikkala sekin test < 30 s yuklama ostida |
| QA-8 | F6: diagnostika testlari (BP, JB, Ljung–Box) — qo‘shilsa mustaqil formulalar bilan | P2 | 4 | Har bir yangi diagnostika uchun nashr/formula testi |
| QA-9 | `qa_route_coverage` ni CI artefakti sifatida (ixtiyoriy) chiqarish | P2 | 0.5 | CI’da `routes.json` artefakti |

## 8. Tech Lead tekshirishi kerak
1. Real LLM bilan: `recommendations` FAIL sababini yangi diagnostika bilan qayta ko‘rish (demo skripti endi `error` payload’ini chiqaradi).
2. Brauzerda: anonim bosh sahifadagi status paneli — F1 o‘zgarsa nima ko‘rinishi.
3. Brauzerda: 422 xatolari foydalanuvchiga inglizcha ko‘rinadimi (masalan, deep research’da 10 belgidan qisqa savol — web oldindan tekshirmasa).
4. Kontrakt testlari boshqa jamoalarning branchlari merge qilingach qayta ishga tushirilsin
   (`uv run pytest -q tests/contract tests/unit/test_qa_independent_econometrics.py`): yangi endpoint qo‘shilgan bo‘lsa auth matritsasi
   uni avtomatik tekshiradi; `api.ts` interfeysi o‘zgargan bo‘lsa shakl testlari farqni ko‘rsatadi.
