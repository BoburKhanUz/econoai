# Overnight sprint — Team D (Frontend va UX) hisoboti

Branch: `overnight/frontend` · worktree `/home/user/ov-frontend` · faqat `apps/web/**` va shu hisobot o‘zgartirildi.

## 1. Commitlar

- Boshlang‘ich commit: `07148cd` (`develop`).
- Yakuniy commit: shu hisobot commiti (branch boshi; oxirgi kod commiti `dd6fc0b`).

| SHA | Nima |
|---|---|
| `9966180` | SSE oqimi yakuniy hodisasiz tugasa — `stream_cut` xatosi (barcha AI oqimlari) |
| `5536ee6` | Seans tugasa `/login?next=...` ga yo‘naltirish; backend xatolari o‘zbekcha (HTTP fallback, 422, proxy) |
| `a6e8751` | Tizim holati panelida o‘zbekcha izohlar |
| `f8d0a3d` | Sahifalar tashlab yuborgan backend maydonlari (qidiruv, tahlil, hujjatlar) |
| `835e9a8` | `src/lib` uchun unit testlar (`node:test`, yangi dependency yo‘q) |
| `3afe30b` | `09-session` e2e spec (ishga tushirilmagan) |
| `de25b14` | Grafik yuklanmasa — buzilgan rasm o‘rniga o‘zbekcha izoh |
| `dd6fc0b` | Proxy: 300 s kutish vaqti tugashini «backend bilan aloqa yo‘q» dan ajratish (504) |

## 2. Audit

Usul: har bir sahifa komponenti `services/api/app/api/*.py` va javob serializerlari (`document_out`, `run_out`,
`dataset_out`, `saved_out`, `runs.detail`, `SourceSummary`, SSE generatorlari) bilan statik solishtirildi;
`npm run build` bilan tekshirildi. Ishlab turgan stekdan faqat autentifikatsiyasiz o‘qish so‘rovlari qilindi
(`/api/auth/config` → `registration_open: false`, `/api/auth/me` → 401 `{"detail":"Tizimga kiring."}`,
`/research` → 200). Ro‘yxatdan o‘tish yopiq, shuning uchun foydalanuvchi bilan sahifalar brauzerda ko‘rilmadi —
**brauzer/390px tekshiruvi bu kecha sinalmagan**. Hech qanday AI so‘rovi yuborilmadi.

### Sahifalar bo‘yicha holat

| Sahifa | Backend bilan bog‘langan | Topilgan muammo (base `07148cd`) | Holat |
|---|---|---|---|
| `/` bosh sahifa | `/api/health`, `/api/system/status`, `/api/system/llm`, worker-check | inglizcha texnik `detail` («no heartbeat yet», istisno nomi) foydalanuvchiga chiqadi — `StatusPanel.tsx:14-22`; `status.connectors` maydoni ishlatilmaydi | tuzatildi (izoh); connectors — backlog |
| `/login`, `/register` | `/api/auth/*` | kirgandan keyin har doim `/chat` — `AuthForm.tsx:47` | `?next=` qo‘llab-quvvatlanadi |
| `/chat` | conversations + SSE | oqim `done`/`error` siz uzilsa xabar abadiy «yozilmoqda» holatida qoladi — `chatStream.ts:69`; tarmoq xatosida qisman matn «Javob olinmadi» deb belgilanadi — `ChatApp.tsx:171` | tuzatildi; savol qayta yuborish uchun maydonga qaytariladi |
| `/research` (mavzu, metodologiya/gipoteza, tavsiyalar, chuqur tadqiqot) | to‘liq bog‘langan; deep research polling, orqaga chekinish, 404, ko‘rinmas tabda to‘xtash bor | oqim uzilishi aniqlanmasdi (umumiy `postSse` — `analysisStream.ts:40`); metodologiya so‘rovi CPU modelda >300 s → proxy 502 (quyida) | oqim — tuzatildi; 300 s — qisman (504 xabari), backlog |
| `/search` | `/api/search`, sources, query-builder, library | «va boshq.» kodda qattiq yozilgan — `SearchApp.tsx:36`; saqlash xatosi sababi yo‘qoladi — `SearchApp.tsx:138`; manba sababi faqat tooltipda (mobilda ko‘rinmaydi) — `SearchApp.tsx:310`; `SourceSummary.total` ko‘rsatilmaydi (`uz.search.totalAt` ishlatilmagan, `uz.ts:260`) | tuzatildi |
| `/documents` | upload, list, polling 3 s, SSE Q&A | oqim uzilishi — `askStream.ts:50`; worker ishlamasa hujjat abadiy «Navbatda», sababi aytilmaydi — `DocumentsApp.tsx:132` | tuzatildi (2 daqiqadan keyin ogohlantirish) |
| `/analysis` | datasets, WB import, runs, chart, SSE ask/interpret | WB provenance: `request_urls`, `indicators` tashlab yuboriladi — `AnalysisApp.tsx:27`; ustun `invalid` soni yo‘q — `AnalysisApp.tsx:66`; AI vosita topmaganda `plan.reason` ko‘rsatilmaydi — `AnalysisApp.tsx:403`; prognoz oralig‘i sarlavhasida ishonch darajasi yo‘q — `RunCard.tsx:42`; grafik 404 da buzilgan rasm — `RunCard.tsx:169` | tuzatildi |
| `/reports` | library, review SSE, DOCX | to‘xtatilgan sharh hech qanday belgisiz qoladi — `ReportsApp.tsx:240`; oqim uzilishi aniqlanmasdi | tuzatildi; DOCX oqimi (blob, fayl nomi, o‘zbekcha xato) to‘g‘ri |
| `/admin` | `/api/admin/users` (403 alohida holat) | muammo topilmadi | — |
| Sozlamalar sahifasi | **yo‘q** (repozitoriyda `settings` sahifasi mavjud emas; yaratilmadi) | — | — |

