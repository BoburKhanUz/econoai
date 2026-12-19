# EconoAI — Repozitoriy auditi va texnik reja

**Sana:** 2026-12-19 · **Repozitoriy:** `BoburKhanUz/econoai` · **Holat:** tarixiy hujjat (audit paytidagi holat)

> **Eslatma (keyin qo‘shilgan):** bu hujjat 2026-12-19 dagi audit holatini qayd etadi va o‘zgartirilmaydi.
> Keyingi qarorlar uni quyidagicha almashtirgan:
> - Go backend MVP da yo‘q → ADR-001; Redis + arq/RQ o‘rniga Postgres navbati → ADR-004 (amalga oshirilgan);
>   Qdrant o‘rniga pgvector → ADR-003; LLM provayderi almashtiriladigan → ADR-002.
> - Repozitoriy endi bo‘sh emas: 0-bosqich skeleti `develop` da (`docs/architecture/mvp-architecture.md`, 0-bo‘lim).
> - Spike natijalari: `docs/audit/2026-12-19-spike-results.md` (Spike 5 natijalari hali olinmagan).
> Amaldagi arxitektura uchun `docs/architecture/` va `docs/decisions/` ga qarang.

---

## 1. Ulangan repozitoriy

| Parametr | Qiymat (dalil: GitHub API) |
|---|---|
| Repozitoriy | `BoburKhanUz/econoai` |
| Yaratilgan | 2026-12-19 03:48 UTC |
| Ko‘rinish | **public** |
| Hajm | 0 KB |
| Commitlar | yo‘q (`409 Git Repository is empty`) |
| Branchlar | yo‘q (`[]`), default branch nomi sozlangan: `main` |
| Issue / PR / release | yo‘q |
| LICENSE | yo‘q |

Foydalanuvchining boshqa repozitoriylari ichida EconoAI ga oid kod topilmadi (ro‘yxat tekshirildi).

## 2–3. Mavjud arxitektura va kodning real holati

**Repozitoriy butunlay bo‘sh.** Frontend, backend, AI service, dependency, konfiguratsiya, test — hech biri mavjud emas.
Demak "mavjud kodni buzmaslik" xavfi yo‘q, lekin hamma narsa noldan (tayyor kutubxonalar ustida) quriladi.

## 4. EconoAI konsepsiyasi bilan taqqoslash

Barcha funksiyalar holati: **MISSING** (kod yo‘q). Jadval qaysi kutubxona qoplashi va MVP ustuvorligini ko‘rsatadi.
P0 — 17-yanvar namoyishida majburiy; P1 — imkon bo‘lsa MVP da; P2 — MVP dan keyin.

### A. Scientific Research AI

| # | Funksiya | Holat | Asos (reja) | Ustuvorlik |
|---|---|---|---|---|
| A1 | Mavzu shakllantirish, dolzarb muammolar | MISSING | LLM + OpenAlex trendlari | P1 |
| A2 | Xalqaro bazalardan qidiruv | MISSING | pyalex, habanero, Semantic Scholar, arXiv; Scopus (ruxsat bo‘lsa) | **P0** |
| A3 | Maqola/dissertatsiya/PDF tahlili | MISSING | Docling + PaperQA2 yoki o‘z RAG | **P0** |
| A4 | Literature Review | MISSING | open_deep_research (moslashtirilgan) | P1 |
| A5 | Metodologiya tanlash/asoslash | MISSING | LLM + metodologiya bilim bazasi | P1 |
| A6 | Gipoteza va tadqiqot savollari | MISSING | LLM promptlar | P1 |
| A7 | Statistik/ekonometrik hisob | MISSING | statsmodels, linearmodels, scipy | **P0** |
| A8 | Natijalarni sharhlash | MISSING | LLM + hisob natijalari | **P0** |
| A9 | Maqola/dissertatsiya bilan ishlash | MISSING | A3 + A10 + hisobot | P2 |
| A10 | Iqtiboslar va adabiyotlar ro‘yxati | MISSING | CSL uslublari (APA, GOST) — kutubxona tanlanadi | P1 |

### B. Economic Problem Analysis AI

