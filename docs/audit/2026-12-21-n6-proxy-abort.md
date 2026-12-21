# N-6 / FE-9 / F-03: web proxy mijoz uzilishini backend’ga uzatadi (2026-12-21)

Backlog: `docs/audit/overnight-completion-report.md`, P1 — «Proxy’da `signal: req.signal`, uzilishni haqiqiy stekda
tekshirish». Qabul mezoni: **brauzer yopilganda API logida `cancelled`, Ollama so‘rovi tugaydi**.

## Avval o‘lchandi, keyin tuzatildi

Probe: `docs/audit/probes/n6_proxy_abort.py`. U so‘rovni web proxy (`localhost:3000`) orqali boshlaydi va bir necha
soniyadan keyin TCP ulanishni yopadi, xuddi brauzer sahifani yopgandek. So‘ng Ollama’dan to‘g‘ridan-to‘g‘ri bitta
token so‘raydi. Ollama bir vaqtda bitta so‘rovga javob beradi: tashlab ketilgan generatsiya davom etsa, bu kichik
so‘rov uning ortida kutadi. Probe API logidagi uzilish qatorlarini ham chiqaradi.

Loglar: `docs/audit/logs/2026-12-21-n6-before.log` (develop `0f0600e`), `docs/audit/logs/2026-12-21-n6-after.log`
(shu branch). Model: lokal Ollama (`gemma4:e4b`), CPU.

| So‘rov (proxy orqali) | Avval: ulanish yopilgandan keyin Ollama | Keyin |
|---|---|---|
| Chat (SSE), 20 s dan keyin yopildi | bo‘sh (7.7 s); xabar `partial`, `client_disconnected` | bo‘sh (9.3 s); xabar `partial`, `client_disconnected` |
| Metodologiya oqimi (SSE), 20 s | bo‘sh (7.6 s) | bo‘sh (9.0 s) |
| Metodologiya JSON (oqimsiz; skriptlar va API mijozlari), 25 s | **93 s band** — model hech kim uchun yozishda davom etdi | **bo‘sh (8.3 s)**; API logi: `client disconnected before the response: POST /api/research/methodology cancelled` |
| Qidiruv so‘rovi quruvchisi `/api/search/query-builder` (oqimsiz, UI ishlatadi), 8 s | **33 s band** | **bo‘sh (8.9 s)**; API logi: `… POST /api/search/query-builder cancelled` |

«Bo‘sh» holatdagi 8–9 s — Ollama’ning boshqa prompt uchun keshni almashtirish vaqti (bir xil promptda 0.4 s).
Band holatdagi 33–93 s esa tashlab ketilgan generatsiyaning qolgan qismi.

Xulosa:
- Backlogdagi «proxy uzilishni uzatmaydi» taxmini **oqimlar uchun noto‘g‘ri** edi. Next.js javob tanasini bekor
  qilganda upstream ulanish ham yopiladi, chat va boshqa SSE oqimlari allaqachon to‘xtardi.
- Muammo **oqimsiz so‘rovlarda** edi: javob sarlavhalari kelmaguncha proxy upstream so‘rovni ochiq ushlab turardi.

## Tuzatish (`ef448eb`)

`apps/web/src/app/api/[...path]/route.ts`:
- upstream `fetch` ga `signal: req.signal` qo‘shildi. Brauzer ulanishi yopilsa, backend ulanishi ham yopiladi.
  Backend tomonda mavjud `CancelOnDisconnectMiddleware` endpoint’ni bekor qiladi va LLM ulanishini yopadi.
- Endi `fetch` mijoz ketganda bekor qilinadi. Bunday holatda proxy 502 «Backend bilan aloqa yo‘q» o‘rniga 499
  qaytaradi (javobni o‘qiydigan hech kim yo‘q).

## Real bajarilgan testlar

- Probe (yuqoridagi jadval): tuzatishdan oldin va keyin, haqiqiy stek va haqiqiy model bilan.
- Web: `npm run lint`, `typecheck`, `build` — toza.
- Playwright (web konteyner N-6 kodi bilan, haqiqiy model, `E2E_EXPECT_LLM=1`): **14/14 passed (3.9 m)** —
  `logs/2026-12-21-n6-playwright.log`.
- Smoke (`scripts/smoke_test.py --expect-llm`, web proxy 3000 orqali): **73 PASS, 0 WARN, 0 FAIL, ALL PASSED** —
  `logs/2026-12-21-n6-smoke.log`.

## Sinalmagan / cheklovlar

- Probe TCP ulanishni yopadi. Haqiqiy brauzerdagi «To‘xtatish» (AbortController) ham ulanishni yopadi, lekin
  aynan brauzer tugmasi orqali oqimsiz so‘rovni bekor qilish alohida e2e test bilan tekshirilmagan.
  Chatdagi «To‘xtatish» natijasi (`partial`) mavjud e2e va probe’da bor.
- Proxy uchun alohida unit test yo‘q: `apps/web` da unit testlar CI ga ulanmagan (FE-3).
