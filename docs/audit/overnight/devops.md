# Overnight sprint — Team F (DevOps va xavfsizlik) hisoboti

- Branch: `overnight/devops`; worktree: `/home/user/ov-devops`.
- Test bazasi: `econoai_test_devops` (alohida test konteyneri, `localhost:5432`).
- Ishlayotgan `econoai` stekiga, uning bazasiga va Ollama ga **hech qanday** so‘rov yuborilmadi; konteynerlar
  to‘xtatilmadi va qayta qurilmadi.
- Faqat o‘qish buyruqlari ishlatildi: `docker ps`, `docker logs`, `docker image inspect`,
  `docker compose config` (faqat render).

## 1. Commitlar

- Boshlang‘ich commit: `07148cd` (develop).
- Yakuniy commit: ushbu hisobot commiti; oxirgi kod commiti `085d6e2`.

| SHA | Nima |
|---|---|
| `3c68959` | Logging: request id, oxirgi chiziq 500 handler, httpx URL loglarida maxfiy parametrlar yo‘q |
| `72ce4a8` | Worker: uzun vazifa davomida heartbeat, `max_attempts` ni hurmat qiluvchi crash-recovery |
| `7aab93c` | Compose: worker healthcheck, postgres/pgvector va ollama image pin |
| `a701c4c` | System API: `/api/jobs/{id}` faqat diagnostik `ping`; kutilayotgan worker-check qayta ishlatiladi |
| `10a9cb5` | Auth: noma’lum email ham bloklanadi (enumeration yo‘q); noto‘g‘ri taklif kodi limiti |
| `e3ff50d` | API: JSON body 10 MB limiti; serverda API docs yo‘q; Secure cookie ogohlantirishi |
| `4be250d` | LLM: birinchi token kutish muddati va oqim «qotishi» muddati alohida |
| `b6f10a5` | API: mijoz javobdan oldin uzilsa, endpoint (va Ollama generatsiyasi) bekor qilinadi |
| `6b5d049` | Namoyish noutbuki: `OLLAMA_NUM_PARALLEL=1`, timeoutlar `.env` da, Ollama port ogohlantirishi |
| `fb19b75` | `backup.py` Python 3.10 da ishlaydi; `bench_llm` env proxy ishlatmaydi |
| `bab8f42` | CLI: `set-password` (bloklashni oladi, sessiyalarni yopadi) |
| `0e70a9d` | Backup qo‘llanmasi: restore avval o‘chiradi, create izchilligi, Python 3.10 |
| `542343f` | Test: ro‘yxatda bo‘lmagan har endpoint login talab qiladi; admin endpointlar — admin roli |
| `165d816` | Test: logging testlari alembic `fileConfig` dan keyin ham barqaror |
| `2b8a5b4` | System API: LLM holatidagi model nomi va xato tafsiloti faqat tizimga kirganlarga |
| `e32047d` | API: validatsiya xatolari va standart 404/405 o‘zbekcha |
| `98bedcf` | Privacy: o‘nli kasr ichidagi raqamlar JSHSHIR/karta/hisob raqami deb topilmaydi |
| `085d6e2` | LLM: oqim qotishi ham `detail="ReadTimeout"` qaytaradi (research bilan kelishuv) |

## 2. Audit

### Ishlaydigan (dalil bilan)

**Migratsiyalar.**
- `alembic upgrade head` → `downgrade base` → `upgrade head` `econoai_test_devops` da xatosiz o‘tdi
  (0001…0008).
- `downgrade base` dan keyin faqat `alembic_version` jadvali qoldi.
- ORM va sxema solishtirildi (`alembic.autogenerate.compare_metadata`). Farq faqat ataylab ORM da yo‘q
  qoldirilgan `document_chunks.embedding/tsv` va `ix_document_chunks_tsv` (raw SQL bilan ishlatiladi).
  Haqiqiy drift yo‘q.

**Endpoint himoyasi.**
- Public endpointlar: health, auth (config/login/register/logout) va 4 ta system endpoint. Qolgan hammasi
  login talab qiladi.
- `/api/admin/*` hammasi `admin_user` orqali o‘tadi (`app/auth/deps.py:22`).
- Bu endi testda qotirilgan: `tests/unit/test_route_auth.py`.

**IDOR.** Barcha `{id}` resurslar `get_owned*` orqali egasi bilan tekshiriladi:
`app/chat/service.py:43`, `app/datasets/service.py:148`, `app/references/service.py:115`,
`app/research/deep/runs.py:79`, `app/analysis/runs.py:83`, `app/documents/service.py` (`get_owned`).

**Sessiya va parollar.**
- Parollar argon2id bilan xeshlanadi.
- Sessiya tokeni bazada faqat SHA-256 xeshi sifatida saqlanadi.
- Cookie: HttpOnly va SameSite=Lax.
- CSRF: Origin/Sec-Fetch-Site tekshiruvi (`app/core/csrf.py`).
- Bularning mavjud testlari o‘tdi.

