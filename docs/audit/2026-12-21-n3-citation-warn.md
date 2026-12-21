# N-3: mavzular va tavsiyalarda iqtibos WARN ulushi — bitta avtomatik qayta yozish

Sana: 2026-12-21. Branch: `feature/n3-citation-warn` (asos: `develop` = `517b7f7`).
Backlog (`docs/audit/overnight-completion-report.md`, P1): «Iqtibos WARN ulushini kamaytirish: tavsiya va
mavzularda bitta avtomatik qayta yozish, tuzilma jumlasi uchun prompt misoli». Qabul mezoni: «10 urinishda WARN
ulushi o‘lchangan va kamaygan; mezon yumshatilmagan».

## Muammo

Mavzular va tavsiyalar matnida bitta xatboshi yoki band manbasiz chiqardi. Dastur tekshiruvi uni to‘g‘ri belgilardi
(namoyishda WARN), lekin matnni tuzatish imkoni yo‘q edi. Chuqur tadqiqotda «tekshiruv ⇄ qayta yozish» bor, mavzular va
tavsiyalarda esa yo‘q edi. R-2 audit’i «Ushbu hisobot … ko‘rib chiqadi» turidagi tuzilish gaplari ham manbasiz xatboshi
sifatida belgilanishini ko‘rsatgan.

## O‘zgarish

| Commit | Nima |
|---|---|
| `8d94745` | `app/research/rewrite.py`: matn tekshiruvdan o‘tmasa, aniq kamchiliklar ro‘yxati modelga **bir marta** qaytariladi (SSE `rewrite`, keyin yangi matn `delta` sifatida). Qayta yozilgan matn **o‘sha, o‘zgarmagan** tekshiruvdan o‘tkaziladi va kamchiligi ko‘p bo‘lmasa qabul qilinadi (chuqur tadqiqotdagi kabi). Aks holda yoki so‘rov uzilsa, birinchi matn qoladi. `done` endi `text`, `first_check`, `rewrites`, `rewrite_kept`, `rewrite_error` ni ham beradi. Ikkala promptga tuzilish gapi uchun «Noto‘g‘ri / To‘g‘ri» misoli qo‘shildi |
| `bf2524e` | Web: «Mavzu» va «Tavsiyalar» `rewrite` hodisasida matnni tozalab, qayta yozilganini oqim bilan ko‘rsatadi. Yakuniy matn `done.text` dan olinadi, shuning uchun tekshiruv natijasi doim ekrandagi matnga tegishli. Matn ostida qayta yozish haqida izoh chiqadi |
| `986cbb0` | `smoke_test.py` va `demo_scenarios.py` `done.text` ni o‘qiydi va qayta yozishni logga yozadi |
| `8ce3ea1` | Qayta yozilgan matn boshidagi «Mana, … qayta yozilgan matn:» qatori olib tashlanadi (haqiqiy modelda 1 marta ko‘rilgan, quyida) |

**Mezon yumshatilmadi.** `check_review` va `recommendations.check` o‘zgarmagan: `MIN_PARAGRAPH_CHARS`, `MIN_UNIT_CHARS`,
raqam tekshiruvi va muallif-yil detektori avvalgidek. Tuzilish gaplari tekshiruvdan istisno qilinmadi. Bu mezonni
yumshatish bo‘lardi, shuning uchun faqat prompt misoli qo‘shildi. Qayta yozishdan keyin ham o‘tmagan matn o‘tmagan deb
ko‘rsatiladi (unit test `test_a_rewrite_that_still_fails_is_shown_as_failing`).

## O‘lchov (haqiqiy stek, haqiqiy model)

Probe: `docs/audit/probes/n3_citation_warn.py`, tahlil: `docs/audit/probes/n3_analyse.py`.
Model: `gemma4:e4b`, Ollama CPU (4 vCPU). API `localhost:8000` orqali.

- **Mavzular ×10:** R-2 probe’ida OpenAlex javobi olingan 7 ta yo‘nalish (kalitsiz OpenAlex byudjeti tez tugaydi;
  keshdagi yoki stale-if-error javob — o‘sha haqiqiy ma’lumot), 8–10 urinishlar 1, 2, 3-yo‘nalishlarni takrorlaydi.
