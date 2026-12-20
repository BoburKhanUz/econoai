# 6-bosqich (namoyishga tayyorgarlik): qabul sinovi (2026-12-20)

Bu hujjatga faqat haqiqatda bajarilgan sinovlar yozilgan. Har bir raqam `docs/audit/logs/` dagi logdan olingan;
taxmin qilingan natija yo‘q.

## Sinalgan kod va muhit

- Branch `feature/demo-prep`. Qabul sinovi `0a9deec` commitida ishga tushirildi. Undan keyingi commitlar
  (`debd919`, `f4c4fb7` va shu hujjat) faqat hujjat va loglarni o‘zgartiradi: `services/`, `apps/`,
  `docker-compose.yml` da `62325bc..HEAD` farqi bo‘sh.
- Konteyner obrazlari `docker compose up -d --build --wait` bilan 2026-12-20 03:46–03:47 UTC da qurilgan
  (`62325bc` commitidan keyin, 03:45 UTC). Sinov paytida api konteynerida proksi sozlamasi yo‘q edi
  (oflayn sinovdagi vaqtinchalik override olib tashlangan).
- Til modeli: lokal `gemma4:e4b`, **faqat CPU** (4 yadro, GPU yo‘q), alohida Ollama konteynerida.
  Bulut o‘chiq.
- Ilmiy manbalar — haqiqiy API lar (OpenAlex, Crossref, arXiv). Semantic Scholar va Scopus kalitsiz, shuning
  uchun `not_configured` holatida va namuna natija qaytarmaydi.

## 1. Namoyish ssenariylari: `demo_scenarios.py --repeat 3 --expect-llm --render --deep`

Log: [`logs/2026-12-20-stage6-demo-x3-0a9deec.log`](logs/2026-12-20-stage6-demo-x3-0a9deec.log).
Jadval logdan skript bilan sanab chiqarilgan (PASS / WARN / FAIL):

| Ssenariy | 1-urinish | 2-urinish | 3-urinish |
|---|---|---|---|
| Kirish (vaqtinchalik foydalanuvchi) | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 |
| 1 — Tadqiqotchi (qidiruv, kutubxona, PDF → Docling, [n] iqtibosli javoblar) | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 |
| 2 — Iqtisodchi (panel FE/RE + Hausman, AI sharhi, ETS prognoz) | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 |
| 3 — Hisobot (APA va GOST DOCX, LibreOffice orqali PDF) | 16 / 0 / 0 | 16 / 0 / 0 | 16 / 0 / 0 |
| 4 — Tadqiqot yordamchisi (mavzu, metodologiya, gipoteza, tavsiyalar, chuqur tadqiqot) | 22 / **2** / 0 | 22 / 0 / 0 | 22 / **1** / 0 |
| Tozalash | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 |
| Davomiylik | 3305 s | 2746 s | 3154 s |

Yakun: `RESULT: all 3 repetitions passed (3305 s, 2746 s, 3154 s); 3 warning(s)`, chiqish kodi 0.
**FAIL yo‘q. 3 ta WARN bor** — ular PASS deb hisoblanmaydi, quyida alohida baholangan.

Dastur tekshiruvlari (har urinishda, logdan):

| Tekshiruv | 1-urinish | 2-urinish | 3-urinish |
|---|---|---|---|
| Panel sharhi: raqam tekshiruvi | 5 raqam, tasdiqlanmagan 0 | 6 raqam, 0 | 8 raqam, 0 |
| Sharh asosiy model sifatida FE ga tayanadi (Hausman p = 3.501e-24) | ha | ha | ha |
| Mavzu takliflari tekshiruvi | ok | ok | ok |
| Tavsiyalar tekshiruvi | **ok=False** | ok | ok |
| Chuqur tadqiqot: davomiyligi, kichik savollar, manbalar | 2283 s, 4, 17 | 1953 s, 4, 19 | 2193 s, 4, 17 |
| Chuqur tadqiqot tekshiruvi | **3 qism o‘tmadi** | ok | **1 qism o‘tmadi** |

Kirish qismining uzunligi (D1 dagi qisqartirish): 2-urinishda 77 so‘z, 3-urinishda 90 so‘z
(`logs/2026-12-20-stage6-deep-rep2-0a9deec.json`, `...-rep3-...json`). 1-urinish natijasi saqlanmagan.

### WARN tahlili