**Konfiguratsiya.**
- `.env.example` da barcha kalit va parol qiymatlari bo‘sh.
- `.gitignore` quyidagilarni qamraydi: `.env`, `.env.*`, `*.key`, `*.pem`, `backups/`,
  `services/api/data/`.
- Defaultlar xavfsiz: `LLM_CLOUD_ENABLED=false`, `AUTH_COOKIE_SECURE=false` (lokal), ro‘yxatdan o‘tish yopiq,
  portlar faqat `127.0.0.1` da (`docker-compose.yml`).

**Git tarixi skaneri** (159 commit, `git log --all -p`, 3.7 MB):
- Kalit naqshlari topilmadi: `sk-`, `sk-ant-`, `AKIA`, `ghp_`, `github_pat_`, `xox?-`, `AIza`, `hf_`,
  `glpat-`, JWT, `BEGIN … PRIVATE KEY`.
- Qattiq yozilgan parollar, ichki IP/hostlar, `/home/<user>` yo‘llar, `.env`/dump/backup fayllari ham
  topilmadi.
- Topilganlar faqat test qiymatlari: `+998 90 123 45 67` (privacy testlari), `*@uni.uz` / `*@example.uz`
  test emaillari, `host.docker.internal`.
- Commit mualliflari: repozitoriy egasining GitHub noreply manzili va `noreply@anthropic.com`.
- `docs/audit/logs/*` da token, cookie yoki kalit yo‘q.

**Model nomlari.** Kodda model nomi qattiq yozilmagan (grep: faqat izohlar va hujjatlarda uchraydi).

**Upload.** Fayl turi kontent bo‘yicha aniqlanadi, hajm limiti oqim davomida tekshiriladi, DOCX uchun
ZIP-bomb himoyasi bor (`app/documents/service.py:78-97`, `app/api/documents.py:59-68`,
`app/api/datasets.py:51-60`).

**Stale-if-error kesh.**
- `app/connectors/cache.py` va `tests/integration/test_stale_cache.py` (6 test) mantiqan to‘g‘ri.
- `warm_cache.py` UI bilan bir xil endpointlar orqali keshlaydi.
- Jonli ishga tushirilmadi.

### Topilgan va tuzatilgan nuqsonlar (oldingi holat, file:line @07148cd)

1. **Kalitlar loglarga tushishi mumkin edi.**
   - Root logger INFO darajada edi (`app/core/logging.py:4-8`), httpx esa har so‘rov URL ini INFO da yozadi.
   - OpenAlex `api_key` va Crossref `mailto` query string da (`app/connectors/openalex.py:28-29`,
     `crossref.py:26`).
   - Stek logida `httpx: HTTP Request: …` qatorlari borligi tasdiqlandi. Hozir kalit sozlanmagani uchun
     maxfiy qiymat ko‘rinmadi.
2. **Poison job cheksiz qayta ishga tushardi.**
   - `requeue_stale` `max_attempts` ni hisobga olmasdi (`app/jobs/queue.py:93-102`).
   - Workerni o‘ldiradigan vazifa (masalan Docling OOM) abadiy navbatga qaytib, navbatni to‘sardi.
   - Urinishlar tugagach, hujjat `parsing` holatida, chuqur tadqiqot `running` holatida abadiy qolardi.
3. **Uzun vazifa paytida worker «ishlamayapti» ko‘rinardi.**
   - Heartbeat faqat vazifalar orasida yozilardi (`app/worker.py:57-62`), yangilik chegarasi
     `worker_heartbeat_fresh_seconds=30` (`app/core/config.py:28`).
   - Natijada 26 daqiqalik chuqur tadqiqot davomida `/api/system/status` `not_running` ko‘rsatardi.
   - Worker konteynerida healthcheck yo‘q edi.
4. **Anonim job o‘qish.**
   - `app/api/system.py:60-75` istalgan job natijasi va xatosini id bo‘yicha login siz qaytarardi.
   - `worker-check` (`:54-57`) anonim foydalanuvchiga cheksiz vazifa qo‘shishga imkon berardi.
5. **Account enumeration.**
   - N ta xatodan keyin faqat mavjud akkaunt 429 `locked` qaytarardi (`app/auth/service.py:101-113`), shu
     orqali qaysi email ro‘yxatda ekanini bilish mumkin edi.
   - Taklif kodi uchun urinish limiti yo‘q edi (`app/api/auth.py:68`).
6. **JSON body limiti yo‘q edi.** Butun body xotiraga o‘qilardi. `/api/docs`, `/api/openapi.json` va `/redoc`
   serverda ham ochiq edi (`app/main.py:26-28`).
7. **Tashlab ketilgan AI so‘rovi Ollama ni band qilib turardi** (Tech Lead regressiyasi, 4-bo‘limga qarang).
8. **Bitta 120 s read timeout ikki xil kutishni qamrardi**: birinchi token kutishini (navbat + model yuklash +
   prompt) ham, oqim qotishini ham (`app/llm/http.py:16-18`, `app/core/config.py:65`).