| # | Funksiya | Holat | Asos (reja) | Ustuvorlik |
|---|---|---|---|---|
| B1 | Makro/mikro muammolar tahlili | MISSING | LLM + ma’lumot connectorlari | P1 |
| B2 | Inflyatsiya, ishsizlik, o‘sish, daromad dinamikasi | MISSING | World Bank/IMF/stat.uz ma’lumotlari + pandas | **P0** |
| B3 | Hudud va tarmoqlarni baholash | MISSING | Foydalanuvchi CSV/XLSX + panel modellar | P1 |
| B4 | Investitsiya, eksport-import, mehnat bozori | MISSING | B2 bilan bir xil vositalar | P1 |
| B5 | Ko‘rsatkichlar bog‘liqligi | MISSING | korrelyatsiya, regressiya | **P0** |
| B6 | Statistik/ekonometrik modellar | MISSING | statsmodels, linearmodels | **P0** |
| B7 | Prognozlash | MISSING | statsmodels (ARIMA/ETS), sktime | **P0** (dastlabki) |
| B8 | Sabab-oqibat | MISSING | Granger, VAR, IV (linearmodels) | P2 |
| B9 | Muqobil ssenariylar | MISSING | prognoz + parametr o‘zgartirish | P2 |
| B10 | Dalilga asoslangan tavsiyalar | MISSING | LLM + hisob + manbalar | P1 |

### Umumiy platforma imkoniyatlari

| Imkoniyat | Holat | MVP |
|---|---|---|
| AI Chat (o‘zbekcha, streaming) | MISSING | **P0** |
| Deep Research | MISSING | P1 |
| Academic Search | MISSING | **P0** |
| Document Intelligence (PDF, DOCX, XLSX, CSV) | MISSING | **P0** (PDF, CSV, XLSX) |
| Data Analysis + vizualizatsiya | MISSING | **P0** |
| Econometrics | MISSING | **P0** |
| Forecasting | MISSING | **P0** (dastlabki) |
| Report Generation (DOCX) | MISSING | **P0** |

---

## 5. Tayyor GitHub loyihalari auditi

### 5.1 Usul (bajarilgan qism)
Har bir nomzod `git clone --depth 1 --filter=blob:none --no-checkout` bilan olindi (kod ishga tushirilmadi) va tekshirildi:
oxirgi commit sanasi, LICENSE turi, test fayllari soni, paketlash fayllari, Streamlit bog‘liqligi.
Xom natija: `docs/audit/2026-12-19-candidates-probe.tsv`.

**Hali bajarilmagan (5.4-bo‘limdagi reja):** o‘rnatish va testlarni ishga tushirish, funksional sinov, xavfsizlik tekshiruvi.
Shu sababli quyidagi toifalar **dastlabki** — funksional sinovdan keyin tasdiqlanadi.

### 5.2 Natijalar va dastlabki toifa

A — Integrate · B — Adapt · C — Reference · X — Exclude