**WARN 1 — 1-urinish, tavsiyalar:** `cited=[2] uncited_paragraphs=2 unverified_numbers=['3.50124']`.
- `3.50124` — Hausman p-qiymatining mantissasi (natijada `3.501244247078994e-24`). Raqam tekshiruvchisini
  sinab ko‘rdim: `3.50124e-24` va `3.50124 × 10^-24` tasdiqlanadi, lekin `3.50124×10⁻²⁴` (daraja yuqori
  indeksda) va `3.50124 x 10^-24` (lotin `x`) tasdiqlanmaydi. Model shu shakllardan birini yozgan bo‘lishi
  ehtimoli bor. Ammo javobning to‘liq matni logda yo‘q (faqat 240 belgi), shuning uchun sabab **tasdiqlanmagan**.
- Ta’siri: foydalanuvchiga raqam «tekshirilmagan», 2 xatboshi esa «manbasiz» deb belgilab ko‘rsatiladi.
  Natija yashirilmaydi va noto‘g‘ri raqam tasdiqlangan deb ko‘rsatilmaydi. Namoyishda bu ogohlantirish belgisi
  sifatida ko‘rinadi — o‘rtacha ta’sir. 3 urinishdan 1 tasida chiqdi.
- Kod o‘zgartirilmadi: sabab tasdiqlanmagan. Tavsiya: tavsiya matnini to‘liq logga yozish va tekshiruvchiga
  yuqori indeksli darajani o‘rgatish (alohida vazifa, testlar bilan).

**WARN 2 — 1-urinish, chuqur tadqiqot:** 2 marta qayta yozilgandan keyin ham 3 qism tekshiruvdan o‘tmagan:
«Kirish», sektorlar haqidagi bo‘lim va «Xulosa». Logda `invalid=[]` va `unverified_numbers=[]`, demak sabab —
manbasiz xatboshi, manbaning umuman yo‘qligi yoki uzilish. Qaysi biri ekani logda yozilmagan; natija
bazadan saqlab qolinmagan (o‘sha paytda yig‘ish hali yoqilmagan edi), shuning uchun aniq sabab **noma’lum**.
- Ta’siri: hisobotda bu qismlar «tekshiruvdan o‘tmagan» deb belgilanadi. Matn va manbalar ko‘rsatiladi, ammo
  ogohlantirish bilan. Namoyish uchun bu natijani oldindan tanlab ko‘rsatish kerak (pastdagi tavsiya).

**WARN 3 — 3-urinish, chuqur tadqiqot:** faqat «Xulosa» o‘tmadi. Saqlangan natijada sabab aniq: oxirgi
xatboshi («**Xulosa:** Investitsiyalar … Kelajak tadqiqotlar … o‘rganishga yo‘naltirilishi lozim.»)
manba belgisisiz yozilgan (`paragraphs_without_citation`: 1 ta). Tekshiruv to‘g‘ri ishlagan. Shu qismda
model yana `¹ …` va `² …` ko‘rinishidagi izoh qatorlarini yozgan; `clean_text` ularni olib tashlamaydi.
- Ta’siri: past — qolgan 5 qism to‘liq o‘tgan; xulosa ogohlantirish bilan ko‘rsatiladi.

Umumiy baho: barcha qadamlar 3 marta bajarildi; hisoblangan natijalar (panel, gipoteza, prognoz) va
manbalar har safar to‘g‘ri. AI matn sifati 3 urinishdan 2 tasida chuqur tadqiqotda, 1 tasida tavsiyalarda
ogohlantirish berdi. Bu CPU dagi 4B parametrli lokal modelning sifat chegarasi. Dastur buni yashirmaydi,
belgilab ko‘rsatadi.

**Namoyish uchun tavsiya:** chuqur tadqiqotni bir kun oldin bir necha marta ishga tushirib, tekshiruvdan
to‘liq o‘tgan natijani namoyish akkauntida qoldiring (`docs/user-guide/namoyish-kuni.md`, 5-qadam).

## 2. Boshqa sinovlar (shu branch kodida)

| Sinov | Natija | Log / izoh |
|---|---|---|
| Backend testlari (Postgres + pgvector bilan) | 408 o‘tdi, 15 tanlanmagan | `62325bc` kodida; keyin servis kodi o‘zgarmagan |
| Backend lint (ruff check, format) | xatosiz | |
| Frontend `npm run lint`, `npm run typecheck` | xatosiz | |
| Smoke `smoke_test.py --expect-llm` | 68 PASS, ALL PASSED | [`logs/2026-12-20-stage6-smoke-0a9deec.log`](logs/2026-12-20-stage6-smoke-0a9deec.log) |
| Brauzer e2e (Playwright, :3000 dagi qayta qurilgan web) | 9/9 o‘tdi, 46.1 s | [`logs/2026-12-20-stage6-e2e-0a9deec.log`](logs/2026-12-20-stage6-e2e-0a9deec.log) |
| Oflayn rejim (api tashqi tarmoqsiz, kesh muddati o‘tkazilgan) | keshlangan qidiruv, DOI, mavzu trendi natija berdi; keshlanmagan so‘rovlar aniq xato | [`logs/2026-12-20-offline-check.log`](logs/2026-12-20-offline-check.log) |