- **Tavsiyalar ×10:** namoyishning 4-ssenariy gipotezasi (panel, `ln_YHM ~ ln_Investitsiya + Mehnat_ulushi`, vaqt
  effektlari). Manbalar: birinchi mavzu so‘rovidagi DOI li 3 ta ish. Savol namoyishdagi bilan bir xil.
- **Oldin:** `develop` backend (`517b7f7`, N-3 siz). **Keyin:** N-3 backend (`986cbb0`).

| | Mavzular: yakuniy WARN | Mavzular: birinchi matn o‘tmagan | Tavsiyalar: yakuniy WARN | Tavsiyalar: birinchi matn o‘tmagan |
|---|---|---|---|---|
| Oldin | **0/9** (+1 OpenAlex xatosi) | 0/9 | **2/10** | 2/10 |
| Keyin | **0/10** | 1/10 → qayta yozildi, o‘tdi | **0/10** | 0/10 |

Mediana vaqti: mavzular 430 s → 520 s; tavsiyalar 263 s → 281 s. Qayta yozilgan yagona mavzu so‘rovi 899 s davom etgan.

Tafsilot (`logs/2026-12-21-n3-analysis.txt`):
- Oldin, tavsiyalar 1: manbasiz band «3. **Ishchi kuch salohiyatini optimallashtirish:** …».
- Oldin, tavsiyalar 4: ikki manbasiz band «3. **Ishchi kuchi sifatini oshirishga e’tibor qaratish:** …» va
  «4. **Moliyaviy jalb qilish mexanizmlarini diversifikatsiya qilish:** …». Ikkalasi ham dalilsiz amaliy chora,
  tuzilish gapi emas. Tekshiruv to‘g‘ri belgilagan.
- Keyin, mavzular 7: birinchi matnda bitta manbasiz xatboshi («Bu mavzu texnologik inovatsiyalarning amaliy
  qo‘llanilishiga e’tibor qaratadi. A…»). Qayta yozilgan matn tekshiruvdan o‘tdi (`rewrite_kept=true`).
- Oldin, mavzular 5 («Soliq yuki va kichik biznes»): `source_unavailable` (OpenAlex limiti, kesh yo‘q). Bu WARN emas,
  ulushga kiritilmadi. Keyingi o‘lchovda bu so‘rov ishladi.

### Natijani qanday o‘qish kerak

- **Qabul mezoni bajarildi:** WARN ulushi 10 urinishda o‘lchandi va kamaydi (tavsiyalar 2/10 → 0/10, mavzular 0 → 0).
  Mezon o‘zgarmadi.
- **Lekin namuna kichik:** tavsiyalardagi 2/10 → 0/10 farq statistik ahamiyatli emas (Fisher aniq testi, ikki tomonlama
  p = 0.47). Model chiqishi har safar farq qiladi.
- **Tavsiyalardagi kamayish qayta yozishdan emas:** «keyin» o‘lchovida birinchi tavsiya matnlari tekshiruvdan o‘tdi
  (0/10), qayta yozish umuman ishga tushmadi. Kamayish promptdagi misol tufayli bo‘lishi mumkin, tasodif ham bo‘lishi
  mumkin. Buni bu o‘lchov ajratib bermaydi.
- **Qayta yozish haqiqiy modelda 1 marta ishladi** (mavzular 7) va matnni tuzatdi. Tavsiyalarda qayta yozish faqat fake
  provayder testlarida tekshirilgan.

### O‘lchov davomida bo‘lgan voqealar

- «Keyin» o‘lchovi fonda ishlashning 2 soatlik chegarasida 7-tavsiya paytida to‘xtatildi (yozilgan 16 natija
  saqlandi). Vaqtinchalik foydalanuvchi qo‘lda o‘chirildi. Qolgan 4 ta tavsiya `after-resume` belgisi bilan alohida
  ishga tushirildi: unda manbalarni olish uchun 1 ta qo‘shimcha mavzu so‘rovi bor (`ok=True`, jadvalga kiritilmagan).
  Tavsiyalar ×10 = `after` 6 + `after-resume` 4, kirish bir xil (o‘sha gipoteza, o‘sha 3 manba).