| Loyiha | Oxirgi commit | Litsenziya | Test fayllari | Toifa | Izoh |
|---|---|---|---|---|---|
| **Econometrics / Forecasting** |||||
| statsmodels/statsmodels | 2026-12-19 | BSD | 1079 | **A** | OLS, GLM, ARIMA/SARIMAX, ETS, VAR, Granger — B6/B7 asosi |
| bashtage/linearmodels | 2026-12-14 | MIT | 204 | **A** | Panel (FE/RE), IV/2SLS — hududlar/tarmoqlar tahlili |
| scipy/scipy | 2026-12-18 | BSD | 893 | **A** | statistik testlar |
| scikit-learn/scikit-learn | 2026-12-18 | BSD | 408 | **A** | preprocessing, ML regressiya |
| sktime/sktime | 2026-12-18 | BSD | 586 | **A** (tanlangan qism) | prognoz modellarini yagona interfeysda baholash |
| facebook/prophet | 2026-12-05 | MIT | 25 | B (P2) | cmdstan talab qiladi — og‘ir; MVP da statsmodels yetarli |
| **Document Intelligence** |||||
| docling-project/docling | 2026-12-18 | MIT | 1423 | **A** | PDF/DOCX/XLSX → struktura; asosiy parser |
| opendatalab/MinerU | 2026-12-14 | Apache-2.0 + qo‘shimcha shartlar | 327 | C (fallback) | formula/skan PDF uchun; GPU talabi, attribution majburiyati |
| Unstructured-IO/unstructured | 2026-12-18 | Apache-2.0 | 175 | C | Docling bilan takrorlanadi |
| samsgates/doc-parse | 2026-08-04 | Apache-2.0 | 7 | X | kichik, afzalligi yo‘q |
| **Research / Deep Research** |||||
| Future-House/paper-qa | 2026-10-25 | Apache-2.0 | 90 | **A/B** | PDF bo‘yicha iqtibosli savol-javob; o‘zbekcha chiqish sinalsin |
| langchain-ai/open_deep_research | 2026-08-10 | MIT | 12 | **B** | LangGraph asosida; qidiruvni akademik connectorlarga almashtirish |
| stanford-oval/storm | 2025-09-30 | MIT | 0 | C | 15 oy commit yo‘q, `dspy_ai==2.4.9` eski; outline g‘oyasi foydali |
| monk1337/resp | 2026-07-07 | Apache-2.0 | 2 | C | akademik qidiruv wrapperlari namunasi |
| Tediuos/deep-research | 2026-09-09 | MIT | 8 | C | Streamlit; g‘oya sifatida |
| cheryl-coding/researchpilot | 2026-10-23 | **yo‘q** | 3 | X | litsenziya yo‘q — kod ko‘chirilmaydi |
| langtusuytu/ai-research-assistant | 2026-08-21 | **yo‘q** | 124 | X | litsenziya yo‘q |
| NoahW99/genai-research-assistant | 2026-06-27 | **yo‘q** | 0 | X | litsenziya va test yo‘q |
| VarunSarna/multi-agent-research-system | 2026-05-13 | **yo‘q** | 0 | X | 8 fayl, litsenziya yo‘q |
| **Data Analysis** |||||
| Sinaptik-AI/pandas-ai | 2025-10-28 | MIT (+ `ee/` alohida litsenziya) | 96 | C | 14 oy commit yo‘q; LLM yozgan kodni bajaradi — xavfsizlik xavfi |
| Talal-asif07/insightpilot | 2026-11-17 | MIT | 7 | C | Streamlit; g‘oya sifatida |
| Methods-Lab/Data-Analyst-Agent | 2026-06-20 | **yo‘q** | 1 | X | litsenziya yo‘q, Streamlit |
| MYQ-2311/insight-agent | 2026-07-19 | **yo‘q** | 2 | X | litsenziya yo‘q, Streamlit |
| **Academic API** |||||
| sckott/habanero | 2026-11-20 | MIT | 130 | **A** | Crossref (DOI, metadata, iqtibos formatlash) |
| J535D165/pyalex | 2026-02-23 | MIT | 2 | **A** | OpenAlex; kichik, lekin API oddiy |
| **Agent Orchestration** |||||
| langchain-ai/langgraph | 2026-12-18 | MIT | 269 | **A** | agent oqimi, holat, tool-calling |
| LangConfig/langconfig | 2026-10-01 | MIT | 55 | C | no-code builder — bizga kerak emas |
| hrsh-c0de/agent-orchestrator | 2026-10-22 | **yo‘q** | 6 | X | litsenziya yo‘q |
| **Web Search** |||||
| searxng/searxng | 2026-12-18 | **AGPL-3.0** | 49 | **A** (P1) | alohida, o‘zgartirilmagan konteyner; JSON API orqali |
| DasDigitaleMomentum/searxNcrawl | 2026-11-10 | MIT | 21 | C/B | qidiruv + sahifa matnini olish namunasi |
| brcrusoe72/agent-search | 2026-11-04 | MIT | 36 | C | |
| bumbaRasch/searxng-mcp-server | 2026-11-22 | MIT | 34 | C | TypeScript MCP |
| ihor-sokoliuk/mcp-searxng | 2026-12-15 | MIT | 0 | C | MCP qatlami bizning backendga shart emas |
| cedarsaam/agent-search | 2026-07-07 | MIT | 1 | X | minimal |
| saimintech/webfetch-mcp | 2026-10-04 | MIT | 0 | X | 6 fayl |
| 88plug/searxng-mcp | 2026-09-24 | **FSL-1.1** | 9 | X | ochiq kodli emas (raqobat cheklovi) |
| RustXNG/RustXNG | 2026-12-19 | AGPL-3.0 | 85 | X | SearXNG bilan takror |
| vakovalskii/searcharvester | 2026-09-30 | AGPL-3.0 | 21 | X | takror, AGPL |
| llmmllab/mcp-server-web | 2026-06-10 | **yo‘q** | 12 | X | litsenziya yo‘q |
| blueewhitee/agent-web-search | 2026-08-01 | **yo‘q** | 9 | X | litsenziya yo‘q |