9. **`backup.py` Python 3.10 da yiqilardi**: `dt.UTC` ishlatilgan (`scripts/backup.py:105,118`). Zorin OS 17
   (Ubuntu 22.04) da `python3` — 3.10.
10. **`bench_llm.py` ikki kamchiligi:**
    - `urllib.request.urlopen` env dagi `HTTP_PROXY` ni ishlatadi (`scripts/bench_llm.py:80`);
    - `nvidia-smi` `[N/A]` qaytarsa `int()` yiqiladi (`:143-149`).
11. **Hujjatda xavfsizlik xatosi.** `docs/user-guide/namoyish-noutbuk.md:34-37` Ollama ni `0.0.0.0` ga ochishni
    tavsiya qilardi. Bu parolsiz API ni har qanday tarmoqda, jumladan namoyish Wi‑Fi ida ochib qo‘yadi.
12. **Parolni tiklash yo‘li yo‘q edi**: `app/cli.py` da faqat create/delete/set-role bor edi.
13. **Xato matnlari inglizcha edi** (QA topilmasi): 422 da pydantic «Field required», standart 404/405 ham
    inglizcha.
14. **Anonim `/api/system/llm` ortiqcha ma’lumot berardi** (QA topilmasi): model nomi va xato tafsiloti
    ko‘rinardi. Bulut provayderining 401 matni kalitning bir qismini qaytarishi mumkin.
15. **Privacy soxta topilma** (`app/llm/privacy.py:18`).
    - JSHSHIR naqshi o‘nli kasrning 14 xonali qismiga mos kelardi (masalan `17.52417965140541`).
    - Karta (16–19 xona, Luhn) va hisob raqami (20 xona) naqshlari ham kasrning butun yoki kasr qismiga mos
      kelishi mumkin edi.
    - Yangi 15 test holatidan 8 tasi tuzatishdan oldin yiqildi (test bilan tasdiqlandi).
    - Bunday topilma to‘plamni doimiy `confidential` qilib qo‘yadi.

### Kamchiliklar, lekin bu kecha tuzatilmadi (backlogda)

- ADR-007 dagi `--profile server` (Caddy, HTTPS) compose da **yo‘q** (`docker-compose.yml`).
- Resurs limitlari (`mem_limit`, `cpus`) yo‘q. Docling worker xotirani to‘ldirsa, Postgres va Ollama ham zarar
  ko‘radi. Noutbuk RAM hajmi noma’lum bo‘lgani uchun qiymat qo‘yilmadi.
- Rate limiting faqat auth da (in-process). AI endpointlar uchun per-user parallel limit yo‘q; faqat chuqur
  tadqiqotda bor (`MAX_ACTIVE_PER_USER=2`).
- Upload uchun per-user kvota yo‘q.
- `backup.py restore` avval o‘chiradi, avtomatik xavfsizlik zaxirasi yo‘q (hujjatlashtirildi).

## 3. Bajarilgan ishlar (nima va nega)

**Logging** (`app/core/logging.py`, yangi `app/core/request_id.py`):
- httpx va httpcore loglari WARNING darajasiga tushirildi.
- Root handlerlarda `api_key=`, `mailto=`, `token=` va `Bearer …` qiymatlari maskalanadi.
- Har so‘rovga `X-Request-ID` beriladi (xavfsiz formatdagi kiruvchi id saqlanadi); har log qatorida
  `[request_id]` bor.
- Ushlanmagan xato bir marta traceback bilan loglanadi; foydalanuvchiga o‘zbekcha xabar va xato kodi
  qaytadi.

**Worker** (`app/jobs/queue.py`, `app/jobs/handlers.py`, `app/worker.py`):
- `recover_stale`: urinish qolgan vazifa qayta navbatga qo‘yiladi; qolmagan vazifa `failed` bo‘ladi va
  `ON_FAILED` hook chaqiriladi.
- Hook hujjat yoki chuqur tadqiqot yozuvini o‘zbekcha xabar bilan `failed` qiladi. Tugagan yozuvlarga
  tegmaydi.
- Heartbeat thread har 10 s da yozadi: `worker_heartbeats`, joriy vazifaning `locked_at` (`touch`) va
  alive-fayl.
- Qayta ishga tushgan worker (konteynerda bir xil `hostname:pid`) o‘zi uzib qo‘ygan vazifani darhol tiklaydi.
- Loopdagi DB xatosi endi workerni yiqitmaydi: log yoziladi va 5 s pauza qilinadi.

**Compose:**
- Worker healthcheck: alive-fayl 60 s dan eski bo‘lmasligi kerak; DB ga so‘rov yubormaydi.
  `WORKER_ALIVE_FILE` muhit o‘zgaruvchisi bilan yoqiladi.
- Image pinlari:
  - `pgvector/pgvector:1.0.0-pg16` — testdagi pgvector 1.0.0 / PG 16.16 bilan bir xil;
  - `ollama/ollama:0.40.24` — `docs/audit/logs/2026-12-20-bench-cpu-no-gpu.log:3`; Docker Hub da tag
    borligi va sanasi API orqali tekshirildi.