- Probe’ning matnni olish qismi baseline ishga tushirilgandan keyin `done.text` ni o‘qiydigan qilib o‘zgartirildi va
  `rewrite_kept/rewrite_error` maydonlari qo‘shildi. Eski API uchun natija bir xil (oqimdagi matn = tekshirilgan matn).
- `8ce3ea1` (kirish qatorini olib tashlash) o‘lchovdan **keyin** qo‘shildi: mavzular 7 dagi qayta yozilgan matn
  «Mana, barcha qoidalarga rioya qilingan qayta yozilgan matn:» bilan boshlangan. Bu qator qisqa va tekshiruv uni
  belgilamagan, lekin foydalanuvchiga keraksiz. Olib tashlash kamchiliklar sonini faqat kamaytiradi yoki o‘zgartirmaydi.
  Model xatti-harakati o‘zgarmagani uchun o‘lchov qayta bajarilmadi. Bu funksiya faqat unit testlar bilan (haqiqiy
  ko‘rilgan qator asosida) tekshirilgan.

## Real bajarilgan testlar

- Backend: `uv run pytest -q` — **713 passed** (yangi: 11 unit `tests/unit/test_research_rewrite.py`, 3 integratsiya
  testi; mavjud 2 ta test yangi maydonlar bilan to‘ldirildi). `ruff check`, `ruff format --check` — toza.
- Web: `npm run lint`, `npm run typecheck`, `npm run build` — toza.
- O‘lchov: yuqoridagi jadval (haqiqiy model, 41 ta so‘rov).
- Stek N-3 kodi bilan (`8ce3ea1`: api, worker, web) qayta build qilinib:
  - Smoke (`scripts/smoke_test.py --expect-llm`, web proxy orqali, haqiqiy model): **75 PASS, 0 WARN, 0 FAIL —
    ALL PASSED** (avvalgi 73 + N-3 ning 2 ta yangi tekshiruvi) — `logs/2026-12-21-n3-smoke.log`.
  - Playwright (`E2E_EXPECT_LLM=1`): 1-ishga tushirish **13/14** — `09-session` yiqildi
    (`logs/2026-12-21-n3-playwright.log`). Shu test alohida **3/3** ×2 o‘tdi
    (`logs/2026-12-21-n3-playwright-session-rerun.log`). To‘liq to‘plam 2-ishga tushirishda **14/14**
    (`logs/2026-12-21-n3-playwright-run2.log`).
  - `09-session` sababi (kod bo‘yicha): qidiruv sahifasi ochilganda `searchSources` va `library` so‘rovlarini
    yuboradi, test esa faqat sarlavhani kutib logout qiladi. So‘rovlar logout’dan keyin yetib borsa, 401 olib sahifa
    login’ga o‘tadi va `fill` DOM’dan chiqqan elementni kutib qoladi. Bu testdagi vaqt poygasi. N-3 qidiruv va seans
    kodiga tegmagan. Tuzatish alohida vazifa.

## Sinalmagan / cheklovlar

- Tavsiyalarda qayta yozish haqiqiy modelda ishga tushmadi (birinchi matnlar o‘tdi). Faqat fake provayder bilan
  tekshirilgan.
- Qayta yozish UI’da brauzerda ko‘rilmagan: Playwright testlari bu holatni majburan chaqira olmaydi (model chiqishiga
  bog‘liq).
- Chuqur tadqiqotning «Kirish» qismi (R-2 tavsiyasi) bu PR ga kirmadi: unda allaqachon 2 martagacha qayta yozish bor va
  o‘lchash qimmat (har bir run ~25 daqiqa).
- CPU’da qayta yozish so‘rov vaqtini taxminan ikki baravar oshiradi (mavzular 7: 899 s, mediana 520 s).