**Muhim xulosa:** MCP serverlari bizning arxitekturada shart emas — Python servis SearXNG va akademik API larni to‘g‘ridan-to‘g‘ri chaqiradi.
MCP faqat EconoAI vositalarini tashqi agentlarga ochish kerak bo‘lsa foydali (MVP doirasida emas).

**Data Analysis bo‘yicha arxitektura qarori (taklif):** LLM ixtiyoriy Python kodini bajarmaydi (pandas-ai uslubi).
O‘rniga LLM oldindan yozilgan va testlangan vositalarni chaqiradi (`describe`, `correlate`, `ols`, `panel_fe`, `arima_forecast`, ...).
Bu xavfsizroq va natijalar takrorlanadi — ilmiy platforma uchun muhim.

### 5.3 Qo‘shimcha nomzodlar (ro‘yxatda yo‘q, tekshirilishi kerak)

| Ehtiyoj | Nomzod | Nima uchun |
|---|---|---|
| DOCX hisobot | python-docx | MVP talabi: DOCX chiqish |
| Grafiklar | Plotly (frontend), matplotlib (DOCX uchun rasm) | vizualizatsiya |
| XLSX/CSV | pandas + openpyxl | ma’lumot o‘qish |
| Iqtibos formatlash | citeproc-py + CSL uslublari; Crossref content negotiation | APA/GOST ro‘yxat |
| Vektor qidiruv | pgvector (PostgreSQL kengaytmasi) | Qdrant o‘rniga — bitta servis kam |
| Sahifa matni | trafilatura | web manbalardan toza matn |
| Iqtisodiy ma’lumot | World Bank API (wbgapi), IMF Data API, stat.uz / data.egov.uz | B yo‘nalishi uchun ma’lumot manbalari topshiriqda ko‘rsatilmagan |
| Iqtisodiy adabiyot | RePEc/IDEAS, CORE API | iqtisodiyotga ixtisoslashgan manbalar |
| Semantic Scholar | rasmiy API | iqtiboslar grafi |
| arXiv | rasmiy API (`arxiv` paketi) | econ.* preprintlar |

Eslatma: OpenReview va DBLP asosan informatika sohasi — iqtisodiyot uchun ahamiyati past, P2.

### 5.4 Audit rejasining qolgan qismi (funksional sinov)
Faqat **A** va **B** toifadagilar uchun (≈12 loyiha), har biriga alohida `spike/...` branch emas, `docs/audit/spikes/` da hisobot:
1. Toza virtualenv/Docker da o‘rnatish; vaqt va xatolar qayd etiladi.
2. Loyihaning o‘z testlarini (qisqa to‘plam) ishga tushirish.
3. EconoAI senariysi bo‘yicha sinov:
   - Docling: 5 ta namunaviy PDF (ingliz/o‘zbek/rus, jadvalli, skan) → matn va jadval sifati.
   - PaperQA2: 3 ta maqola bo‘yicha 10 ta savol, o‘zbekcha javob, iqtibos to‘g‘riligi.
   - pyalex/habanero/Semantic Scholar/arXiv: bir xil 5 ta iqtisodiy so‘rov, natija soni va sifati, rate limit.
   - statsmodels/linearmodels: ma’lum natijali dataset (masalan statsmodels ichidagi Grunfeld) bilan natijani tekshirish.
   - open_deep_research: 1 ta literature review mavzusi, akademik connector bilan.
4. Dependency xavfsizligi: `pip-audit` / `npm audit`.
5. Yakuniy toifa va qaror ADR ga yoziladi.

---

## 6. Scopus integratsiyasi — tekshirilgan va tekshirilmagan

**Tekshirilgan (Elsevier rasmiy hujjatlari bo‘yicha, 2026-12-19):**
- Scopus Search, Abstract Retrieval, Author Retrieval, Serial Title API lari mavjud (dev.elsevier.com).
- Serial Title API ISSN bo‘yicha jurnal metrikasini beradi; `view=CITESCORE` — CiteScore ma’lumoti. SJR, SNIP ham mavjud.
- Autentifikatsiya: API kalit + institutsional IP; tashqaridan — Elsevier beradigan **institutional token** (`insttoken`, faqat header orqali). Proxy orqali kirish qo‘llab-quvvatlanmaydi.
- Scopus API lari obunachi muassasaga aloqador tadqiqotchilarning akademik tadqiqoti uchun ruxsat etiladi.
- CiteScore ko‘rsatilganda jurnalning Scopus sahifasiga havola berish majburiy.
- Scopus **AI Query Builder** — Scopus veb-interfeysi funksiyasi (2026-yil release notes: beta). Tabiiy tildagi savolni tahrirlanadigan Boolean so‘rovga aylantiradi. Uning API orqali ochiqligi haqida dalil topilmadi.