- CI dagi postgres service image ham pin qilindi.
- `ollama` profiliga `OLLAMA_NUM_PARALLEL=1` va `OLLAMA_KEEP_ALIVE` qo‘shildi.
- `LLM_FIRST_TOKEN_TIMEOUT_SECONDS` va `LLM_READ_TIMEOUT_SECONDS` konteynerga uzatiladi.
- `services/api/.dockerignore` ga `data` qo‘shildi.
- `docker compose config --quiet` (va `--profile ollama`) — OK.

**System API:**
- `/api/jobs/{id}` faqat `type='ping'` vazifalarni ko‘rsatadi.
- worker-check kutilayotgan tekshiruv bo‘lsa, yangisini yaratmay o‘shani qaytaradi.
- `/api/system/llm` anonimga faqat holatni beradi (model va detail `null`); tizimga kirganga to‘liq
  ma’lumot.

**Auth** (`app/auth/throttle.py`):
- `UnknownEmailLockout`: noma’lum email ham DB lockout bilan bir xil qoida va bir xil xabar bilan bloklanadi.
- `AttemptLimiter`: noto‘g‘ri taklif kodi 15 daqiqada 10 marta; keyin 429 va `Retry-After`.
- Holat `app.state` da, bitta uvicorn jarayoni ichida saqlanadi. Restartda yo‘qoladi; bu faqat bloklash
  muddatini qisqartiradi.

**API:**
- `app/core/limits.py`: JSON body `REQUEST_MAX_BODY_MB` (10) dan katta bo‘lsa 413 qaytadi; chunked
  so‘rovlar ham cheklanadi. Ikki upload endpoint o‘zining oqimli limitidan foydalanadi.
- `APP_ENV=server` da docs va openapi o‘chiriladi; redoc hamma joyda o‘chiq.
- Serverda cookie Secure bo‘lmasa ogohlantirish yoziladi.
- `app/core/errors.py`: 422 javob tuzilmasi saqlangan, faqat `msg` o‘zbekcha (masalan «title»: juda qisqa
  …). Standart 404/405 va boshqalar ham o‘zbekcha.

**LLM:**
- Ikki xil muddat:
  - birinchi ma’lumot uchun `Timeouts.first_token` (300 s) — bu httpx read timeout;
  - birinchi qatordan keyin ikki qator orasida `read` (120 s) dan uzun pauza bo‘lsa — oqim qotgan.
- Oqim qotishi `asyncio.timeout` bilan aniqlanadi, shuning uchun httpx oqimi o‘z task ida qoladi.
- `app/core/disconnect.py`: body o‘qib bo‘lingach, ulanish kuzatiladi. Javob boshlanmasdan mijoz uzilsa,
  endpoint task i bekor qilinadi va adapterning `async with` bloki model serveri bilan ulanishni yopadi.

**Privacy:** raqamli ID naqshlari endi o‘nli ajratgich bilan raqam yonma-yon kelgan ketma-ketlikni rad etadi.
Alohida turgan 14 xonali JSHSHIR (gap oxirida ham), karta va hisob raqami avvalgidek topiladi.

**Skriptlar va hujjatlar:**
- `backup.py` Python 3.10 ga mos.
- `bench_llm.py` proxy siz opener ishlatadi va `nvidia-smi` chiqishini mustahkam parse qiladi.
- `namoyish-noutbuk.md`: Ollama port ogohlantirishi (`ufw` misoli, **sinalmagan**), `OLLAMA_NUM_PARALLEL=1`,
  timeout jadvali.
- `backup.md`: «Muhim cheklovlar» bo‘limi.
- CLI: `set-password`.

### LLM xatolari kelishuvi (research jamoasi bilan, `085d6e2`)

`overnight/research` read timeout ni `app/research/streaming.py` da `e.detail == "ReadTimeout"` orqali
aniqlaydi. Ikki branch birlashgandan keyingi kelishuv:

| Holat | Qayerda | `LLMError.kind` | `LLMError.detail` |
|---|---|---|---|
| Birinchi ma’lumot `LLM_FIRST_TOKEN_TIMEOUT_SECONDS` (300) ichida kelmadi | `app/llm/http.py` `errors()` (httpx.ReadTimeout) | `unreachable` | `"ReadTimeout"` (o‘zgarmagan) |
| Boshlangan oqimda `LLM_READ_TIMEOUT_SECONDS` (120) dan uzun pauza | `app/llm/http.py` `lines()` | `unreachable` | `"ReadTimeout"` (konstanta `READ_TIMEOUT_DETAIL`) |
| Ulanib bo‘lmadi / connect timeout / pool timeout | `errors()` | `unreachable` | `"ConnectError"`, `"ConnectTimeout"`, `"PoolTimeout"` (o‘zgarmagan) |