Umumiy (barcha sahifalar):
- **401 faqat sahifa yuklanishida** login ga yo‘naltiradi (`AppNav.tsx:39`); seans sahifa ochiq turganda tugasa,
  har bir tugma «Tizimga kiring.» matnini ko‘rsatardi. → `src/lib/api.ts` da umumiy yo‘naltirish.
- JSON bo‘lmagan xato javobi «HTTP 502» bo‘lib chiqardi (`api.ts:378`); Pydantic 422 inglizcha xabarlari
  ko‘rsatilardi (`api.ts:383`). → o‘zbekcha.
- Proxy xabari kodda qattiq yozilgan (`route.ts:50`), kutish vaqti va ulanish xatosi farqlanmasdi.

Yaxshi holatda (dalil bilan, statik): mock/namuna ma’lumot UI da yo‘q; hamma raqamlar API javobidan
(`RunCard`, `TrendChart`, `Verdict`); deep research polling to‘xtaydi (`DeepResearchTab.tsx` — yakuniy holat,
ko‘rinmas tab, unmount); tablar ARIA (`role="tablist"`, klaviatura); xatolar `role="alert"`; `uz.ts` da
o‘/g‘ va tutuq belgisi izchil (skript bilan tekshirildi: ASCII `'`, kirill harfi yo‘q).

### Tech Lead topilmasi: proxy 300 s
`POST /api/research/methodology` (oqimsiz JSON, CPU dagi LLM) aynan 300 s dan keyin 502 «Backend bilan aloqa
yo‘q» oldi. Sabab: Node global `fetch` (undici) `headersTimeout` sukut bo‘yicha 300 s; backend sarlavhalarni
butun javob tayyor bo‘lgandagina yuboradi. Joy: `apps/web/src/app/api/[...path]/route.ts:33` (base; hozir `:35`, `fetch`) va
catch (`route.ts:50` base, endi `src/lib/proxyError.ts`).
- Qilindi: `cause.code === "UND_ERR_HEADERS_TIMEOUT"` → 504 va `uz.errors.backendTimeout`
  («Server 5 daqiqa ichida javob bermadi…»); boshqa xatolar → 502 `uz.errors.backendDown`. Haqiqiy undici
  timeout bilan unit test (quyida).
- Limitni oshirish **qilinmadi**: (a) `undici` paketi — yangi dependency (taqiqlangan); (b) Node ichki
  `Symbol.for("undici.globalDispatcher.1")` orqali `Agent` klassini olish ishlaydi (sinab ko‘rildi), lekin bu
  hujjatlanmagan ichki API — production kodda ishlatish toza emas; (c) proxyni `node:http` ga ko‘chirish —
  dependency siz, lekin oqim/cookie/CSRF xatti-harakatini qayta sinash kerak (e2e stekda), bu kecha mumkin emas.
  To‘g‘ri yechim backendda: uzoq AI endpointlari oqim (SSE ping) yoki fon vazifasi bo‘lishi (backlog FE-1, R-1).

