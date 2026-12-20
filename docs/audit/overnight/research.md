# Overnight sprint — Team A: Scientific Research AI (hisobot)

Branch: `overnight/research` · worktree `/home/user/ov-research` · test DB `econoai_test_research`.

## 1. Commitlar

- Boshlang‘ich commit: `07148cd` (develop).
- Yakuniy commit: ushbu hisobot commiti (hisobotdan oldingi kod commiti `f5ccaaf`).

| Commit | Qisqacha |
|---|---|
| `35a3418` | Iqtibos tekshiruvi: sarlavha ostidagi xatboshi, ro‘yxat bandlari, muallif-yil iqtiboslari |
| `8641f1d` | Deep Research: yetim (orphan) runlar, o‘chirilgan run darhol to‘xtaydi, sozlash xatosi run’ni yopadi |
| `457b5b1` | Hujjat Q&A: `[1, 2]`/`[1–3]` markerlari, soxta markerlar va raqamlar tekshiruvi |
| `223b51d` | DOCX: ADF (`unit_root`) va Granger uchun ham statsmodels iqtibosi |
| `d44dd1b` | Metodologiya LLM chaqiruvi mijoz uzilganda bekor qilinadi; LLM read-timeout uchun aniq o‘zbekcha xabar |
| `8382ea3` | DOI: qat’iyroq normallashtirish, `Work.doi` har qanday manbadan normallashadi |
| `b056099` | Qidiruv: kesh xatosi = kesh yo‘q; bitta buzilgan manba butun qidiruvni yiqitmaydi |
| `320f2ae` | DOCX: chuqur tadqiqot bo‘limida uni yozgan model ko‘rsatiladi |
| `f5ccaaf` | DOCX: ADF/Granger va yangi diagnostika kalitlari uchun o‘zbekcha yorliqlar (Tech Lead topshirig‘i) |

## 2. Audit

### 2.1. Ishlaydigan qismlar (dalil bilan)

- **Deep Research** (`app/research/deep/`, ADR-016): plan → search → write → synthesize → check ⇄ revise
  (≤2 raund) → assemble. Har bir qism `check_part` bilan deterministik tekshiriladi (markerlar, manbasiz
  xatboshi, raqamlar manba annotatsiyasida bormi). Ish worker’da (`jobs`, `deep_research` handler,
  `max_attempts=1`); LangSmith tracing majburan o‘chiq. Testlar: `tests/unit/test_deep_research_graph.py`
  (FakeProvider), `tests/integration/test_deep_research.py` (haqiqiy Postgres, OpenAlex MockTransport).
- **Progress — SSE emas, polling.** Frontend `GET /api/research/deep/{id}` ni har 3 s so‘raydi
  (`apps/web/src/components/research/DeepResearchTab.tsx:20,109`); backend har tugundan keyin
  `research_runs.progress` ni yozadi (`runs.py` `_set`, `graph.py` `progress_of`).
- **Backend↔frontend shartnomasi** (`apps/web/src/lib/deepResearch.ts`): `DeepProgress`, `DeepPart`,
  `DeepSearch` (`{...sub_question, ...found}`), `DeepCheck`, `DeepRun` maydonlari `progress_of`,
  `assemble_result`, `runs.detail` bilan mos. **Nomuvofiqlik topilmadi.**
- **Worker qayta ishga tushsa:** `requeue_stale` (600 s) ishni qayta navbatga qo‘yadi, `run_job` run’ni
  noldan qayta boshlaydi; LLM chaqiruvlari orasida heartbeat `jobs.locked_at` ni yangilaydi.
- **Akademik qidiruv** (`app/connectors/`): OpenAlex, Crossref, arXiv, Semantic Scholar (kalitsiz →
  `not_configured`), Scopus (kalitsiz `not_configured`, kalit bilan ham qidiruv "amalga oshirilmagan" —
  namuna natija qaytarmaydi, ADR-006). DOI, so‘ng sarlavha+yil bo‘yicha dedup, manbalar aralashtirilmaydi
  (`merge_pages`), Postgres kesh + stale-if-error, `Provenance(source, retrieved_at, cached, is_sample)`.