- Yangi `kind` qo‘shilmagan.
- Oqim qotishining davomiyligi faqat WARNING logida yoziladi.
- Testlar: `tests/unit/test_llm_timeouts.py` ikkala stall testida `detail == "ReadTimeout"` ni tekshiradi.
- Birinchi token holatidagi httpx.ReadTimeout xaritasi o‘zgarmagan, lekin MockTransport httpx timeoutini
  qo‘llamagani uchun bu holat unit testda **sinalmagan**.
- `git merge-tree HEAD origin/overnight/research` — konfliktsiz.

**Birlashtirgandan keyin kichik nomuvofiqlik (research fayli, men tahrir qilmadim).**
- Research xabari soniyani `settings.llm_read_timeout_seconds` dan oladi: `methodology.py:260`,
  `topics.py:245`, `deep/graph.py:282`, `streaming.py:100,109`.
- Birinchi token holatida haqiqiy kutish `max(llm_read_timeout_seconds, llm_first_token_timeout_seconds)`
  = 300 s, xabar esa «120 soniya» deydi.
- Taklif: xabarda shu `max(...)` ni ko‘rsatish yoki aniq soniyani yozmaslik.

## 4. Tech Lead topilmasi: tashlab ketilgan LLM so‘rovi (regressiya 2026-12-20)

Dalil fayli: `/home/user/econoai-regression/docs/audit/logs/2026-12-20-regression-run1-evidence-07148cd.log`.
- Topics generatsiyasi 16:56 dan 17:08 gacha davom etdi (12m0s).
- Methodology Ollama so‘rovi ~17:08:21 da boshlangan. Uning access log qatori yo‘q (javob yuborilmagan);
  17:16 da ham `llama-server` 237% CPU ishlatardi.
- Recommendations 17:13:23 da boshlandi. Ollama logida `500 | 2m0s`: so‘rov 120 s read timeout bilan uzilgan.

**1. Bekor qilish (sync va async).**
- Barcha LLM chaqiruvlari async (`app/llm/*`, `complete()` ham). Task bekor qilinsa,
  `async with c.stream(...)` yopiladi va ulanish uziladi. Bu testda tasdiqlandi:
  `test_cancelling_the_caller_closes_the_model_connection`.
- Muammo boshqa joyda edi: Starlette **oqimsiz** endpoint ishlayotganda ulanishni kuzatmaydi. Shuning uchun
  `async def research_methodology` (`app/api/research.py:72`) mijoz ketgandan keyin ham `complete()` ni
  kutishda davom etardi.
- SSE endpointlarda (chat, topics, recommendations, documents/ask) bu muammo yo‘q: Starlette
  `listen_for_disconnect` (uvicorn httptools, `spec_version` 2.3) generatorni bekor qiladi, `relay` va chat
  producer esa `finally: task.cancel()` bilan to‘xtaydi.
- Sync endpointlar (threadpool) LLM ni chaqirmaydi. grep bo‘yicha `asyncio.run` faqat worker dagi deep
  research da ishlatiladi.
- Tuzatish: `CancelOnDisconnectMiddleware`. To‘liq ilova orqali test: mijoz uzilganda fake Ollama ulanishi
  yopiladi (`test_gone_client_stops_the_ollama_generation_through_the_real_app`).
- Qolgan bo‘shliq: web proxy brauzer uzilganini API ga uzatmaydi
  (`apps/web/src/app/api/[...path]/route.ts:33` da `signal: req.signal` yo‘q). Hozir bekor qilish faqat proxy
  o‘zining 300 s limitida uzganda ishlaydi. Bu frontend uchun topilma (6-bo‘lim).

**2. Read timeout.**
- Ha, ikki kutishni ajratish kerak edi. Ollama header va birinchi chunk ni faqat birinchi token tayyor
  bo‘lganda yuboradi: logda httpx `200 OK` POST dan ~20 s keyin keladi. Demak 120 s ichiga navbat, model
  yuklash va prompt o‘qish kirib ketardi.
- Endi: `LLM_FIRST_TOKEN_TIMEOUT_SECONDS=300` va oqim ichida `LLM_READ_TIMEOUT_SECONDS=120`.
- Yon ta’sir: lokal model xato bersa, bulutga fallback ham 300 s gacha kechikishi mumkin (bulut default
  o‘chiq).

**3. NUM_PARALLEL va keep-alive.**
- Compose `ollama` profilida: `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=30m` (ikkalasi ham `.env` orqali
  o‘zgartiriladi).
- Noutbuk (native Ollama) uchun `namoyish-noutbuk.md` da: `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=2h`.
- Ilova tomonida `keep_alive` parametri qo‘shilmadi; server sozlamasi yetarli.
- CPU da 12 daqiqalik generatsiya — CPU ning o‘z cheklovi. GPU da bu muddatlar yetarli ekani **sinalmagan**.

## 5. Sinovlar (aniq buyruqlar va natijalar)

**Muhit.**
- Hammasi `services/api` katalogida, `nice -n 19` bilan ishga tushirildi.
- `TEST_DATABASE_URL=postgresql+psycopg://econoai:econoai@localhost:5432/econoai_test_devops`,
  `NO_PROXY=127.0.0.1,localhost`.

