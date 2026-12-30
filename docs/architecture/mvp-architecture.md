# EconoAI — MVP texnik arxitekturasi

**Holat:** loyiha (draft v3 — 1-tur spike natijalari va 0-bosqich skeleti bilan moslashtirilgan), 2026-12-19 · **Asos:** `docs/audit/2026-12-19-repository-audit.md` va foydalanuvchi qarorlari (2026-12-19)
**Qarorlar:** `docs/decisions/` (ADR-001 … ADR-016) · **Spike natijalari:** `docs/audit/2026-12-19-spike-results.md`

> Bu hujjat MVP (2027-01-03 namoyishi) uchun. "Spike bilan tasdiqlanadi" deb belgilangan joylar hali sinalmagan.
>
> **Spike 5 (LLM va embedding)** CPU da bajarildi (spike hisobotining 2-turi). Taklif — ADR-010: lokal `gemma4:e4b`, embedding `bge-m3`.
> RTX 3060 noutbukda 2026-12-23 da o‘lchandi: `100% GPU`, 79–95 tok/s (`docs/user-guide/namoyish-noutbuk.md`).
> Bulutli API bilan solishtirish **hali o‘lchanmagan**.

## 0. Joriy holat (6-bosqich yakunlangan, `develop`, 2026-12-20)

Sinov natijalari: `docs/audit/2026-12-20-stage6-acceptance.md` (loglar `docs/audit/logs/`). Hamma haqiqiy model
sinovlari CPU da (`gemma4:e4b`); 2026-12-23 da RTX 3060 noutbukda smoke, benchmark va namoyish ssenariylari
(`--deep --render`, oflayn) bir martadan o‘tdi (`docs/audit/logs/2026-12-23-rtx3060/README.md`).