**Tekshirilmagan (ruxsat kerak):**
- Universitetingizda Scopus obunasi bormi va API kaliti/insttoken olish mumkinmi — **kutubxona/ilmiy bo‘lim bilan bog‘lanish kerak.**
- Scopus ma’lumotlarini LLM ga uzatish va ko‘p foydalanuvchili platformada ko‘rsatish Elsevier API shartlariga mosligi — shartnomani o‘qib tasdiqlash kerak.
- Siz eslatgan dekabr yangiliklari (CiteScore 2025, ORCID yangilanishi, 12 haftalik ko‘rinish muddati, indeksatsiyasi to‘xtatilgan jurnallar) — mustaqil tekshirilmadi.

**EconoAI uchun taklif:**
1. **O‘z qidiruv so‘rovi generatori (P0):** LLM foydalanuvchi savolini tushunchalarga ajratadi → sinonimlar (OR) va tushunchalar (AND) → ikki chiqish: (a) Scopus advanced search sintaksisi (`TITLE-ABS-KEY(...) AND PUBYEAR > 2019 AND SUBJAREA(ECON)`), foydalanuvchi uni Scopus saytida o‘zi ishlata oladi; (b) OpenAlex/Crossref filtrlariga tarjima — darhol natija beradi. Bu Scopus ichki algoritmini nusxalamaydi va API ruxsatiga bog‘liq emas.
2. **Scopus connector (P1, ruxsatga bog‘liq):** kalit va insttoken bo‘lsa — Scopus Search + Serial Title (CiteScore, indeksatsiya holati). Bo‘lmasa — UI da "Scopus ulanmagan" deb aniq ko‘rsatiladi.
3. **Jurnal tekshiruvi:** OpenAlex `sources` (ISSN, faollik) ochiq ma’lumot; Scopus CiteScore — faqat API orqali. Scraping qilinmaydi.
4. **ORCID (P2):** ORCID Public API orqali muallif profili va nashrlarini olish texnik jihatdan oson; MVP dan keyin.

---

## 7. Tavsiya etiladigan arxitektura

### 7.1 Asosiy taklif: MVP uchun Go backendsiz
Namoyishgacha **29 kun** qoldi (yangi yil bayramlari bilan). Ikki backend (Go + Python) — ikki marta autentifikatsiya,
ikki deployment, ikki test to‘plami. Barcha murakkab mantiq (AI, hujjat, statistika) baribir Python da.
**Tavsiya:** MVP da Next.js + FastAPI. Go — keyinroq, kerak bo‘lsa (masalan, foydalanuvchi soni oshganda) alohida qaror.

| Qatlam | MVP tanlovi | Asl rejadan farqi |
|---|---|---|
| Frontend | Next.js + TypeScript | — |
| Backend + AI | Python 3.11 + FastAPI (bitta servis) | Go MVP dan chiqarildi (taklif) |
| Agent | LangGraph | — |
| DB | PostgreSQL 16 | — |
| Vektor | **pgvector** (PostgreSQL ichida) | Qdrant o‘rniga — bitta servis kam; 10–30 foydalanuvchi uchun yetarli |
| Fon vazifalari | Redis + yengil navbat (arq yoki RQ) | — |
| Fayllar | Docker volume (lokal disk), S3 interfeysi abstraksiya orqali | MinIO community nashri 2025 da cheklangan — MVP da kerak emas |
| Hujjat | Docling | — |
| Research | PaperQA2 / o‘z RAG, open_deep_research (moslashtirilgan) | STORM → faqat reference |
| Ekonometrika | statsmodels, linearmodels, scipy | — |
| Prognoz | statsmodels + sktime | Prophet → P2 |
| Qidiruv | Akademik API lar (asosiy), SearXNG (P1) | — |
| Monitoring | MVP da strukturali log; Langfuse — P2 | Self-hosted Langfuse v3 ClickHouse + Redis + S3 talab qiladi — og‘ir |
| Deploy | Docker Compose | — |