**Real va mock.**
- Real: PostgreSQL + pgvector (test konteyneri).
- Mock/fake: LLM (httpx MockTransport, fake provider), ASGI ulanish.
- Real LLM, real tashqi API va Docker stek **ishlatilmadi**.

**Boshlang‘ich holat (o‘zgarishlarsiz).**
- Buyruq: `pytest tests/integration/test_queue.py test_api_system.py test_auth.py test_admin.py
  tests/unit/test_handlers.py test_health.py test_config.py`.
- Natija: **41 passed**.

**Migratsiya.**
- Buyruq: `alembic upgrade head && alembic downgrade base && alembic upgrade head`.
- Natija: xatosiz, `0008 (head)`.

**To‘liq suite — bir marta** (`542343f` da).
- Buyruq: `uv run pytest -q -rs -p no:cacheprovider`.
- Natija: **528 passed, 1 failed, 16 deselected** (614 s).
- Yiqilgan test mening yangi testim edi: `test_unhandled_error_is_logged_with_request_id…`.
- Sababi: integratsiya testlari alembic ni jarayon ichida chaqiradi, alembic `fileConfig` esa mavjud
  loggerlarni o‘chiradi. Prod da alembic alohida jarayonda ishlaydi.
- `165d816` da tuzatildi. Qayta hosil qilish:
  `pytest tests/integration/test_db.py tests/unit/test_logging_request_id.py` — tuzatishsiz 1 failed /
  6 passed, tuzatish bilan 7 passed.

**To‘liq suite dan keyingi commitlar — maqsadli tekshiruv** (brief bo‘yicha to‘liq suite faqat bir marta).
Yakuniy kod ustida:

| Buyruq (`pytest …`) | Natija |
|---|---|
| `tests/unit` (`98bedcf` da) | **362 passed, 4 deselected** |
| `tests/unit/test_error_texts.py test_route_auth.py tests/integration/test_chat.py test_auth.py test_admin.py test_analysis_api.py test_library_api.py test_reports_api.py` | **63 passed** |
| `tests/integration/test_datasets.py test_worldbank_import.py test_library_review.py test_research_topics.py test_analysis_assistant.py test_research_methodology.py test_documents.py test_deep_research.py test_search_api.py test_api_system.py` | **88 passed** |
| `tests/integration/test_queue.py test_worker_recovery.py test_auth_throttle.py test_db.py test_stale_cache.py test_search_cache.py` | **38 passed** |
| `tests/integration/test_research_recommendations.py` | **5 passed** |
| `tests/unit -k "llm or ollama or openai or anthropic or timeout or disconnect"` (`085d6e2` dan keyin) | **37 passed, 329 deselected** |

Shu tariqa barcha integratsiya test fayllari yakuniy kod ustida ishga tushdi; birortasi yiqilmadi.

**Privacy tuzatishi (oldin va keyin).**
- `test_privacy_numbers.py` tuzatishsiz: **8 failed, 7 passed**.
- Tuzatish bilan (`test_privacy_router.py` bilan birga): **43 passed**.

**Lint.** `ruff check .` → All checks passed; `ruff format --check .` → 198 files already formatted.

**Compose.**
- `docker compose config --quiet` (va `--profile ollama`) → OK.
- Healthcheck bir qatorligi lokal sinaldi: fayl yo‘q → 1, yangi fayl → 0, 2 daqiqa eski fayl → 1.

**Yangi va o‘zgartirilgan test fayllari.**
- Yangi unit: `tests/unit/{test_logging_request_id,test_request_limits,test_llm_timeouts,test_cancel_on_disconnect,test_ops_scripts,test_route_auth,test_error_texts,test_privacy_numbers}.py`.
- Yangi integratsiya: `tests/integration/{test_worker_recovery,test_auth_throttle}.py`.
- O‘zgartirilgan: `test_api_system.py` (+2 test), `test_chat.py` (anonim va tizimga kirgan foydalanuvchi
  uchun LLM holati).

**Sinalmagan:**
- GPU.
- Docker stekda yangi image lar (worker healthcheck, pin qilingan image larni tortish).
- Backup drill.
- `ufw` buyruqlari.
- Python 3.10 interpretatori (faqat sintaksis tekshirildi).
- Windows.

## 6. Boshqa jamoalar uchun topilmalar

**Research / Data — event loop bloklanadi.**
- `app/api/documents.py:71` va `app/api/datasets.py:62` da `async def upload` ichida sinxron
  `service.store_upload(...)` chaqiriladi. U DB commit, fayl yozish va ZIP tekshiruvini bajaradi; datasets da
  pandas CSV/XLSX parse ham bor.
- Katta faylda butun API (SSE chatlar, health) to‘xtab qoladi.
- Taklif: `await run_in_threadpool(service.store_upload, db, ...)` (Starlette) yoki endpointni sinxron qilib,
  body ni `request.stream()` o‘rniga fayl sifatida olish.
- Xuddi shu muammo kichikroq hajmda: `app/api/research.py:77` (`methodology.prepare` — sinxron DB).