## 3. GPU sinovi holati

**RTX 3060 da sinalmagan.** Bu muhitda GPU yo‘q (`nvidia-smi` topilmadi).
`logs/2026-12-20-bench-cpu-no-gpu*.{log,json}` — CPU dagi o‘lchov (2.2–3.7 tok/s). U **GPU benchmarki emas** va faqat
solishtirish uchun saqlangan. Noutbukda bajariladigan aniq buyruqlar va qabul mezonlari:
`docs/user-guide/namoyish-noutbuk.md`, 3-bo‘lim. GPU natijasi o‘sha loglar commit qilingandan keyingina
«sinalgan» deb yoziladi.

## 4. `develop` bilan farq tekshiruvi

- 59 fayl: 28 ta yangi (kod, testlar, hujjatlar, loglar), 31 ta o‘zgargan. Alembic migratsiyasi yo‘q, ma’lumotlar bazasi sxemasi o‘zgarmagan.
  `connector_cache` dagi muddati o‘tgan qatorlar endi darhol o‘chirilmaydi, yana 30 kun saqlanadi
  (`STALE_KEEP_DAYS`). Jadval hajmi shu muddat bilan chegaralangan.
- API o‘zgarishi faqat qo‘shimcha: qidiruv manbasi xulosasida `stale` maydoni, panel natijasida
  `summary.preferred_model`. Mavjud maydonlar o‘zgarmagan.
- Maxfiy ma’lumot: `.env`, kalit, token yoki shaxsiy email yo‘q. Loglardagi yagona email —
  `smoke-…@example.invalid` (vaqtinchalik test foydalanuvchisi, o‘chirilgan).
- Yangi dependency: `@playwright/test` 1.63.0 (devDependency, Apache-2.0, registry.npmjs.org), ADR-017.
  Python tomonida yangi dependency yo‘q.
- Ortiqcha fayl yo‘q: Playwright natijalari (`test-results`, `playwright-report`, `e2e/.auth`) `.gitignore` va
  `.dockerignore` da; binar fayl qo‘shilmagan.

## 5. Qolgan muammolar va cheklovlar

1. Chuqur tadqiqot qismlari 3 urinishdan 2 tasida manba tekshiruvidan to‘liq o‘tmadi (WARN 2, 3).
2. Tavsiyalardagi raqam tekshiruvi yuqori indeksli darajani tanimasligi mumkin (WARN 1; sabab tasdiqlanmagan).
3. `demo_scenarios.py` chuqur tadqiqot qismlari nega o‘tmaganini va tavsiyaning to‘liq matnini logga yozmaydi.
4. Xulosada `¹`/`²` ko‘rinishidagi izoh qatorlari qoladi.
5. arXiv tez-tez `rate_limited` / `ReadTimeout` qaytaradi; qolgan manbalar natija beradi.
6. RTX 3060 dagi tezlik va noutbukda Wi‑Fi o‘chirilgan holat sinalmagan.
7. CI dagi Playwright qadami PR ochilganda birinchi marta ishlaydi.
8. Avvaldan ma’lum: katalogdagi 4 usul hisoblanmaydi (shunday belgilangan); DOCX MS Word da tekshirilmagan;
   o‘zbekcha muallif ismlarini ajratish; veb da `time_effects` tanlovi yo‘q; chuqur tadqiqotda checkpoint yo‘q;
   qorong‘i rejimda server chizgan grafiklar oq fonda.

## 6. WARN tuzatishlaridan keyin qayta sinov (branch `feature/warn-fixes`, kod `b3f4c45`)

