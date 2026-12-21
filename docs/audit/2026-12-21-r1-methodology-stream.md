# R-1 / FE-1: metodologiya oqim (SSE) orqali (2026-12-21)

Backlog: `docs/audit/overnight-completion-report.md`, P1 — «Metodologiyani SSE yoki fon ishiga o‘tkazish
(+ `MethodologyTab`)». Qabul mezoni: **CPU’da 6 daqiqalik so‘rov ham natija beradi; e2e yashil**.

## Muammo

`POST /api/research/methodology` oqimsiz edi: javob to‘liq tayyor bo‘lgunicha HTTP sarlavhalari ham yuborilmasdi.
Web proxy (Node fetch, undici) sarlavhalarni ko‘pi bilan 300 s kutadi. CPU band bo‘lsa yoki sekin bo‘lsa, metodologiya
300 s dan oshib, foydalanuvchi natija o‘rniga «Server 5 daqiqa ichida javob bermadi» xatosini ko‘rardi. Bunday xato
avvalgi CPU regressiyasida ham uchragan.

## Yechim

- **Backend (`6503af6`):** `POST /api/research/methodology/stream` (SSE).
  - Hodisalar: `meta {dataset, local_only, privacy_findings}`, `stage {plan|repair, attempt}`, `start`, `delta`
    (model JSON’i), `done {natija, latency_ms}` yoki `error {code, message}`.
  - Model yozayotganda token va 15 s keep-alive ping uzluksiz keladi. Sarlavhalar darhol yuboriladi.
  - Ulanish yopilsa, oqim to‘xtaydi va LLM chaqiruvi ham to‘xtaydi.
  - Bitta yadro: `methodology.stream_suggest`. Eski JSON endpoint (skriptlar va API mijozlari uchun) shu oqimni
    o‘qiydi va xato kodlarini avvalgi HTTP statuslariga moslaydi.
  - Generatsiya parametrlari avvalgidek: `temperature=0`, 1200 token (`relay`/`stream_text` ga ixtiyoriy
    `GenerationParams` qo‘shildi).
  - Bitta o‘zgarish: javob o‘rtasida model 120 s jim qolsa, JSON endpoint endi 504 qaytaradi (avval 502 edi).
    «Uzilib qoldi» xabari o‘zgarmagan.
- **Web (`a5ecc26`):** `MethodologyTab` oqimni o‘qiydi va jarayonni ko‘rsatadi: «Til modeliga ulanilmoqda…»,
  «Model reja yozmoqda… N belgi», «…model tuzatmoqda (2-urinish)». Natija kartalari o‘zgarmagan, matnlar faqat
  `uz.ts` da. «To‘xtatish» oqimni bekor qiladi.
- **Skriptlar (`61adfd6`):** `smoke_test.py` va `demo_scenarios.py` web proxy orqali oqimdan foydalanadi.

## Real bajarilgan testlar

- `uv run pytest -q` — **699 passed**, 17 deselected. Yangi testlar:
  - oqim hodisalari va generatsiya parametrlari;
  - tuzatish raundi va `plan_invalid`;
  - mijoz yopganda provayder oqimi yopilishi;
  - integratsiya: oqim natijasi JSON natijasi bilan bir xil; maxfiy dataset; 404/422.
- `ruff check`, `ruff format --check` — toza. Web: `npm run lint`, `typecheck`, `build` — toza.
- **Haqiqiy model** (Ollama, `gemma4:e4b`, CPU 4 vCPU). Stek shu branchdan qurilgan, so‘rovlar web proxy
  (`localhost:3000`) orqali, demo paneli va savoli bilan.
  Log: `docs/audit/logs/2026-12-21-r1-methodology-stream.log`, probe: `docs/audit/probes/r1_methodology_stream.py`.

| Holat | Sarlavhalar | Birinchi token | Jami | Natija |
|---|---|---|---|---|
| Oddiy #1 | 0.0 s | 29 s | 128 s | 1-urinish, `panel_fe_re`, 2 gipoteza (2 tasi tekshiriladigan), `unverified=[]` |
| Oddiy #2 | 0.0 s | 1 s | 103 s | xuddi shunday |
| Oddiy #3 | 0.0 s | 1 s | 98 s | xuddi shunday |
| **Ollama 1 CPU ga cheklangan** | 0.0 s | 2 s | **469 s** | **natija keldi**: 1-urinish, `panel_fe_re`, 2 gipoteza, `unverified=[]` |
| Nazorat: eski JSON endpoint, xuddi shu 1 CPU | — | — | 301 s | **HTTP 504** «Server 5 daqiqa ichida javob bermadi». Backend logida `client disconnected … cancelled` |

- 469 s li holat qabul mezonidagi «6 daqiqalik so‘rov» (360 s) dan uzunroq. Nazorat sinovi muammo aynan shu
  sharoitda takrorlanishini ko‘rsatdi. Nazorat skripti: `docs/audit/probes/r1_control_json.py`, log
  `docs/audit/logs/2026-12-21-r1-control-json.log`.
- 2 va 3-urinishlarda birinchi token 1 s da keldi. Sabab: Ollama bir xil prompt prefiksi uchun keshni qayta ishlatadi.
  Bir xil javob — `temperature=0` natijasi.
- Sinov uchun Ollama konteyneri vaqtincha `docker update --cpus=1` bilan cheklandi. Keyin `--cpus=4` (host 4 vCPU)
  ga qaytarildi. `--cpus=0` qiymati cheklovni olib tashlamadi.
- **Playwright** (haqiqiy stek, `E2E_EXPECT_LLM=1`): **14/14 passed**. Yangi test: «metodologiya: reja oqim (SSE)
  bilan keladi…», 2.8 daqiqa. JSON reporter bilan qayta ishga tushirilganda (170 s) ogohlantirish annotatsiyasi
  bo‘lmadi, ya’ni natija kartalari bilan tugagan.
- **Smoke test** (`smoke_test.py --timeout 120 --parse-timeout 900 --expect-llm`, web proxy orqali): **73 PASS,
  WARN 0, ALL PASSED**. Ikkala metodologiya qadami o‘tdi: oqim `meta` va `plan` bosqichi bilan boshlanadi; usullar
  katalogdan, gipotezalar tekshirilgan. Log: `docs/audit/logs/2026-12-21-r1-smoke.log`; Playwright logi:
  `docs/audit/logs/2026-12-21-r1-playwright.log`.

## Mock bilan tekshirilgan

- Oqim hodisalari, tuzatish raundi, `plan_invalid`, timeout va uzilish xatolari, mijoz yopganda LLM oqimi yopilishi —
  soxta provayder bilan (unit va integratsiya testlari, qoida 6).

## Sinalmagan / cheklovlar

- Birinchi token 120 s dan kech kelsa (`LLM_READ_TIMEOUT_SECONDS`), bu proxy emas, LLM o‘qish chegarasi. Masalan,
  Ollama boshqa so‘rov bilan band bo‘lsa. Bunday holda o‘zbekcha `llm_timeout` xatosi chiqadi. Bu R-1 doirasidan
  tashqarida.
- Brauzer yopilganda yoki «To‘xtatish» bosilganda web proxy uzilishni backend’ga uzatadimi — oqim endpoint’i uchun
  ham **sinalmagan**. Bu N-6 ishi. Backend’ning o‘zi ulanish yopilganda LLM oqimini yopadi (unit test).
- `demo_scenarios.py` ning to‘liq yugurishi (M-2) qilinmadi: «Mavzu» qadami OpenAlex kalitini talab qiladi.