**Research — timeout xabaridagi soniya.** 3-bo‘limdagi «LLM xatolari kelishuvi» ga qarang. Kelishuv
saqlangan, faqat xabardagi soniya 300 emas, 120 bo‘lib chiqadi.

**Frontend — brauzer uzilishi API ga uzatilmaydi.**
- `apps/web/src/app/api/[...path]/route.ts:33` da `fetch(..., { signal: req.signal, ... })` qo‘shilsa,
  sahifa yopilganda API (va Ollama) so‘rovni darhol to‘xtatadi. Bu yangi `CancelOnDisconnectMiddleware` bilan
  birga ishlaydi.
- Proxy kiruvchi `x-forwarded-for` ni o‘zgartirmasdan uzatadi. Per-IP limit qilish uchun proxy bu header ni
  socket manzilidan o‘zi o‘rnatishi kerak (backlog F-07).

**Frontend — UI o‘zgarishi kerak emas.**
- Anonim `/api/system/llm` endi `model: null, detail: null` qaytaradi. `LlmStatusPanel.tsx:49` buni
  allaqachon `filter(Boolean)` bilan ko‘tara oladi.
- 422 dagi `detail[0].msg` endi o‘zbekcha; `apps/web/src/lib/api.ts:383` o‘zgarishsiz ishlaydi.

**QA — contract test.**
- `overnight/qa` dagi `services/api/tests/contract/test_auth_contract.py` public ro‘yxati: endpointlar
  ro‘yxati **o‘zgarmadi** (o‘sha 9 ta public).
- Lekin xatti-harakat o‘zgardi:
  - `/api/jobs/{id}` ping bo‘lmagan job uchun 404 qaytaradi;
  - anonim `/api/system/llm` da model va detail `null`;
  - worker-check kutilayotgan tekshiruv id sini qaytaradi;
  - `APP_ENV=server` da `/api/openapi.json` va `/api/docs` 404;
  - `/redoc` hamma joyda 404;
  - 422 dagi `msg` o‘zbekcha.
- QA testlari shularga tayansa, ularni moslash kerak (men tahrir qilmadim).
- Mening `tests/unit/test_route_auth.py` testim yangi public endpoint qo‘shilsa ataylab yiqiladi.

**Data — D-01 (noto‘g‘ri qo‘yilgan `confidential` flag) variantlari.** Stek bazasida hech narsa bajarilmadi.
1. *Hech narsa qilmaslik.* Eng xavfsiz yo‘l. Ta’siri: o‘sha to‘plamlar faqat lokal modelga yuboriladi.
   Bulut default o‘chiq, shuning uchun namoyishda farq sezilmaydi.
2. *Qayta skan qiluvchi bir martalik CLI* (masalan `python -m app.cli rescan-confidential --dry-run`).
   - Faqat `confidential_reason='sensitive_data'` bo‘lgan to‘plamlarni tuzatilgan detektor bilan qayta
     tekshiradi.
   - Topilma qolmasa, flagni olib tashlaydi.
   - `reason='user'` ga hech qachon tegmaydi.
   - Avval `--dry-run` ro‘yxat beradi, keyin `--apply`; undan oldin `backup.py create` qilinadi.
   - Eng to‘g‘ri yo‘l, ~2 soat + test.
3. *Qo‘lda SQL.* Tez, lekin qayta tekshiruvsiz haqiqiy topilmalarni ham olib tashlash xavfi bor; tavsiya
   etilmaydi.

Har qanday variant ADR-009 dagi «flag qaytarilmaydi» qoidasiga istisno bo‘ladi, shuning uchun foydalanuvchi
qarori kerak. Xuddi shu savol hujjatlar (`documents.confidential_reason='sensitive_data'`) va suhbatlar uchun
ham bor (o‘nli kasrli matn yuborilgan bo‘lsa).

## 7. Bajarilmagan / ochiq muammolar

- Worker healthcheck, pin qilingan image lar va yangi middleware lar Docker stekda **sinalmagan** (stekka
  tegish taqiqlangan edi).
- Pin qilingan image lar uchun `docker compose pull` kerak. Bu sandboxda image lar `mirror.gcr.io/...:latest`
  tagi bilan turibdi; kerak bo‘lsa `docker tag mirror.gcr.io/ollama/ollama:latest ollama/ollama:0.40.24`.
- Backup drill (`scripts/backup_check.py`) ishga tushirilmadi — stek kerak.
- `--profile server` yo‘q; resurs limitlari yo‘q; AI endpointlarda per-user limit yo‘q.
- In-process throttle lar bir nechta uvicorn worker yoki replica orasida umumiy emas (hozir bitta jarayon).
- `UnknownEmailLockout` har noma’lum email uchun xotirada yozuv saqlaydi (10 000 tagacha cheklangan).

## 8. Backlog (ertaga)