### 7.2 LLM provayderi — **topshiriqda ko‘rsatilmagan, qaror kerak**
- O‘zbek tilidagi sifat uchun kuchli tijoriy model (Anthropic Claude, OpenAI, Google Gemini) kerak bo‘ladi.
  RTX 3060 (6 GB) da ishlaydigan 7B lokal modellar o‘zbek tilida sust.
- Kerak: provayder, API kalit, oylik byudjet, chop etilmagan dissertatsiyalarni tashqi API ga yuborish mumkinligi.
- Kodda provayder abstraksiya orqali ulanadi (almashtirish oson bo‘ladi).

### 7.3 Papkalar tuzilmasi (taklif)
```
econoai/
├── CLAUDE.md, README.md, LICENSE (tanlanadi)
├── docker-compose.yml, .env.example
├── .github/workflows/ci.yml          # lint + test
├── apps/web/                          # Next.js + TS
│   └── src/{app,components,lib,i18n/uz}
├── services/ai/                       # FastAPI
│   ├── app/
│   │   ├── api/                       # REST + SSE endpointlar
│   │   ├── core/                      # config, auth, logging
│   │   ├── db/                        # modellar, migratsiyalar (Alembic)
│   │   ├── llm/                       # provayder abstraksiyasi, promptlar (uz)
│   │   ├── agents/                    # LangGraph: router, research, analysis
│   │   ├── connectors/academic/       # openalex, crossref, semantic_scholar, arxiv, scopus
│   │   ├── connectors/data/           # worldbank, imf, stat_uz
│   │   ├── documents/                 # docling parse, chunking, embeddings
│   │   ├── analysis/                  # descriptive, econometrics, forecasting, charts
│   │   ├── citations/                 # CSL formatlash
│   │   └── reports/                   # DOCX generatsiya
│   └── tests/{unit,integration,fixtures}
├── docs/{audit,decisions,architecture,user-guide-uz}
└── samples/                           # litsenziyasi aniq namunaviy datasetlar
```

---

## 8. Qayta ishlatish / moslashtirish / ishlab chiqish

| Qayta ishlatish (A) | Moslashtirish (B) | O‘zimiz ishlab chiqamiz |
|---|---|---|
| statsmodels, linearmodels, scipy, scikit-learn, sktime | open_deep_research → akademik connectorlar, o‘zbek promptlar | O‘zbekcha UI va chat |
| docling | PaperQA2 → o‘zbekcha javob, bizning saqlash qatlami | Qidiruv so‘rovi generatori (Scopus/OpenAlex sintaksisi) |
| pyalex, habanero | SearXNG → alohida konteyner | Ekonometrik vositalar to‘plami (LLM uchun tool lar) |
| langgraph | | Natijalarni sharhlash promptlari, metodologiya bilimlari |
| python-docx, pgvector (tekshirilgach) | | DOCX hisobot shablonlari, iqtisodiy ma’lumot connectorlari |
| | | Auth, loyihalar/fayllar boshqaruvi, Scopus connector |

---

## 9. 17-yanvargacha ish rejasi

Haqiqat: 29 kun, bayramlar bor. Shuning uchun P0 qat’iy, P1 vaqt qolsa. Har hafta oxirida ishlaydigan holatda demo.