| Qism | Holat |
|---|---|
| `apps/web` — status sahifasi, runtime `/api` proxy, o‘zbekcha matnlar | ✅ amalga oshirilgan |
| `services/api` — `/api/health`, `/api/system/status`, `/api/jobs/{id}`, worker-check | ✅ amalga oshirilgan |
| Postgres navbati + worker (ADR-004), Alembic `0001` (pgvector, jobs, heartbeats) | ✅ amalga oshirilgan |
| Docker Compose: `postgres`, `api`, `worker`, `web` | ✅ amalga oshirilgan |
| CI: backend, frontend, golden, compose e2e | ✅ amalga oshirilgan |
| LLM qatlami: Ollama, OpenAI, Anthropic adapterlari, local-first marshrutlash, maxfiylik (ADR-009) | ✅ amalga oshirilgan (OpenAI/Anthropic haqiqiy kalit bilan sinalmagan) |
| Auth: email/parol, argon2id, httpOnly cookie, server tomondagi sessiyalar | ✅ amalga oshirilgan |
| O‘zbekcha SSE chat, tarix PostgreSQL da, web UI | ✅ amalga oshirilgan |
| Compose profili `ollama` (CPU) | ✅ amalga oshirilgan (CI da kichik model bilan) |
| Compose profillari `search`, `server` (Caddy) | ⏳ rejalashtirilgan, hali yo‘q |
| Model tanlovi | 🟡 Spike 5 (CPU): taklif `gemma4:e4b` + `bge-m3` (ADR-010); RTX 3060 da `100% GPU`, 79–95 tok/s (2026-12-23); ekspert ball tasdig‘i kutilmoqda; model `.env` da beriladi |
| Connectorlar: OpenAlex, Crossref, arXiv (kalitsiz), Postgres kesh, DOI bo‘yicha birlashtirish (ADR-011) | ✅ amalga oshirilgan (real API testlari: `pytest -m live`) |
| Semantic Scholar | 🟡 kod bor, kalit bilan sinalmagan (kalitsiz 429) |
| Scopus | 🟡 faqat holat (`not_configured`); qidiruv kalit va obuna tasdiqlangach |
| So‘rov generatori (LLM tushunchalar → kod so‘rovlar) | ✅ amalga oshirilgan |
| PDF → Docling (worker image) → bo‘laklar (bo‘lim, sahifa) → FTS + pgvector → [n] iqtibosli javob | ✅ amalga oshirilgan; OCR o‘chiq; embedding `EMBEDDING_MODEL` bilan |
| Web: `/search`, `/documents` | ✅ amalga oshirilgan |
| Ma’lumotlar to‘plami: CSV/XLSX yuklash, tozalash hisoboti, maxfiylik tekshiruvi (ADR-013) | ✅ amalga oshirilgan |
| World Bank WDI: v2 + Data360 zaxirasi, Postgres kesh, provenance (ADR-013) | ✅ amalga oshirilgan (v2 ma’lumot endpointi sinov kunlari 502 — Data360 orqali ishlaydi; mamlakat nomi bo‘lmasa ISO3) |
| Ekonometrika: tavsifiy, korrelyatsiya, OLS, panel FE/RE + Hausman, ARIMA/ETS (ADR-012) | ✅ amalga oshirilgan; golden testlar: NIST Longley, Grunfeld (Baltagi) |
| SVG grafiklar (matplotlib, server tomonida) | ✅ amalga oshirilgan |
| AI tahlil yordamchisi: JSON reja → hisob → sharh → raqam tekshiruvi | ✅ amalga oshirilgan; `gemma4:e4b` bilan bir martalik qo‘lda sinov (CPU), CI da kichik model |
| Web: `/analysis` | ✅ amalga oshirilgan |
| SIAT (stat.uz): katalog qidiruvi, ko‘rsatkich importi (hudud × davr), Postgres kesh + stale-if-error, CC BY 4.0 provenance (ADR-019) | ✅ amalga oshirilgan: backend (`/api/datasets/siat*`, testlar + live test) va web («Ma’lumot tahlili» sahifasidagi SIAT bloki, Playwright `16-siat-import`). AI promptlari va web ustun tanlovi `siat_<id>` ustunining ma’nosini (agentlik metama’lumoti) ko‘rsatadi. Oflayn: `warm_cache.py` katalog va namoyish ko‘rsatkichlarini keshlaydi; API tarmoqsiz holatda import keshdan ishladi (`docs/audit/logs/2026-12-23-siat-offline/`). Namoyish fayllari `scripts/make_demo_data.py` bilan (ADR-015), parser umumiy |
| Manbalar kutubxonasi, Crossref bilan boyitish, APA 7 / GOST R 7.0.100-2018 (ADR-014) | ✅ amalga oshirilgan |
| DOCX hisobot: jadval, grafik (PNG), AI sharhi, bibliografiya (ADR-014) | ✅ amalga oshirilgan; LibreOffice da tekshirilgan (CI `reports`), MS Word da sinalmagan |
| AI adabiyotlar sharhi: tanlangan manbalar annotatsiyasi → [n] iqtiboslar → tekshiruv | ✅ amalga oshirilgan (oddiy funksiya, LangGraph emas); `gemma4:e4b` bilan bir martalik qo‘lda sinov (CPU, ~15 daqiqa) |
| Web: `/reports` (kutubxona, sharh, hisobot) | ✅ amalga oshirilgan |
| Namoyish: 4 ssenariy skripti, o‘zbekcha qo‘llanma, noutbuk va namoyish kuni ro‘yxatlari | ✅ amalga oshirilgan (`scripts/demo_scenarios.py`, `docs/user-guide/`) |
| Mavzu yordamchisi (A1): OpenAlex yillik nashrlar soni (`group_by`, joriy yil «to‘liq emas»), eng ko‘p iqtibos olgan ishlar → [n] iqtibosli 3–5 mavzu → tekshiruv | ✅ amalga oshirilgan; o‘sish foizi kodda hisoblanadi. OpenAlex dan ma’lumot olish jonli tekshirilgan; mavzu matni lokal `gemma4:e4b` (CPU) bilan 2026-12-20 dagi ikki qabul sinovida 6 marta (2×3) yozilgan va har safar tekshiruvdan o‘tgan |
| Metodologiya (A5) va gipotezalar (A6): usullar katalogi (Crossref da tekshirilgan DOI), LLM faqat id/ustun tanlaydi, H0/H1 va parametrlar kodda | ✅ amalga oshirilgan; katalogdagi 4 usul EconoAI da hisoblanmaydi (birlik ildiz, kointegratsiya, VAR/Granger, DiD) — UI da shunday ko‘rsatiladi. Compose stekida `gemma4:e4b` (CPU) bilan namoyish 4-ssenariysida 6 marta o‘tgan |
| Gipoteza testi: vosita (OLS/panel) → koeffitsiyent ishorasi va p-qiymat bo‘yicha deterministik xulosa (panelda FE/RE — Hausman) | ✅ amalga oshirilgan (AI ishtirok etmaydi); compose stekidagi smoke sinovida tekshirilgan; panel testida vaqt effektlari ixtiyoriy (`time_effects`, veb UI da tugma yo‘q) |
| Dalilga asoslangan tavsiyalar (B10): hisob natijasi [R] + saqlangan manbalar [n] → har bir band dalil bilan → tekshiruv | ✅ amalga oshirilgan; `gemma4:e4b` (CPU) bilan 6 marta: birinchi qabul sinovida 1 marta tekshiruv ogohlantirishi (son yozuvi, iqtibossiz xatboshi), PR #11 tuzatishlaridan keyin 3/3 toza |
| Chuqur tadqiqot (Deep Research): LangGraph grafi (`app/research/deep/`), `research_runs` (migratsiya `0008`), worker vazifasi `deep_research`, DOCX bo‘lim turi `research` (ADR-016) | ✅ amalga oshirilgan; soxta LLM bilan testlangan; lokal `gemma4:e4b` (CPU) bilan 6 marta yakunlangan: birinchi qabul sinovida 2 marta qismlar tekshiruvdan o‘tmagan, PR #11 dan keyin 3/3 `ok`. Model birinchi qoralamada hali ham 1–2 qismda qoidani buzadi, revise raundi tuzatadi |
| Web: `/research` — «Mavzu», «Metodologiya va gipoteza», «Tavsiyalar», «Chuqur tadqiqot» tablari | ✅ amalga oshirilgan (PR #8, #9). Chuqur tadqiqot backend’i haqiqiy lokal model bilan namoyish ssenariysi 4 da sinalgan; tabning brauzer e2e testi navbatga qo‘yish va o‘chirishni tekshiradi (natija kutilmaydi) |
| Namoyish 4-senariysi «Tadqiqot yordamchisi» (`--deep` bilan chuqur tadqiqot ham) | ✅ qabul mezoni (3 marta ketma-ket) bajarilgan: PR #11 dan keyin 3/3, 0 ogohlantirish, 0 xato (`docs/audit/logs/2026-12-20-warnfix-demo-x3-b3f4c45.log`); avvalgi sinovda 3/3 o‘tgan, 3 ogohlantirish bilan. Faqat CPU |
| Brauzer e2e: Playwright, 9 test — kirish, navigatsiya, tahlil, metodologiya, qidiruv, AI suhbat, chuqur tadqiqot (ADR-017) | ✅ amalga oshirilgan; CI compose e2e joblarida va lokal stekda 9/9 |
| Oflayn namoyish: connector keshi stale-if-error (30 kun, natijada «keshdan» belgisi va olingan sana), `scripts/warm_cache.py`, `docs/user-guide/namoyish-kuni.md` | ✅ amalga oshirilgan; tarmoq uzilganda keshdan javob berish sandboxda tekshirilgan (`logs/2026-12-20-offline-check.log`); noutbukda Wi‑Fi o‘chirilgan holat sinalmagan |
| Hausman bo‘yicha `preferred_model` (FE/RE), sharh va tavsiyalar shu modelga tayanadi | ✅ amalga oshirilgan (6-bosqich) |

Quyidagi bo‘limlar **maqsadli** arxitekturani tasvirlaydi; amalga oshirilganlari yuqoridagi jadvalda.

---

## 1. Tasdiqlangan qarorlar

| # | Qaror | ADR |
|---|---|---|
| 1 | MVP da Go backend **ishlatilmaydi** | ADR-001 |
| 2 | Frontend: Next.js + TypeScript | ADR-001 |
| 3 | Backend: Python 3.11 + FastAPI (yagona backend) | ADR-001 |
| 4 | AI provayderi almashtiriladigan: Ollama (lokal) va tashqi API lar bitta qatlamdan | ADR-002 |
| 5 | PostgreSQL + pgvector (imkon qadar) | ADR-003 |
| 6 | Redis — faqat zarur joyda; MVP da Postgres asosidagi navbat | ADR-004 |
| 7 | LangGraph — faqat real ko‘p bosqichli workflow uchun | ADR-005 |
| 8 | Scopus — alohida connector; ruxsatsiz mock natija haqiqiy deb ko‘rsatilmaydi | ADR-006 |
| 9 | Avval lokal namoyish, keyin serverga ko‘chirish imkoniyati | ADR-007 |

---

## 2. Umumiy ko‘rinish

```mermaid
flowchart LR
    U[Foydalanuvchi<br/>brauzer] --> W[web<br/>Next.js + TS]
    W -->|REST + SSE<br/>/api/* runtime proxy| A[api<br/>FastAPI]
    A --> PG[(PostgreSQL<br/>+ pgvector)]
    A --> FS[(Fayl ombori<br/>lokal volume)]
    A -->|job yozadi| PG
    WK[worker<br/>Python, api bilan bir kod] -->|job oladi<br/>SKIP LOCKED| PG
    WK --> FS
    A --> LLM[LLM qatlami]
    WK --> LLM
    LLM --> OL[Ollama<br/>lokal]
    LLM --> EXT[Tashqi API<br/>OpenAI-mos / Anthropic / ...]
    WK --> CON[Connectorlar]
    A --> CON
    CON --> OA[OpenAlex]
    CON --> CR[Crossref]
    CON --> SS[Semantic Scholar]
    CON --> AX[arXiv]
    CON --> SC[Scopus<br/>ruxsat bo‘lsa]
    CON --> SI[SIAT stat.uz]
    CON --> WB[World Bank / IMF / CBU]
    CON -.P1.-> SX[SearXNG]
```

**Servislar (Docker Compose):**

| Servis | Image / kod | Majburiy | Izoh |
|---|---|---|---|
| `web` | `apps/web` | ha | Next.js; `/api/*` so‘rovlarini `src/app/api/[...path]/route.ts` orqali `API_INTERNAL_URL` ga yo‘naltiradi — ishga tushish vaqtida, CORS kerak emas (ADR-008) |
| `api` | `services/api` | ha | FastAPI, HTTP + SSE |
| `worker` | `services/api` (boshqa entrypoint) | ha | uzoq vazifalar: Docling parse, embedding, tahlil, hisobot, deep research |
| `postgres` | `pgvector/pgvector:pg16` | ha | ma’lumotlar + vektorlar + job navbati |
| `ollama` | `ollama/ollama` | yo‘q (profile `ollama`, CPU) | Ollama hostda native o‘rnatilgan bo‘lsa, kerak emas (GPU uchun tavsiya) |
| `searxng` | `searxng/searxng` | yo‘q (profile `search`, P1, ⏳ hali qo‘shilmagan) | o‘zgartirilmagan (AGPL) |
| `caddy` | `caddy` | yo‘q (profile `server`, ⏳ hali qo‘shilmagan) | faqat serverga joylashda HTTPS reverse proxy |

---

## 3. Repozitoriy tuzilmasi

```
econoai/
├── CLAUDE.md · README.md · docker-compose.yml · .env.example · .gitignore
├── .github/workflows/ci.yml           # backend (pgvector bilan), frontend, golden, compose e2e (live API testlarsiz)
├── apps/web/                          # Next.js + TypeScript
│   └── src/
│       ├── app/                       # sahifalar: chat, qidiruv, hujjatlar, ma’lumotlar, hisobotlar
│       ├── components/                # UI; manba belgisi (SourceBadge) shu yerda
│       ├── lib/api.ts                 # backend klienti (hozir qo‘lda yozilgan; OpenAPI dan generatsiya — keyin)
│       └── i18n/uz.ts                 # barcha UI matnlari o‘zbekcha
├── services/api/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py                    # FastAPI
│   │   ├── worker.py                  # job worker entrypoint
│   │   ├── core/                      # config (pydantic-settings), auth, logging, errors
│   │   ├── db/                        # SQLAlchemy modellar, Alembic migratsiyalar
│   │   ├── jobs/                      # Postgres navbati (ADR-004)
│   │   ├── storage/                   # Storage interfeysi (ADR-024): LocalStorage; S3Storage keyin
│   │   ├── llm/                       # ADR-002: provider interfeysi, adapterlar, routing, promptlar/uz
│   │   ├── connectors/
│   │   │   ├── academic/              # base.py, openalex.py, crossref.py, semantic_scholar.py, arxiv.py, scopus.py
│   │   │   └── data/                  # siat.py (P0), worldbank.py (P0), cbu.py (P1), imf_sdmx.py (P1)
│   │   ├── research/                  # mavzu, metodologiya va usullar katalogi, tavsiyalar; deep/ — LangGraph (ADR-005, ADR-016)
│   │   ├── documents/                 # Docling parse, chunking, embedding, RAG
│   │   ├── analysis/                  # tools: descriptive, correlation, ols, panel, timeseries, forecast, charts
│   │   ├── citations/                 # CSL formatlash (APA, GOST)
│   │   ├── reports/                   # DOCX generatsiya
│   │   └── api/                       # routerlar: auth, chat, search, documents, datasets, analyses, reports, system
│   └── tests/
│       ├── unit/                      # tarmoqsiz, CI da
│       ├── integration/               # Postgres bilan
│       ├── live/                      # haqiqiy API (kalit bo‘lsa), CI da o‘chirilgan
│       ├── golden/                    # ekonometrik natijalar etalon bilan
│       └── fixtures/                  # FAQAT testlar uchun soxta javoblar
├── docs/{audit,architecture,decisions,user-guide-uz}
└── samples/                           # litsenziyasi aniq namunaviy datasetlar (UI da "namuna" belgisi bilan)
```

---

## 4. LLM provayder qatlami (ADR-002)

### 4.1 Maqsad
Bitta konfiguratsiya orqali Ollama (lokal) yoki istalgan tashqi API ga o‘tish; kod ichida provayder nomi yozilmaydi.

### 4.2 Interfeys
```python
class LLMProvider(Protocol):
    name: str
    capabilities: Capabilities          # tools, streaming, json_mode, vision, max_context

    async def chat(self, messages: list[Message], *, tools: list[ToolSpec] | None = None,
                   temperature: float = 0.2, max_tokens: int | None = None) -> ChatResult: ...
    def stream(self, messages: list[Message], **kw) -> AsyncIterator[ChatChunk]: ...

class EmbeddingProvider(Protocol):
    name: str
    model: str
    dimension: int
    async def embed(self, texts: list[str]) -> list[list[float]]: ...
```

### 4.3 Adapterlar
| Adapter | Qamrab oladi | MVP |
|---|---|---|
| `openai_compat` | Ollama (`/v1` OpenAI-mos endpoint), OpenAI, vLLM, LM Studio, OpenRouter, Gemini OpenAI-mos endpointi va boshqalar | **ha** |
| `anthropic` | Anthropic Messages API (native tool use) | ha |
| boshqa native | kerak bo‘lsa keyin | yo‘q |

Ikkita adapter ko‘pchilik provayderni qoplaydi. Muqobil — LiteLLM kutubxonasi; spike da baholanadi
(afzalligi: 100+ provayder; kamchiligi: katta qo‘shimcha dependency). Default — o‘zimizning yupqa qatlam.

### 4.4 Vazifa bo‘yicha marshrutlash
Konfiguratsiya (env yoki `llm.yaml`):

```yaml
profiles:
  local:   { adapter: openai_compat, base_url: http://host.docker.internal:11434/v1, model: <tanlanadi> }
  cloud:   { adapter: anthropic | openai_compat, model: <tanlanadi>, api_key_env: LLM_CLOUD_API_KEY }
tasks:
  chat:        cloud     # o‘zbekcha sifat muhim
  extraction:  local     # tuzilgan ma’lumot ajratish
  query_gen:   cloud
  embeddings:  local
privacy:
  confidential_documents: local   # "maxfiy" belgili hujjat faqat lokal modelga boradi
```

- Har bir so‘rov log ga provayder, model, token, vaqt bilan yoziladi (Langfuse — keyin).
- Ishga tushishda `GET /api/system/status` har profil uchun: `ok | unreachable | not_configured`.
- Tool-calling ni qo‘llamaydigan model tool talab qiladigan vazifaga tayinlansa — ishga tushishda xato (yashirin degradatsiya yo‘q).

### 4.5 Embeddinglar
- pgvector ustuni o‘lchami modelga bog‘liq. Har chunk bilan `embedding_model` saqlanadi; model almashsa — qayta indekslash buyrug‘i.
- Spike 5 natijasi: `bge-m3` (1024 o‘lcham, MIT) — o‘zbekcha so‘rov → uz/ru/en matnlarda recall@1 = 1.0 (ADR-010).

### 4.6 Lokal cheklov (RTX 3060, 6 GB VRAM)
Taxminan 4–9B modellar (4-bit kvantlash). Spike 5 (30 ta o‘zbekcha savol, CPU da) natijasi: `gemma4:e4b` > `qwen3.5:9b` > `qwen3.5:4b` (ADR-010).
`gemma4:e4b` RTX 3060 Laptop (6 GB) da `num_ctx` 8192 bilan to‘liq GPU da ishladi: `ollama ps` → `100% GPU`,
`nvidia-smi` → 4706/6144 MiB band (2026-12-23). Embedding modeli (`EMBEDDING_MODEL`) yoqilgan holda sinalmagan. Tashqi modellar bilan solishtirish — kalit olingach; keyin `tasks` xaritasi to‘ldiriladi.

---

## 5. Connectorlar va ma’lumot kelib chiqishi (ADR-006)

### 5.1 Umumiy kontrakt
```python
class AcademicConnector(Protocol):
    source: Literal["openalex", "crossref", "semantic_scholar", "arxiv", "scopus"]
    async def status(self) -> ConnectorStatus: ...        # not_configured | ok | unauthorized | rate_limited | unavailable | error
    async def search(self, q: SearchQuery) -> SearchPage: ...
    async def get_work(self, id: str) -> Work | None: ...

class Work(BaseModel):
    title: str; authors: list[Author]; year: int | None; venue: str | None
    doi: str | None; url: str | None; abstract: str | None
    provenance: Provenance

class Provenance(BaseModel):
    source: str                 # qaysi API
    retrieved_at: datetime
    request_id: str | None
    is_sample: bool = False     # True faqat samples/ dan kelsa
```

**Qoida:** UI har bir natijada `provenance.source` belgisini ko‘rsatadi. `is_sample=True` bo‘lsa — sariq "NAMUNA" belgisi.
Production kod yo‘llarida fixture/mock import qilinmaydi (CI dagi lint qoidasi bilan tekshiriladi).

### 5.2 Scopus connector
- Konfiguratsiya: `SCOPUS_API_KEY`, ixtiyoriy `SCOPUS_INSTTOKEN`. Bo‘sh bo‘lsa — status `not_configured` (so‘rov yuborilmaydi).
- Spike da tasdiqlangan javoblar: kalitsiz → 401 `AUTHENTICATION_ERROR`; noto‘g‘ri kalit → 401 `APIKEY_INVALID`. Ikkalasi → status `unauthorized`, UI da sababi bilan.
- `not_configured` holatda: Scopus qidiruvlarda **ishtirok etmaydi**, UI da "Scopus ulanmagan" yoziladi. Hech qanday namuna natija qaytarilmaydi.
- Ishlatiladigan API lar (ruxsat bo‘lsa): Scopus Search, Abstract Retrieval, Serial Title (`view=CITESCORE`).
- CiteScore ko‘rsatilsa — Scopus sarlavha sahifasiga havola (Elsevier talabi).
- Javoblar keshlanadi (Postgres), Elsevier kvotalari hurmat qilinadi.
- Testlar: `tests/unit` — fixture bilan (faqat parser tekshiruvi); `tests/live/test_scopus.py` — haqiqiy kalit bilan, aks holda `skip`.
- Scraping yo‘q.

### 5.3 Qidiruv so‘rovi generatori
Kirish: o‘zbekcha savol → LLM tushunchalar va sinonimlarni ajratadi (tuzilgan JSON) → deterministik kod so‘rovlarni yig‘adi:
- Scopus sintaksisi (`TITLE-ABS-KEY(...) AND PUBYEAR > ... AND SUBJAREA(ECON)`) — **matn sifatida** ko‘rsatiladi, foydalanuvchi nusxalab Scopus da ishlatishi mumkin; UI da "bu so‘rov matni, natija emas".
- OpenAlex / Crossref / Semantic Scholar / arXiv filtrlari — darhol bajariladi.
LLM to‘g‘ridan-to‘g‘ri so‘rov sintaksisini yozmaydi — sintaksis xatolari kod darajasida oldini olinadi.

### 5.4 Iqtisodiy ma’lumot connectorlari
Spike natijasi bo‘yicha:

| Connector | Ustuvorlik | Spike topilmasi | Talab |
|---|---|---|---|
| `siat` (api.siat.stat.uz) | **P0** | 3277 ko‘rsatkich, uz/uzc/ru/en, JSON | ✅ backend: `app/datasources/siat.py` + `siat_service.py` (katalog keshi, import, stale-if-error); litsenziya CC BY 4.0 — portal e’loni (ADR-015, ADR-019); web: SIAT bloki (`DataSources.tsx`) |
| `worldbank` | P0 | beqaror (502/timeout/200) | Postgres keshi, qayta urinish, Data360 zaxirasi; namoyish uchun oldindan kesh |
| `cbu` | P1 | valyuta kurslari JSON ishlaydi | kunlik kesh |
| `imf_sdmx` (api.imf.org) | P1 | yangi SDMX API ishlaydi; eski API lar yopiq | — |

Akademik manbalar ustuvorligi (spike 01): OpenAlex **P0 asosiy** · Crossref P0 (1 so‘rov/s, HTML tozalash) · Semantic Scholar P1 (API kalit kerak) · arXiv P2 (`econ.*`/`q-fin.*` filtri bilan).

---

## 6. Hujjatlar va RAG
1. Yuklash → `files` jadvali + lokal ombor → `parse_document` job.
2. Worker: Docling (`onnxruntime` aniq o‘rnatiladi; OCR: RapidOCR default, Tesseract `uzb`/`uzb_cyrl` — sinovdan keyin) → struktura (sarlavha, jadval, sahifa raqami) → chunking (bo‘lim chegarasida) → embedding → `chunks` (pgvector).
3. Savol: vektor + to‘liq matn (Postgres FTS) gibrid qidiruv → LLM javob, har da’vo `[hujjat, sahifa]` iqtibosi bilan.
4. Jadval → dataset: o‘nlik vergul / bo‘sh joyli minglik (`14 154,60`) parseri, birlashtirilgan kataklarni tozalash. Rasm sifatidagi jadvallar — UI da ogohlantirish.
5. Skanerlangan hujjatlar MVP da "beta": spike da o‘zbekcha o‘/g‘ li so‘zlarni OCR atigi 29–39% to‘g‘ri tanidi.
6. PaperQA2 — spike: agar o‘zbekcha javob va bizning saqlash qatlami bilan moslashsa, 3-qadamni almashtiradi; aks holda o‘z RAG.

---

## 7. Ma’lumot tahlili va ekonometrika
- LLM **kod yozmaydi**. `analysis/tools/` da pydantic sxemali vositalar ro‘yxati:
  `describe`, `clean`, `correlate`, `ols`, `panel_fe_re` (linearmodels), `iv_2sls`, `adf_test`, `arima_forecast`, `ets_forecast`, `var_granger` (P2), `chart`.
- Har vosita natijasi: jadval (JSON), grafik (Plotly JSON), qisqa matnli xulosa uchun raqamlar. LLM faqat shu raqamlarni sharhlaydi.
- Golden testlar (spike 03 da 9/9 o‘tdi): NIST StRD Longley, Grunfeld FE/RE/Pooled — CI ga kiritiladi; kutubxona versiyalari qat’iy belgilanadi (statsmodels 0.15 da API o‘zgarishlari bor).
- Prognoz natijasi doim naive bazaviy model bilan solishtirib ko‘rsatiladi.
- Natija `analyses` jadvalida saqlanadi → hisobotga qo‘shiladi.

## 8. Agent oqimi (ADR-005, ADR-016)
| Oqim | Usul |
|---|---|
| Chat + vosita chaqirish (qidiruv, tahlil, hujjat savoli) | oddiy tool-calling sikli, o‘z kodimiz (~100 qator) |
| Adabiyotlar sharhi (`app/references/review.py`) | **oddiy funksiya** (LangGraph emas): bitta LLM chaqiruvi → kod tekshiruvi |
| Mavzu, metodologiya/gipoteza, tavsiyalar (`app/research/*.py`) | oddiy funksiyalar: LLM tanlaydi yoki matn yozadi, kod hisoblaydi va tekshiradi |
| Chuqur tadqiqot (`app/research/deep/`) | **LangGraph** `StateGraph`, fon vazifasida (pastda) |
| Hisobot generatsiyasi | oddiy ketma-ket funksiyalar |

LangGraph faqat `services/api/app/research/deep/` ichida import qilinadi; API va hisobot moduli uni yuklamaydi
(graf faqat worker vazifasi ichida import qilinadi). `open_deep_research` kodi ko‘chirilmadi (ADR-016).

**Chuqur tadqiqot grafi** (`app/research/deep/graph.py`):

```mermaid
flowchart LR
    S((start)) --> plan --> search --> write --> synthesize --> check
    check -- "o‘tmagan qism bor, raund 2 dan kam" --> revise --> check
    check -- "hammasi o‘tdi yoki 2 raund tugadi" --> assemble --> E((end))
```

| Tugun | Nima qiladi |
|---|---|
| `plan` | LLM savolni 2–4 kichik savolga bo‘ladi va mavzuni ajratadi (JSON: `subject`, `subject_en`, o‘zbekcha savol + inglizcha `search_text`); Pydantic bilan tekshiriladi, xato bo‘lsa bitta tuzatish so‘rovi, yana xato — o‘zbekcha xabar bilan to‘xtaydi |
| `search` | har bir kichik savol uchun `run_search` (yoqilgan connectorlar, Postgres kesh); mavzuning o‘zi alohida ham qidiriladi; hudud so‘ralsa, SIAT ko‘rsatkichlari jadvali tuziladi (ADR-040); faqat annotatsiyasi bor va mavzuni tilga olgan ishlar, DOI yoki sarlavha+yil bo‘yicha takrorsiz, har savolga ≤5 ta, umumiy raqamlash `[1..n]`. Manba topilmagan kichik savol bo‘limsiz qoladi (ogohlantirish) |
| `write` | har bir kichik savol uchun bo‘lim — faqat o‘sha savolga berilgan manbalar raqamlari bilan |
| `synthesize` | kirish va xulosa (ular ham manbaga ishora qilishi shart) |
| `check` | har bir qism `check_review` bilan: ro‘yxatda yo‘q `[n]`, manbasiz xatboshi, annotatsiyada yo‘q raqam; qismga berilmagan manbaga ishora ham xato |
| `revise` | faqat o‘tmagan qismlar, aniq kamchiliklar ro‘yxati bilan; kamchilik ko‘paygan variant qabul qilinmaydi; eng ko‘pi 2 raund |
| `assemble` | natija JSON; 2 raunddan keyin ham o‘tmagan qism `check.ok: false` bilan qoladi — «tasdiqlangan» deb ko‘rsatilmaydi |

- LLM raqam hisoblamaydi: matndagi raqamlar faqat manbalar bilan solishtiriladi, topilmagani belgilanadi (qoida 10).
- **LangSmith tracing o‘chiq:** graf `tracing_context(enabled=False)` ichida ishlaydi, `LANGSMITH_*`/`LANGCHAIN_*`
  o‘zgaruvchilari `.env.example` va compose’da yo‘q; savol va manbalar tracing xizmatiga yuborilmaydi (test bilan tekshiriladi).
  Checkpointer va LangGraph Platform ishlatilmaydi.
- **Heartbeat:** har bir LLM chaqiruvi va qidiruvdan keyin `tick()` vazifaning `jobs.locked_at` ini yangilaydi — sekin lokal
  modeldagi uzoq jarayon «osilib qolgan» deb qayta navbatga qo‘yilmaydi. Har bir tugundan keyin `research_runs.progress` yoziladi.
- Limitlar (lokal model sekin): ≤4 kichik savol, ≤5 manba/savol, ≤2 revise; bo‘lim va sintez ≤900 token.
  Token chegarasiga yetgan javob «uzilgan» deb belgilanadi (tekshiruvdan o‘tmaydi, qayta yoziladi; oxirida oxirgi
  to‘liq gapgacha qisqartiriladi va ogohlantirish qo‘shiladi). Model qayta yozgan sarlavha olib tashlanadi.
- Holat: soxta LLM va soxta qidiruv bilan testlangan; lokal `gemma4:e4b` (CPU) bilan namoyish skriptida 2 marta
  boshidan oxirigacha ishlagan (26–46 daqiqa) — `docs/audit/2026-12-19-stage5-verification.md`.

## 9. Fon vazifalari (ADR-004)
- `jobs` jadvali: `id, type, payload, status, attempts, run_after, locked_at, result, error`.
- Worker: `SELECT … FOR UPDATE SKIP LOCKED`; qayta urinish, timeout.
- Frontend holatni SSE orqali oladi (chuqur tadqiqot — `GET /api/research/deep/{id}` ni so‘rab turadi).
- Vazifa turlari: `ping` (diagnostika), `parse_document` (Docling), `deep_research` (ADR-016).
- `deep_research`: `POST /api/research/deep` `research_runs` yozuvini va vazifani bitta tranzaksiyada yaratadi;
  `max_attempts=1` (LLM jarayonini takrorlash qimmat — foydalanuvchi yangi so‘rov yuboradi). Worker runtime va connectorlarni
  sozlamalardan quradi, holatni `running` → `done`/`failed` ga o‘tkazadi, xatoda o‘zbekcha `error` yozadi (vazifa qayta
  urinilmaydi). Ish paytida yozuv o‘chirilsa, vazifa jim tugaydi. Heartbeat — 8-bo‘limda.
- Cheklov: worker bitta oqimda — uzoq chuqur tadqiqot yoki katta PDF paytida boshqa vazifalar navbatda kutadi.
- Redis qo‘shiladigan holatlar (MVP dan keyin): bir nechta worker va yuqori yuklama, rate-limit, kesh.

## 10. Ma’lumotlar modeli (asosiy jadvallar)
`users`, `projects`, `conversations`, `messages`, `files`, `documents`, `chunks (vector)`, `datasets`, `analyses`,
`works` (akademik natijalar keshi, provenance bilan), `reports`, `jobs`, `llm_calls` (log).

Amalda (Alembic `0001`–`0008`): `jobs`, `worker_heartbeats`, `users`, `user_sessions`, `conversations`, `messages`,
`connector_cache`, `documents`, `document_chunks`, `datasets`, `analysis_runs` (`origin`: `manual`, `assistant` yoki
`hypothesis` — gipoteza testi), `saved_works`, `research_runs`.

**`research_runs`** (migratsiya `0008`, ADR-016):

| Ustun | Ma’nosi |
|---|---|
| `id` (UUID), `user_id` | egasi; foydalanuvchi o‘chirilsa — kaskad |
| `question` | tadqiqot savoli (10–1000 belgi) |
| `status` | `queued · running · done · failed` (CHECK) |
| `progress` (JSONB) | `{node, next, completed, sub_questions, sources, sections, revision_round, failing_parts}` — har tugundan keyin |
| `result` (JSONB) | `question`, `sub_questions`, `parts` (kirish, bo‘limlar, xulosa — har birida `check`), `sources` (`n`, `work` o‘z `provenance` i bilan), `text`, `check`, `searches`, `warnings`, `llm` |
| `error` | o‘zbekcha xato xabari |
| `created_at`, `updated_at` | indeks `(user_id, created_at)` |

## 11. API (asosiy endpointlar)
| Endpoint | Vazifa |
|---|---|
| `POST /api/auth/login`, `/logout` | sessiya (httpOnly cookie) |
| `POST /api/chat/{conversation_id}/messages` (SSE) | chat oqimi |
| `POST /api/search/query-builder` | so‘rov generatori (matn + filtrlar) |
| `POST /api/search` | akademik qidiruv (manbalar tanlovi bilan) |
| `POST /api/files`, `GET /api/documents/{id}` | yuklash, parse holati |
| `POST /api/documents/{id}/ask` | hujjat bo‘yicha savol |
| `POST /api/datasets`, `POST /api/analyses` | ma’lumot va tahlil |
| `GET/POST /api/library`, `POST /api/library/doi`, `POST /api/library/review` (SSE) | kutubxona, iqtiboslar, adabiyotlar sharhi |
| `POST /api/reports/docx` | DOCX hisobot (saqlanmaydi, darhol yuklab olinadi) |
| `POST /api/research/topics` (SSE) | mavzu takliflari: OpenAlex trendi va manbalar asosida |
| `GET /api/research/methods`, `POST /api/research/methodology` (`/stream` — SSE, web UI) | usullar katalogi; usul, tadqiqot savollari va gipotezalar |
| `POST /api/research/hypotheses/test` | gipotezani haqiqiy hisob bilan tekshirish (deterministik xulosa) |
| `POST /api/research/recommendations` (SSE) | tahlil natijasi [R] va manbalar [n] asosida tavsiyalar |
| `POST /api/research/deep` | `{question}` → `201 {id, status}`; worker da `deep_research`. Maxfiy ma’lumotli savol — 422, bir foydalanuvchida ≤2 faol tadqiqot — 429, qidiruv manbalari yoqilmagan — 503 |
| `GET /api/research/deep`, `GET/DELETE /api/research/deep/{id}` | o‘z tadqiqotlari: ro‘yxat; `progress`, `result`, `error`; o‘chirish |
| `GET /api/jobs/{id}/events` (SSE) | vazifa holati |
| `GET /api/system/status` | LLM profillari va connectorlar holati |

## 12. Konfiguratsiya va maxfiylik
- Barcha sozlamalar env orqali (`pydantic-settings`); `.env` — `.gitignore` da, faqat `.env.example` commit qilinadi.
- Repozitoriy public: CI da secret scanning (gitleaks yoki GitHub secret scanning).
- Foydalanuvchi fayllari faqat lokal omborda; tashqi LLM ga yuborilishi `privacy` qoidasiga bo‘ysunadi.

## 13. Deploy (ADR-007)
**Lokal (namoyish):** `docker compose up -d --build --wait` → `http://localhost:3000` ✅ ishlaydi. Ollama hostda native (GPU uchun qulayroq) yoki `--profile ollama` (faqat CPU).
**Server (keyin):** xuddi shu compose + `--profile server` (Caddy, HTTPS — ⏳ hali qo‘shilmagan), `.env` farqi bilan. Kodda lokalga xos yo‘l yoki host yozilmaydi.
Zaxira: `pg_dump` + fayl ombori nusxasi skripti.
**Fayl ombori (ADR-024):** yuklangan hujjatlar va ma’lumotlar to‘plami fayllari faqat `app/storage/` dagi `Storage`
interfeysi orqali yoziladi, o‘qiladi va o‘chiriladi (`get_storage()`; `STORAGE_BACKEND=local`, sukut). `LocalStorage`
— `STORAGE_DIR/uploads/<uuid>.<ext>`, `STORAGE_DIR/datasets/<uuid>.csv` va `<uuid>.orig<ext>` (avvalgi joylashuv;
bazada to‘liq yo‘l saqlanadi). S3-mos backend keyin shu interfeys bilan ulanadi; uning kafolatlari (Docling uchun
vaqtinchalik lokal nusxa, o‘chirish, zaxira) ADR-024 da. Hozir S3 yo‘q.

## 14. Test strategiyasi
| Daraja | Nima | CI |
|---|---|---|
| unit | parserlar, so‘rov generatori, tahlil vositalari, LLM qatlami (soxta provayder bilan) | ha |
| integration | API + Postgres + worker (docker) | ha |
| golden | ekonometrik natijalar etalon bilan | ha |
| live | haqiqiy OpenAlex/Crossref/Scopus/LLM | yo‘q (qo‘lda, kalit bilan) |
| e2e | Playwright, 9 test (ADR-017); to‘liq namoyish ssenariylari — `scripts/demo_scenarios.py` | ha (compose e2e); demo skripti qo‘lda, haqiqiy model bilan |
| uz-eval | 30 ta o‘zbekcha savol, model solishtirish | qo‘lda |

## 15. Ochiq savollar holati

| # | Savol | Holat |
|---|---|---|
| 1 | Lokal model tanlovi va o‘zbekcha sifat | 🟡 CPU da sinaldi: `gemma4:e4b` eng yaxshi (dastlabki ball 4.17/5, ekspert tasdig‘i kerak); RTX 3060 da 79–95 tok/s, `100% GPU` (2026-12-23); bulut solishtiruvi yo‘q (ADR-010) |
| 2 | Embedding modeli (uz/ru/en) | ✅ `bge-m3` (recall@1 = 1.0, kichik to‘plam; ADR-010) |
| 3 | Docling — uz/kirill va skan PDF | ✅ raqamli PDF yaxshi; ⚠️ skan o‘zbekcha zaif; Tesseract — sizda |
| 4 | PaperQA2 va o‘z RAG | ⏳ LLM kerak — 05 dan keyin |
| 5 | LiteLLM va o‘z yupqa qatlami | ⏳ ochiq (default: o‘z qatlamimiz) |
| 6 | stat.uz API | ✅ SIAT API topildi va ishlaydi; ⚠️ foydalanish shartlari aniqlanmagan |
| 7 | Scopus ruxsati | ⏳ tashqi (kutubxona) |
| 8 | Akademik API lar | ✅ OpenAlex asosiy; S2 uchun kalit kerak |
| 9 | Ekonometrika aniqligi | ✅ 9/9 golden test |