Tuzatishlar (PR https://github.com/BoburKhanUz/econoai/pull/11):

| Commit | Nima | Qaysi WARN |
|---|---|---|
| `e92b2f9` | Son tekshiruvi `3.5×10⁻²⁴`, `3.5 x 10^(-24)`, `3,5·10^-4`, LaTeX `\times` ni bitta son deb o‘qiydi. **Qo‘shimcha topilgan eski xato** (`develop` da bor edi): mutlaq `1e-9` chegara har qanday juda kichik sonni boshqasiga «mos» qilardi — `p = 4.2e-24` qiymati `3.5e-24` ga qarshi tasdiqlanardi. Endi chegara ko‘rsatilgan aniqlikka nisbiy. | 1 |
| `b2c0c2c` | `demo_scenarios.py`: WARN sabablari (iqtibossiz paragraf, noto‘g‘ri marker, tasdiqlanmagan son va uning konteksti) va to‘liq matn logga yoziladi; chuqur tadqiqotning har bir yiqilgan qismi alohida. | 1–3 (tashxis) |
| `893779c` | Chuqur tadqiqot `clean_text`: qator boshidagi `¹ …` izoh belgisi va sarlavhani takrorlovchi «**Xulosa:**» yorlig‘i olib tashlanadi (gap ichidagi `km²`, `10⁻²⁴` saqlanadi). | 3 |
| `b3f4c45` | Promptlar: xulosaning oxirgi xatboshisi va ochiq savollar ham manbaga ishora qiladi; izoh/yorliq taqiqlanadi; revise so‘rovi iqtibossiz xatboshini qanday tuzatishni aytadi. Tavsiyalar: «Asosiy xulosa» va «Cheklovlar» ham havola bilan; juda kichik p — natijadagidek yoki «p < 0.001». | 1–3 |

Testlar (haqiqiy, shu kodda):
- Backend `uv run pytest -q` (Postgres+pgvector bilan): **423 passed**, 15 deselected; `ruff check` va `ruff format --check` toza.
  Yangi testlar tuzatishsiz kodda yiqilishi tekshirildi (son tekshiruvi; `clean_text` — 4 ta test yiqildi).
- Stek qayta qurildi (`docker compose up -d --build --wait`); konteynerlarda yangi kod ishlayotgani tekshirildi.
- `smoke_test.py --expect-llm`: **ALL PASSED**, exit 0 (faqat oxirgi qatorlar saqlangan, to‘liq log yo‘q).
- PR #11 CI: 14/14 yashil (`b3f4c45`).

### Namoyish, 3 marta: `demo_scenarios.py --repeat 3 --expect-llm --render --deep`

Log: [`logs/2026-12-20-warnfix-demo-x3-b3f4c45.log`](logs/2026-12-20-warnfix-demo-x3-b3f4c45.log). Model `gemma4:e4b`, faqat CPU.
Jadval logdan skript bilan hisoblangan (PASS / WARN / FAIL):

| Ssenariy | 1-urinish | 2-urinish | 3-urinish |
|---|---|---|---|
| Kirish | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 |
| 1 — Tadqiqotchi | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 |
| 2 — Iqtisodchi | 8 / 0 / 0 | 8 / 0 / 0 | 8 / 0 / 0 |
| 3 — Hisobot | 16 / 0 / 0 | 16 / 0 / 0 | 16 / 0 / 0 |
| 4 — Tadqiqot yordamchisi | 22 / 0 / 0 | 22 / 0 / 0 | 22 / 0 / 0 |
| Tozalash | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 |
| Davomiylik | 2438 s | 2214 s | 2308 s |

Natija: `RESULT: all 3 repetitions passed ...; no warnings`, `EXIT=0`.

AI matn tekshiruvlari (har urinishda): mavzular `ok=True`, tavsiyalar `ok=True` (iqtibossiz xatboshi 0, tasdiqlanmagan son 0),
chuqur tadqiqot `ok=True`, `failed_parts=[]`.

Halol izohlar:
- Chuqur tadqiqotda har urinishda **birinchi tekshiruvda** 1–2 qism o‘tmadi (`failing=1`, `2`, `2`) va 1-qayta ishlash raundida tuzatildi.
  Ya’ni modelning birinchi qoralamasi hali ham ba’zan qoidani buzadi; yakuniy natijani dasturiy tekshiruv va revise ta’minlaydi.
  Qaysi qism dastlab nega yiqilgani logda yo‘q (progress faqat sonini beradi).
- 3 ta toza urinish modelning tasodifiy xatti-harakati bo‘yicha kafolat emas: avvalgi sinovda ham 2-urinish toza edi.
- `demo_scenarios.py` dagi yangi «flag» loglash yo‘li haqiqiy ishga tushishda bajarilmadi (WARN bo‘lmadi); u faqat
  funksiyalarni alohida chaqirib tekshirildi.
- Oxirgi urinishdagi chuqur tadqiqot DOCX ida `¹`, `**` va «Xulosa:» yorlig‘i yo‘qligi tekshirildi.
- GPU (RTX 3060) da hali ham sinalmagan.

Shu bilan 5-bo‘limdagi 1–4-bandlar shu qayta sinovda takrorlanmadi; 5–8-bandlar o‘z kuchida.