| Bosqich | Sana | Vazifalar | Test mezoni (bajarildi = ) |
|---|---|---|---|
| **0. Qarorlar va skelet** | 19–22 dek | LLM, Go, deploy qarorlari; `main`/`develop`; monorepo skelet; Docker Compose (web, ai, postgres, redis); CI; `.env.example`. **Scopus/kutubxonaga so‘rov yuborish.** | `docker compose up` toza mashinada ishlaydi; CI yashil; health endpoint 200 |
| **1. Spikelar + Chat** | 23–28 dek | 5.4 dagi funksional sinovlar (Docling, PaperQA2, akademik API, statsmodels); auth (email+parol); o‘zbekcha chat streaming; suhbat tarixi | spike hisobotlari yozilgan; chat o‘zbekcha javob beradi, tarix saqlanadi; auth testlari o‘tadi |
| **2. Ilmiy qidiruv + PDF** | 29 dek – 4 yan | OpenAlex, Crossref, Semantic Scholar, arXiv connectorlari; qidiruv so‘rovi generatori; PDF yuklash → Docling → pgvector → iqtibosli savol-javob | 5 ta etalon so‘rovda natija va DOI ko‘rsatiladi; PDF savoliga javob sahifa/bo‘limga havola bilan; connectorlar uchun integratsiya testlari (haqiqiy API, alohida belgilangan) |
| **3. Ma’lumot tahlili + ekonometrika + prognoz** | 5–11 yan | CSV/XLSX yuklash va tozalash; tavsifiy statistika, korrelyatsiya, OLS, panel FE/RE, ARIMA/ETS prognoz; grafiklar (Plotly); World Bank connector; LangGraph router (savolga qarab vosita tanlash) | Grunfeld/ma’lum dataset bo‘yicha koeffitsientlar statsmodels/Stata etaloniga mos; prognoz grafigi + ishonch oralig‘i; LLM raqamlarni faqat vositadan oladi (test bilan) |
| **4. Hisobot + yakuniy** | 12–16 yan | DOCX hisobot (jadval, grafik, adabiyotlar APA/GOST); literature review (P1); Scopus connector (ruxsat bo‘lsa); xatolar tuzatish; namoyish senariylari; foydalanuvchi qo‘llanmasi (uz) | DOCX Word/LibreOffice da to‘g‘ri ochiladi; 3 ta namoyish senariysi boshidan oxirigacha 3 marta xatosiz; `develop` → `main` merge |
| **Namoyish** | 17 yan | | |

**Namoyish senariylari (taklif):**
1. *Tadqiqotchi:* "O‘zbekistonda inflyatsiya va pul massasi bog‘liqligi" → qidiruv so‘rovi → 10 ta maqola + DOI → 2 ta PDF yuklab savol berish.
2. *Iqtisodchi:* hududlar bo‘yicha XLSX → panel regressiya → natija sharhi o‘zbekcha → prognoz grafigi.
3. *Hisobot:* 1–2 natijalarini DOCX ga eksport (jadval, grafik, adabiyotlar ro‘yxati).

**Asosiy xavflar:**
| Xavf | Ta’sir | Choralar |
|---|---|---|
| LLM provayderi/byudjet kechikadi | hamma narsa to‘xtaydi | 0-bosqichda qaror |
| Scopus ruxsati 17-yanvargacha kelmaydi | Scopus demoda yo‘q | OpenAlex asosiy; Scopus "ruxsat kutilmoqda" deb halol ko‘rsatiladi |
| Docling o‘zbek/kirill skan PDF da sust | A3 sifati | OCR sozlamalari; MinerU fallback sinovi |
| Bayram kunlari ish sur’ati | muddat | P1 ni kesish, P0 ni himoya qilish |
| Public repozitoriy | kalit sizishi, chop etilmagan ma’lumot | `.gitignore`, secret scanning; private qilishni ko‘rib chiqing |

---

## 10. Sizdan kerak bo‘lgan qarorlar

1. **LLM provayderi va byudjet** (va maxfiy ma’lumotlarni tashqi API ga yuborish ruxsati).
2. **Go backend** — MVP dan chiqarishga rozimisiz?
3. **Scopus** — universitetda obuna bormi? Kutubxona orqali API kalit / insttoken so‘rash.
4. **Namoyish qayerda** — sizning noutbukda yoki serverda?
5. **Repozitoriy** — public qoladimi? LICENSE qaysi bo‘ladi (yoki "All rights reserved")?
6. **pgvector va lokal disk** — Qdrant va S3 o‘rniga MVP uchun tasdiqlaysizmi?

---

## Manbalar
- Elsevier Developer Portal — Serial Title API: https://dev.elsevier.com/documentation/SerialTitleAPI.wadl
- Elsevier — API autentifikatsiya: https://dev.elsevier.com/tecdoc_api_authentication.html
- Elsevier — Academic research (Scopus): https://dev.elsevier.com/academic_research_scopus.html
- Elsevier — Journal metrics: https://dev.elsevier.com/journal_metrics.html
- Scopus AI Query Builder: https://www.elsevier.com/products/scopus/resources/ai-query-builder
- Scopus release notes 2026: https://www.elsevier.support/scopus/answer/scopus-release-notes-2026
- Scopus AI funksiyalari: https://www.elsevier.support/scopus/answer/what-is-scopus-ai