| ID | Vazifa | P | Soat | Qabul mezoni |
|---|---|---|---|---|
| F-01 | Stekda tekshirish: `docker compose pull && up -d --build --wait`, worker `healthy`, `smoke_test.py --expect-llm`, `backup_check.py` | P0 | 1 | Hammasi PASS, `docker compose ps` da worker healthy |
| F-02 | Regressiyani qayta o‘tkazish: methodology 300 s da uzilganda Ollama generatsiyasi to‘xtashi va recommendations o‘tishi | P0 | 1.5 | Ollama logida methodology so‘rovi tez tugaydi; keyingi SSE PASS |
| F-03 | Frontend proxy da `signal: req.signal` (frontend jamoasi) | P1 | 0.5 | Sahifa yopilganda API logida «client disconnected … cancelled» |
| F-04 | Upload endpointlaridagi sinxron ishni threadpoolga o‘tkazish (research/data) | P1 | 1.5 | 50 MB XLSX yuklanayotganda `/api/health` < 200 ms |
| F-05 | D-01 qarori va (2-variant tanlansa) `rescan-confidential` CLI | P1 | 2 | `--dry-run` ro‘yxat beradi, `--apply` faqat `sensitive_data` ga tegadi; test bor |
| F-06 | `--profile server`: Caddy (HTTPS, `DOMAIN` env), `APP_ENV=server`, `AUTH_COOKIE_SECURE=true`, ADR-007 ga mos | P1 | 3 | `docker compose --profile server config` OK; staging da HTTPS va Secure cookie |
| F-07 | Per-IP/per-user rate limit (proxy `X-Forwarded-For` ni o‘zi o‘rnatadi, API unga faqat proxy tarmog‘idan ishonadi); AI endpointlarda per-user parallel limit | P2 | 3 | Testlar: limitdan oshganda 429 va `Retry-After` |
| F-08 | `backup.py restore` dan oldin avtomatik xavfsizlik zaxirasi (`--no-safety-backup` bilan o‘chiriladi) | P2 | 1.5 | Unit test (soxta `compose` bilan), drill PASS |
| F-09 | Compose resurs limitlari (worker `mem_limit`, Ollama va Postgres himoyasi) — noutbuk RAM i o‘lchangandan keyin | P2 | 1 | Docling katta PDF da OOM bo‘lsa faqat worker qayta ishga tushadi, vazifa `failed` bo‘ladi |
| F-10 | Upload kvotasi (per-user hajm va son) | P2 | 2 | Kvota oshganda 413/429 va o‘zbekcha xabar; test bor |
| F-11 | Noutbukda: `ufw` qoidalari, `OLLAMA_NUM_PARALLEL=1`, `bench_llm.py`, ssenariylar (GPU) | P0 (namoyishdan oldin) | 1 | `namoyish-noutbuk.md` qabul jadvali bajarilgan; tashqi `curl :11434` javob bermaydi |
| F-12 | Research timeout xabarida haqiqiy kutish vaqti (`max(read, first_token)`) | P2 | 0.5 | Birinchi token timeout ida xabarda 300 s ko‘rsatiladi; test bor |

## 9. Tech Lead tekshirishi kerak

- Real stek + real LLM bilan F-01 va F-02. Ayniqsa: regressiyada `/api/research/methodology` 300 s dan
  oshganda API logida `client disconnected before the response: POST /api/research/methodology cancelled`
  chiqishi va Ollama da shu so‘rov tez tugashi.
- Uzun chuqur tadqiqot paytida bosh sahifada worker holati `ok` bo‘lib qolishi (`/api/system/status`).
- `docker compose ps` da worker `healthy`.
- `docker compose restart worker` dan keyin uzilgan vazifa darhol `failed` bo‘lishi yoki qayta navbatga
  o‘tishi (deep research uchun xabar: «Chuqur tadqiqot to‘xtab qoldi …»).
- Brauzerda: 422 xabarlar o‘zbekcha ko‘rinishi; anonim bosh sahifada LLM paneli model nomisiz ishlashi.
- Loglarda `[request_id]` maydoni, javoblarda `X-Request-ID` header i borligi.
- Merge paytida:
  - QA contract testi (6-bo‘lim);
  - boshqa jamoalarning yangi endpointlari `test_route_auth.py` dagi public ro‘yxatga mosligi;
  - research bilan `detail="ReadTimeout"` kelishuvi (3-bo‘lim).

## Tech Lead uchun taklif qilingan matn (`docs/user-guide/README.md`, `CLAUDE.md`)

- README, administrator bo‘limi: «Parolni tiklash: `docker compose exec api python -m app.cli set-password
  --email user@example.uz` — yangi parol so‘raladi; bloklash olib tashlanadi, foydalanuvchining barcha
  sessiyalari yopiladi.»
- CLAUDE.md, «Buyruqlar» bo‘limi: «LLM kutish muddatlari: `LLM_FIRST_TOKEN_TIMEOUT_SECONDS` (navbat va model
  yuklash, 300) va `LLM_READ_TIMEOUT_SECONDS` (oqim ichidagi pauza, 120); Ollama: `OLLAMA_NUM_PARALLEL=1`.»