- **Bibliografiya** (`app/references/styles.py`): APA 7 va GOST R 7.0.100-2018, Crossref boyitish, kesh.
- **Metodologiya / gipoteza testi** (`app/research/methodology.py`): LLM faqat usul id, savol va
  gipoteza tuzilmasini tanlaydi; H0/H1 matni kod bilan (`h0_h1`), test haqiqiy vosita (`runs.execute`)
  bilan, hukm (`verdict`) koeffitsiyent ishorasi va p-qiymatdan deterministik. Katalogda `tool=None`
  usullar (kointegratsiya, DiD) `available: false` — hisoblangandek ko‘rsatilmaydi (`methods_kb.py`).
- **DOCX** (`app/reports/`): titul, bo‘limlar, jadvallar, grafiklar, AI sharhi (raqamlar tekshiruvi
  bilan), adabiyotlar sharhi va chuqur tadqiqot bo‘limlari (tekshiruv saqlangan matndan **qayta**
  hisoblanadi), adabiyotlar ro‘yxati (APA/GOST), dasturiy ta’minot iqtiboslari.

### 2.2. Topilgan nuqsonlar (asl kodda, `07148cd`)

| # | Muammo | Joy | Ta’sir |
|---|---|---|---|
| A1 | `check_review` `#` bilan boshlanuvchi butun blokni tekshiruvdan chiqarardi. Mavzu yordamchisi promptining o‘zi «## 1. Mavzu» sarlavhasidan keyin **bo‘sh qatorsiz** xatboshi yozishni talab qiladi → mavzu xatboshilari manbaga bog‘langanmi, **hech qachon tekshirilmagan**. Tavsiyalarda ham shunday. | `app/references/review.py:138`, `app/research/topics.py:51`, `app/research/recommendations.py:166` | Qoida 11 buzilishi "tekshirildi" deb ko‘rsatilardi |
| A2 | Ro‘yxat bandlari bitta xatboshi hisoblanardi: bitta band iqtibosli bo‘lsa, boshqa uzun manbasiz bandlar o‘tib ketardi. | `review.py:136-139` | Manbasiz da’volar |
| A3 | Muallif-yil ko‘rinishidagi soxta iqtiboslar («(Smith, 2019)», «Smith (2019)») umuman aniqlanmasdi (faqat `[n]` tekshirilardi). | `review.py` `check_review` | Soxta iqtibos "tasdiqlangan" bo‘lib qolishi mumkin edi |
| A4 | Deep Research: `build_runtime`/`build_connectors` `try` dan tashqarida → sozlash xatosida job `failed`, run esa abadiy `queued`; job run’ga tegmay tugasa ham shunday. Bunday run sahifada cheksiz polling qilinadi va `MAX_ACTIVE_PER_USER=2` limitini egallaydi (foydalanuvchi yangi tadqiqot boshlay olmaydi). | `app/research/deep/runs.py:179-187` | Foydalanuvchi bloklanadi |
| A5 | Ishlayotgan run o‘chirilsa, u faqat **tugun** oxirida to‘xtardi (write tugunida bir nechta LLM chaqiruvi — CPU’da daqiqalar). | `runs.py:146` (`_heartbeat`) | Bekor qilish sekin, model band |
| A6 | Hujjat Q&A: `_CITE = \[(\d{1,2})\]` faqat yakka markerni tanirdi — «[1, 2]» bilan javob "iqtibossiz" deb chiqardi; mavjud bo‘lmagan parchaga marker («[7]» 5 tadan) jim e’tiborsiz qolardi; javobdagi raqamlar parchalar bilan solishtirilmasdi. | `app/documents/qa.py:34` | Iqtibos/raqam nazorati zaif |
| A7 | DOCX: statsmodels iqtibosi faqat `ols`/`forecast` uchun; `unit_root` (adfuller) va `granger` ham statsmodels. | `app/reports/service.py:175` | Dasturiy ta’minot iqtibosi to‘liq emas |
| A8 | `normalize_doi` "10." bilan boshlangan har narsani DOI deb qabul qilardi; «DOI: 10…», `www.doi.org`, `%2F`, oxiridagi nuqta tushunilmasdi. `Work.doi` mijozdan (POST /api/library) normallashtirilmay kelardi → bir DOI ikki xil kalit bilan saqlanishi, Crossref’ga URL so‘rov ketishi mumkin edi. | `app/connectors/types.py:70-78`, `app/references/service.py:45` | Dublikatlar, boyitish xatosi |
| A9 | `run_search` faqat `TimeoutError` ni ushlardi: kesh bazasi xatosi yoki parser bug’i `asyncio.gather` orqali butun qidiruvni va deep research run’ni yiqitardi. | `app/connectors/service.py:132,138` | Bitta manba hammasini to‘xtatadi |
| A10 | (Tech Lead real-LLM topilmasi) `POST /api/research/methodology` streaming emas; mijoz (web proxy 300 s) uzilganda LLM generatsiyasi davom etardi → Ollama band → keyingi so‘rov (recommendations) 120 s read-timeout → noto‘g‘ri xabar «ulanib bo‘lmadi». | `app/api/research.py:72-78`; xato xaritasi `app/llm/http.py:60` (ReadTimeout → `unreachable`) | Namoyishda zanjirli FAIL |
| A12 | (Tech Lead topshirig‘i, PR #18 dan beri) DOCX `unit_root`/`granger` natijalarida xom kalitlar chiqardi: vosita nomi, `adf`/`granger`/`stationarity` jadvallari, `crit_5`, `df_num`, `significant_lags`, panel `preferred_model`. | `app/reports/labels.py` | Hisobotda inglizcha kalitlar |
| A11 | Metodologiya va mavzu kalit so‘z bosqichida LLM oqimi birinchi tokendan keyin uzilsa (`LLMError`), xato ushlanmasdi (500 / SSE oqimi buzilardi). | `methodology.py:257`, `topics.py:243` | Ichki xato |

### 2.3. Kuzatilgan, lekin tuzatilmagan (izoh bilan)

- **Gipoteza testi** yo‘naltirilgan H1 (β > 0) uchun ikki tomonlama p < α va ishora mosligini talab qiladi —
  bu α/2 darajadagi bir tomonlama testga teng, ya’ni **konservativ, lekin to‘g‘ri** (xato tasdiq bermaydi).
  Matnda «(ikki tomonlama)» deb ochiq yozilgan (`methodology.py:357`). `not_significant` yorlig‘i
  «Tasdiqlanmadi: ta’sir statistik ahamiyatsiz» — metodologik jihatdan «H0 rad etilmadi» aniqroq (P2).
  Hausman izohida chegara `0.05` matnda qattiq yozilgan, kodda `HAUSMAN_ALPHA` (`methodology.py:325`) — P2.
- Kutubxonaga mijoz istalgan DOI’siz `Work` (sarlavha, annotatsiya, provenance) yuborishi mumkin; bu
  foydalanuvchining o‘z kutubxonasi, lekin `meta_provenance.basis = "search_result"` tasdiqlanmagan (P2).
- SIAT namuna ma’lumotlari (CC BY 4.0) DOCX’da faqat fayl nomi bilan ko‘rsatiladi, adabiyotlar ro‘yxatida
  SIAT manbasi yo‘q (`reports/service.py` faqat `worldbank` uchun iqtibos qo‘shadi) — P1 backlog.
- Mavzular bosqichida kalit so‘z LLM chaqiruvi (`topics.build_search_text`) SSE ichida keep-alive pingsiz
  kutiladi; CPU’da uzoq bo‘lsa proxy body-timeout’iga tushishi mumkin (sinalmagan) — P1.

## 3. Bajarilgan ishlar

1. **A1–A3 (`35a3418`).** `review.citation_units`: Markdown sarlavha qatorlari olib tashlanadi, qolgan
   matn tekshiriladi; har bir ro‘yxat bandi alohida birlik. `recommendations.units` da sarlavha alohida
   birlik. `review.author_year_citations`: «(Familiya, YYYY)», «(A & B, YYYY; C et al., YYYY)»,
   «Familiya (YYYY)», «… va boshqalar (YYYY)» — berilgan manbalarning **muallif familiyasi + yili** bilan
   mos kelmasa, `invalid_markers` ga qo‘shiladi (literature review, topics, deep research qismlari, DOCX
   qayta tekshiruvi). Deep research’da shu qismga berilmagan manba ham noto‘g‘ri; revise promptida
   soxta iqtibos nomi bilan ko‘rsatiladi. `invalid_markers` ga qo‘shilgani uchun UI va DOCX o‘zgarishsiz
   ko‘rsatadi.
2. **A4–A5 (`8641f1d`).** `runs.reconcile_orphans`: job’i `queued/running` bo‘lmagan `queued/running`
   run’lar `failed` (o‘zbekcha xabar) — create, list, detail’da. Stale qayta navbatga qo‘yilgan job
   (worker qulashi) run’ni faol qoldiradi. Runtime/connector qurish `try` ichiga ko‘chirildi. Heartbeat
   (har LLM chaqiruvi/qidiruvdan keyin) run mavjudligini tekshiradi → o‘chirilgan run keyingi LLM
   chaqiruvidan oldin to‘xtaydi.
3. **A6 (`457b5b1`).** `qa.answer_check`: `[1, 2]`, `[1–3]` tushuniladi; `done` hodisasiga qo‘shimcha
   `invalid_markers` va `numbers` (parchalar + savol bilan `check_numbers`, qoida 10). `cited`/`uncited`
   ma’nosi o‘zgarmagan — joriy UI buzilmaydi.
4. **A7 (`223b51d`).** `STATSMODELS_TOOLS = {ols, forecast, unit_root, granger}`.
5. **A10–A11 (`d44dd1b`).** `api/research.cancel_on_disconnect`: metodologiya LLM ishi task sifatida
   kutiladi va har 1 s `request.is_disconnected()` tekshiriladi; uzilsa task bekor qilinadi (provayder
   HTTP oqimi yopiladi), javob 499. Read-timeout (`LLMError.detail == "ReadTimeout"`) uchun alohida
   kod `llm_timeout` va xabar «…til modeli N soniya ichida javob bermadi. Model band (boshqa so‘rovni
   bajaryapti) yoki juda sekin…» — topics/recommendations SSE, topics kalit so‘z bosqichi, metodologiya
   (504), deep research. Birinchi tokendan keyingi uzilish: metodologiya 502, topics `llm_interrupted`.
   **Metodologiyani streaming qilish** API shartnomasini o‘zgartiradi (frontend `MethodologyTab` JSON
   kutadi) — backlog’ga o‘tkazildi (R-1).
6. **A8 (`8382ea3`).** `normalize_doi`: `10.<raqamlar>/<bo‘shliqsiz suffiks>`, prefikslar, URL-kodlash,
   oxirgi tinish belgisi; `Work.doi` validator.
7. **A9 (`b056099`).** Kesh o‘qish/yozish xatosi log + miss; kutilmagan manba xatosi shu manba uchun
   `status="error"`.
8. **`320f2ae`.** DOCX chuqur tadqiqot bo‘limida «Model: provider / model (lokal|bulut)».
9. **A12 (`f5ccaaf`).** `labels.py` ga `apps/web/src/i18n/uz.ts` dagi matnlar ko‘chirildi (TOOLS: `unit_root`
   «Statsionarlik testi (ADF)» — uz.ts bilan bir xil bo‘lishi uchun, Tech Lead taklif qilgan «Birlik ildiz
   testi (ADF)» emas; `granger` «Granger sababiyat testi»; ADF/Granger jadval, ustun, summary kalitlari;
   `preferred_model`; parametrlar `trend`, `max_lag`, `differences`). economic-ai uchun oldindan:
   `diagnostics` «Model diagnostikasi», `vif` «Multikollinearlik (VIF)», ustunlar `test`, `vif`, `rmse`,
   `mape_pct` «MAPE, %», summary `condition_number` «Shart soni (standartlashtirilgan)».
   Yangi test `tests/unit/test_report_labels.py`: registrdagi har bir vosita va har bir vosita natijasidagi
   jadval/ustun/summary kaliti uchun yorliq bor (vositalar haqiqiy hisob bilan sintetik panelda ishga
   tushiriladi). Test `overnight/economic-ai` kodiga qarshi ham ishga tushirildi (scratch nusxada): 8 passed.

O‘zgartirilgan fayllar: `services/api/app/references/review.py`, `app/research/{recommendations,topics,
methodology,streaming}.py`, `app/research/deep/{checks,graph,runs}.py`, `app/api/{research,deep_research}.py`,
`app/documents/qa.py`, `app/reports/{service,spec,docx_builder}.py`, `app/connectors/{types,service}.py`;
testlar: `tests/unit/{test_review_check,test_deep_research_graph,test_documents_qa,test_connectors}.py`,
yangi `tests/unit/test_research_llm_errors.py`, `tests/integration/{test_deep_research,test_documents,
test_reports_api,test_library_api}.py`. Yangi dependency, migratsiya yo‘q.

## 4. Ishga tushirilgan testlar (aniq buyruqlar va natijalar)

Barcha buyruqlar `services/api` da, `nice -n 19`, `TEST_DATABASE_URL=…/econoai_test_research`,
`NO_PROXY=127.0.0.1,localhost`. LLM — faqat `tests/fakes.FakeProvider` (real LLM chaqirilmadi).

| Buyruq | Natija | Turi |
|---|---|---|
| Boshlang‘ich: `pytest -q tests/unit/test_review_check.py tests/unit/test_documents_qa.py tests/unit/test_deep_research_graph.py tests/unit/test_research_topics.py tests/unit/test_references.py tests/unit/test_connectors.py` | 84 passed | unit, fixture |
| Boshlang‘ich: `pytest -q tests/integration/test_deep_research.py` | 11 passed | haqiqiy Postgres, MockTransport, FakeProvider |
| Yangi testlarning asl kodda yiqilishi tekshirildi: deep research lifecycle (3 test), library DOI URL (1 test) | asl kodda FAILED, yangi kodda passed | |
| `pytest -q tests/unit/test_research_llm_errors.py` | 8 passed | FakeProvider |
| `pytest -q tests/integration/test_deep_research.py` (yakuniy) | 14 passed | haqiqiy Postgres |
| `pytest -q tests/integration/test_reports_api.py` | 5 passed (320 s, mashina yuklangan) | haqiqiy Postgres |
| `pytest -q tests/integration/test_library_api.py tests/integration/test_search_api.py tests/integration/test_search_cache.py tests/integration/test_stale_cache.py` | 24 passed | haqiqiy Postgres |
| `pytest -q -m live tests/live/test_connectors_live.py tests/live/test_references_live.py` | 10 passed, 1 skipped | **haqiqiy** OpenAlex/Crossref/arXiv API. Skip — xizmat tomonidagi `rate_limited/unavailable` (2-parametr, ehtimol Crossref; aniq sababi chiqishda yozilmagan) |
| `pytest -q -m docx_render` | 2 passed, 512 deselected | haqiqiy LibreOffice (`/usr/bin/soffice`) |
| `ruff check . && ruff format --check .` | All checks passed; 184 files formatted | |
| To‘liq backend suite `pytest -q` (bir marta, `320f2ae` da) | **498 passed, 16 deselected** (480 s) | haqiqiy Postgres; deselected = live/docling/docx_render markerlari |
| `f5ccaaf` dan keyin: `pytest -q tests/unit/test_report_labels.py` | 8 passed (asl `labels.py` bilan 4 failed — tekshirildi) | haqiqiy hisob, sintetik ma’lumot |
| `f5ccaaf` dan keyin: `pytest -q tests/unit/test_docx_builder.py tests/unit/test_report_labels.py` | 22 passed, 2 deselected | |

## 5. Boshqa jamoalar uchun topilmalar

- **devops — `app/llm/http.py:60`**: `httpx.ReadTimeout` `ConnectError` bilan birga `kind="unreachable"`
  ga xaritalanadi. Taklif: alohida `ErrorKind` `"timeout"` (va `ERROR_KIND_UZ["timeout"] = "model javob
  bermadi (band yoki sekin)"`). Hozir research qatlami `detail == "ReadTimeout"` bo‘yicha aniqlaydi
  (`app/research/streaming.py` `READ_TIMEOUT_DETAIL`) — devops o‘zgartirsa, shu konstantani yangilash kerak.
- **devops — `app/core/config.py` `llm_read_timeout_seconds=120`**: CPU’da bitta so‘rov navbatda kutsa
  (Ollama bir vaqtda bitta so‘rov), 120 s yetmaydi. Taklif: `.env` orqali namoyish noutbukida oshirish
  (masalan 600) yoki Ollama `OLLAMA_NUM_PARALLEL`/navbat holatini hisobga olish; o‘lchov bilan.
- **frontend — `apps/web` web proxy**: Node fetch `headersTimeout` 300 s; metodologiya JSON javobi
  shundan uzoq bo‘lsa 502. Backend endi uzilishda LLM’ni to‘xtatadi, lekin foydalanuvchi baribir 502
  ko‘radi. Taklif: metodologiya uchun proxy timeout’ini oshirish yoki R-1 (streaming) bilan birga ishlash.
  Yangi status kodlari: metodologiya `504` (LLM read-timeout, `detail` o‘zbekcha), `502` (oqim uzildi).
  SSE xatolarida yangi `code: "llm_timeout"` — UI `message` ni ko‘rsatadi, o‘zgartirish shart emas.
- **frontend — `DocumentsApp.tsx:196`**: Q&A `done` hodisasida endi `invalid_markers` va
  `numbers.unverified` bor; ko‘rsatish tavsiya etiladi (literature review kabi ogohlantirish, matnlar
  `uz.ts` da).
- **frontend — `deepParts.tsx`/`CitedText`**: `invalid_markers` endi muallif-yil satrlarini ham
  o‘z ichiga olishi mumkin («(Smith, 2019)»); ro‘yxatda ko‘rinadi, lekin matn ichida faqat `[n]`
  belgilansa, bular sariq bilan ajratilmaydi.
- **economic-ai — `app/analysis/`**: agar analysis assistant / interpret endpointlarida ham streaming
  bo‘lmagan uzun LLM chaqiruvi bo‘lsa, `app/api/research.py` dagi `cancel_on_disconnect` naqshini qo‘llash
  mumkin (men tekshirmadim — sinalmagan).

## 6. Bajarilmagan / ochiq muammolar

- Metodologiya streaming emas (R-1) — mijoz 300 s dan keyin baribir 502 oladi; endi faqat LLM ishi
  bekor qilinadi.
- `cancel_on_disconnect` faqat FakeProvider va soxta `Request` bilan sinaldi; uvicorn + haqiqiy Ollama’da
  uzilish aniqlanishi va Ollama generatsiyasi to‘xtashi **sinalmagan**.
- Muallif-yil detektori evristik: sarlavha so‘zlari bilan boshlanuvchi «Osiyo (2010)» kabi holatlar
  noto‘g‘ri ijobiy bo‘lishi mumkin; o‘zbekcha tarjima qilingan tashkilot nomi («Jahon banki» manbasi
  «World Bank» bo‘lsa) ham belgilanadi. Real LLM matnlarida noto‘g‘ri ijobiy ulushi o‘lchanmagan.
- Ro‘yxat bandlari va sarlavha ostidagi xatboshi endi qat’iy tekshiriladi — real LLM bilan deep research
  `revise` raundlari va `ok:false` qismlar soni oshishi mumkin (o‘lchanmagan).

## 7. Backlog (ertangi kun)

| ID | Vazifa | Ustuvorlik | Taxmin (soat) | Qabul mezoni |
|---|---|---|---|---|
| R-1 | Metodologiyani SSE (`stage`, `done {body}`/`error`) ga o‘tkazish + frontend `MethodologyTab` | P1 | 4 | CPU’da 300 s+ so‘rov 502 bermaydi; FakeProvider testi; e2e yashil |
| R-2 | Real LLM bilan muallif-yil detektori va yangi birlik qoidasi ta’sirini o‘lchash (10 ta deep research / topics) | P0 | 2 | Noto‘g‘ri ijobiy ≤ 1 ta; `ok:false` ulushi hisobotda |
| R-3 | `ErrorKind="timeout"` (devops bilan) va research’dagi `READ_TIMEOUT_DETAIL` ni kind’ga almashtirish | P1 | 1 | Unit testlar, xabarlar o‘zgarmaydi |
| R-4 | Topics kalit so‘z bosqichiga SSE keep-alive (relay) qo‘shish | P1 | 1 | 15 s da ping; test |
| R-5 | SIAT ma’lumotlari uchun DOCX iqtibosi (CC BY 4.0 attribution) | P1 | 2 | SIAT dataset’li hisobotda manba ro‘yxatda; test |
| R-6 | Hujjat Q&A UI: `invalid_markers`, `numbers.unverified` ogohlantirishi (frontend) | P1 | 1.5 | UI ko‘rsatadi; e2e |
| R-7 | Gipoteza yorliqlari: «H0 rad etilmadi», Hausman chegarasi `HAUSMAN_ALPHA` dan | P2 | 0.5 | Unit test; UI matnlari |
| R-8 | SciPy/pandas iqtibosi (describe, correlation, panel Hausman p) — DOI tekshirib | P2 | 1 | Crossref’da DOI tasdiqlangan; test |
| R-9 | Mijozdan kelgan DOI’siz `Work` uchun provenance belgisi («foydalanuvchi kiritgan») | P2 | 1.5 | `meta_provenance.basis="client"`; test |
| R-11 | DOCX parametr qiymatlari: `trend: c/ct` ni «konstanta / konstanta va trend» ga o‘girish | P2 | 0.5 | Unit test |
| R-10 | Gipoteza matni va `expected_sign` mosligini deterministik tekshirish («salbiy» lekin «+») | P2 | 1 | Nomuvofiqlik `dropped` ga yoziladi; test |

## 8. Tech Lead tekshirishi kerak

1. **Real LLM, CPU:** metodologiya so‘rovini yuborib, 30–60 s dan keyin mijozni uzish (curl Ctrl+C yoki
   proxy timeout) → `docker logs` da `research.methodology: client disconnected` va Ollama logida
   `/api/chat` shu zahoti tugagani; keyingi recommendations so‘rovi navbatda qolmasligi.
2. Ollama band paytida recommendations/topics: SSE `error` `code: "llm_timeout"` va xabar «…soniya ichida
   javob bermadi. Model band…» UI da ko‘rinishi.
3. `python3 scripts/demo_scenarios.py --repeat 3 --expect-llm --deep` — topics va deep research `check.ok`
   ulushi avvalgidan keskin tushmaganini (yangi qat’iy tekshiruv); tushsa, `paragraphs_without_citation`
   va `invalid_markers` mazmunini ko‘rib chiqish (R-2).
4. Brauzerda: Deep Research run’ni ishlayotgan paytda o‘chirish — 1 LLM chaqiruvi ichida to‘xtashi;
   worker’ni ishlayotgan run bilan qayta ishga tushirish — run 600 s dan keyin qayta boshlanishi
   (`requeue_stale`), abadiy `running` da qolmasligi.
5. Hujjat Q&A real model bilan: `[1, 2]` uslubidagi javob `uncited` deb belgilanmasligi.