## 3. Bajarilgan ishlar

1. **SSE yakunini tekshirish** (`src/lib/chatStream.ts` `readSse`): har bir EconoAI oqimi `done` yoki `error`
   bilan tugaydi (backend: `chat/service.py`, `analysis/assistant.py`, `documents/qa.py`, `references/review.py`,
   `research/streaming.py`, `research/topics.py`). Oqim undan oldin tugasa yoki uzilsa — `ApiError(code="stream_cut")`
   o‘zbekcha xabar bilan; foydalanuvchi to‘xtatsa — AbortError o‘zgarmay qaytadi. Chat, hujjat savoli, tahlil
   ask/interpret, adabiyot sharhi, mavzu va tavsiyalar — barchasi shu bitta o‘quvchidan. Chatda qisman matn
   «Javob to‘liq emas» bo‘lib qoladi, savol qayta yuborish uchun maydonga qaytadi. Sharh to‘xtatilsa «To‘xtatildi.»
   (tekshiruvsiz sharh hisobotga qo‘shilmaydi — avvalgidek `check` talab qilinadi).
2. **Seans tugashi**: himoyalangan endpointdan 401 → `/login?next=<sahifa>`; login formasi «Seans tugagan…»
   xabarini ko‘rsatadi va kirgach o‘sha sahifaga qaytaradi (`safeNext`: faqat `/...`, `//` va `/\` rad etiladi).
   `/api/auth/*` istisno (login xatosi, bosh sahifa). Sahifa yuklanishidagi yo‘naltirish (`useRequireUser`)
   e2e `01-auth` ga mos ravishda o‘zgartirilmadi.
3. **O‘zbekcha xatolar**: JSON siz xato javobi uchun holat bo‘yicha xabar (`uz.errors.http`); 422 — o‘z
   validatorimiz matni «Value error, » prefiksisiz, Pydantic inglizcha xabari o‘rniga maydon nomi bilan o‘zbekcha
   jumla; proxy xabarlari `uz.ts` da.
4. **Tizim holati**: izohlar statusdan o‘zbekcha (worker signal yo‘q, pgvector o‘rnatilmagan, bazaga ulanib
   bo‘lmadi); xom `detail` tooltipda.
5. **Tashlab yuborilgan maydonlar**: qidiruvda saqlash xatosi sababi, eski kesh / sozlanmagan manba sababi
   ko‘rinadigan ro‘yxatda (texnik xato — tooltipda), manba bo‘yicha jami natija soni; tahlilda WB ko‘rsatkich
   nomlari va API so‘rov URL lari (qayta olish uchun), ustun `invalid` soni, AI vosita topmagan sabab, prognoz
   oralig‘i sarlavhasida hisoblangan ishonch darajasi (80–99 %); hujjat 2 daqiqadan ortiq navbatda tursa worker
   haqida ogohlantirish; grafik yuklanmasa izoh.
6. **Testlar**: `apps/web/test/lib.test.ts` (+ `register.mjs`, `alias-hooks.mjs`, `README.md`), e2e
   `09-session.spec.ts` + `e2e/README.md` qatori.

7. **Economic-ai yangi kalitlari** (Tech Lead topshirig‘i; `overnight/economic-ai` `832ae3a` dagi
   `app/analysis/{diagnostics,forecast,regression,panel,timeseries,descriptive}.py` 07148cd bilan solishtirildi):
   `tableNames.diagnostics` «Model diagnostikasi», `tableNames.vif` «Multikollinearlik (VIF)»; `columnNames.test`
   «Test», `vif` «VIF», `rmse` «RMSE», `mape_pct` «MAPE, %»; `summaryNames.condition_number`
   «Shart soni (standartlashtirilgan)». Boshqa yangi natija kaliti topilmadi (`diagnostics` jadvalining qolgan
   ustunlari — `statistic`, `df`, `p_value`, `conclusion` — oldindan tarjima qilingan; `"naive"`, `"add"`,
   `"none"` — kalit emas, qiymat/parametr). Komponent o‘zgarmadi: `RunCard` shu lug‘atlardan o‘qiydi.

## 4. Ishga tushirilgan testlar (aniq buyruq va natija)

Hammasi `apps/web` ichida, `nice -n 19` bilan:
- `npm ci` — 0 vulnerabilities.
- `npm run lint` — 0 xato, 0 ogohlantirish (oxirgi ishga tushirish: economic-ai kalitlari qo‘shilgandan keyin).
- `npm run typecheck` — o‘tdi.
- `npm run build` — o‘tdi (12/12 sahifa).
- `node --experimental-transform-types --import ./test/register.mjs --test test/lib.test.ts` — **10 pass, 0 fail**.
  Mock yo‘q: haqiqiy `ReadableStream`/`Response` obyektlari; oxirgi test lokal `node:http` serverida haqiqiy
  undici `UND_ERR_HEADERS_TIMEOUT` hosil qiladi (testda qisqa `headersTimeout` uchun Node ichki Agent klassi
  ishlatiladi — faqat testda).
- Playwright e2e — **ishga tushirilmadi** (taqiq: stek band). Real LLM — ishlatilmadi.
- Backend testlari — ishga tushirilmadi (backend fayllari o‘zgarmadi).

## 5. Boshqa jamoalar uchun topilmalar

| Jamoa | Fayl:qator | Muammo | Taklif |
|---|---|---|---|
| research | `services/api/app/api/research.py:71` (`/methodology`), `api/search.py:77` (`/query-builder`) | oqimsiz JSON + CPU LLM (2 urinish × 120 s read timeout) web proxyning 300 s chegarasiga yetadi; real regressiyada metodologiya 300 s da uzildi | SSE ga o‘tkazish (`: ping` har 15 s, `done` da JSON) yoki fon vazifasi + polling (deep research kabi); vaqtincha — urinishlar × timeout ≤ 240 s |
| research | `app/connectors/base.py:116-130`, `app/connectors/service.py:136` | `SourceSummary.detail` inglizcha texnik matn («timeout», «ReadTimeout», «HTTP 503: <html…»), UI faqat tooltipda ko‘rsatadi | `detail` — qisqa o‘zbekcha sabab; texnik qismi logga yoki alohida `debug` maydoniga |
| devops | `services/api/app/api/system.py:34,40,47` | `detail`: «extension not installed», «no heartbeat yet», istisno klass nomi | o‘zbekcha matn yoki mashina kodi (`code`) — UI hozir statusdan o‘zi chiqaradi |
| devops | `.github/workflows/ci.yml` | yangi `apps/web/test/lib.test.ts` CI da yo‘q | frontend jobiga: `node --experimental-transform-types --import ./test/register.mjs --test test/lib.test.ts` (Node 22) |
| economic-ai | `apps/web/src/i18n/uz.ts` (`analysis.summaryNames`, `tableNames`, `columnNames`) — frontend fayli | yangi diagnostika kalitlari (masalan BP/White, VIF, Ljung-Box) qo‘shilsa UI xom kalitni ko‘rsatadi | yangi `summary`/`tables` kalitlari ro‘yxatini frontendga bering — tarjimasi `uz.ts` ga qo‘shiladi |
| data | — | WB `provenance` maydonlari endi UI da (`endpoints`, `retrieved_at`, `license`, `cached`, `request_urls`, `indicators`) | sxema o‘zgarsa frontendni ogohlantiring; unit maydoni (birlik) qo‘shilsa — UI ga qo‘shish backlog FE-6 |

## 6. Bajarilmagan / ochiq muammolar

- Proxy 300 s chegarasi o‘zi oshirilmadi (faqat to‘g‘ri xabar). Backend yoki `node:http` proxy kerak.
- Brauzerda (desktop va 390px) va e2e bilan hech narsa ko‘rilmadi — o‘zgarishlarning UI ko‘rinishi **sinalmagan**.
  Yangi elementlar: `source-notes` ro‘yxati, `request-urls` (uzun URL `overflow-wrap: anywhere`), `doc-queued-long`.
- `useRequireUser` sahifa yuklanishida hali ham `next` siz `/login` ga yuboradi (e2e `01-auth` `/login$` kutadi).
- `system/status.connectors` UI da ko‘rsatilmaydi (qidiruv sahifasida manbalar bor).
- Chat va boshqa oqimlarda «qayta urinish» tugmasi yo‘q (chatda savol maydonga qaytariladi, xolos).
- Proxy mijoz uzilganda upstream so‘rovni `req.signal` bilan aniq bekor qilmaydi (javob tanasi bekor qilinganda
  undici ulanishni yopishi kutiladi — sinalmagan).
- `analysis.meta.privacy_findings` va `documents meta.privacy_findings` UI da ko‘rsatilmaydi (faqat `local_only`).

## 7. Ertangi backlog

| ID | Vazifa | P | Soat | Qabul mezoni |
|---|---|---|---|---|
| FE-1 | Uzoq oqimsiz AI endpointlari uchun 300 s muammosi: backend SSE/job bilan birga (R-1) yoki `node:http` proxy | P0 | 3–5 | `/research` metodologiya CPU modelda 6 daqiqa davom etsa ham natija keladi; e2e 02/06 yashil |
| FE-2 | Bu kechagi o‘zgarishlarni stekda brauzerda ko‘rish (desktop + 390px) va `npx playwright test` (yangi `09-session` bilan) | P0 | 1 | barcha spec yashil, 390px da gorizontal siljish yo‘q |
| FE-3 | `lib.test.ts` ni CI ga ulash (devops) | P1 | 0.5 | CI frontend jobida 10/10 |
| FE-4 | Oqimlar uchun umumiy «Qayta urinish» tugmasi (stream_cut / error) | P1 | 2 | uzilgan javobda bir bosishda qayta yuboriladi, qisman matn belgili |
| FE-5 | `useRequireUser` ham `?next=` bilan (e2e `01-auth` regex yangilanadi, xabar matni «avval kiring») | P2 | 0.5 | himoyalangan sahifa linki kirgandan keyin ochiladi |
| FE-6 | WB birliklari (data PR dan keyin) va economic-ai keyingi kalitlari uchun `uz.ts` tarjimalari (`832ae3a` gacha bo‘lgan kalitlar qo‘shildi) | P2 | 0.5 | yangi kalitlar xom ko‘rinmaydi |
| FE-7 | Analysis/documents `privacy_findings` ni ko‘rsatish (chatdagi kabi) | P2 | 0.5 | maxfiy ma’lumot topilganda nimalar topilgani aytiladi |
| FE-8 | Bosh sahifada ilmiy manbalar holati (`status.connectors`) | P2 | 0.5 | sozlanmagan manba ko‘rinadi |
| FE-9 | Proxy: `req.signal` ni upstream fetch ga uzatish va mijoz uzilishini sinash | P2 | 1 | chatda «To‘xtatish» bosilganda backend logida `client_disconnected` |

## 8. Tech Lead tekshirishi kerak

1. **Brauzer, stekda** (`docker compose` bo‘sh bo‘lganda): `cd apps/web && NO_PROXY=localhost,127.0.0.1 npx playwright test --trace off`
   — ayniqsa yangi `e2e/09-session.spec.ts` va mavjud `01-auth`, `02-navigation` (390px), `03-analysis`,
   `05-search` (yangi `source-notes` ro‘yxati), `06-chat-llm` (`E2E_EXPECT_LLM=1`).
2. **Real LLM**: chatda javob kelayotganda backend/web konteynerini emas, balki tarmoqni uzish imkoni bo‘lmasa —
   kamida «To‘xtatish» tugmasi: xabar «Javob to‘liq emas: To‘xtatildi.» bo‘lishi; oddiy javob `done` bilan
   tugashi (stream_cut noto‘g‘ri chiqmasligi) — chat, hujjat savoli, tahlil «AI dan so‘rash», sharhlash,
   adabiyot sharhi, mavzu, tavsiyalar — har birida bittadan.
3. Metodologiya so‘rovi 300 s dan oshsa endi 504 va «Server 5 daqiqa ichida javob bermadi…» chiqishi
   (avval 502 «Backend bilan aloqa yo‘q»).
4. World Bank importidan keyin «API so‘rovlari (n)» ro‘yxati va ko‘rsatkich nomlari; prognozda «Quyi chegara (95%)».
5. Login holatida boshqa tabda «Chiqish» → birinchi tabda istalgan amal → `/login?next=...` → qayta kirish → o‘sha sahifa.
