# 5-bosqich: tekshiruv natijalari (2026-12-19)

Bu hujjatga faqat haqiqatda bajarilgan sinovlar yozilgan. To‘liq loglar `docs/audit/logs/` papkasida
saqlangan. Natijalar taxmin qilinmagan: har bir qator logdan olingan.

## Muhit

- Butun stek `docker compose up -d --build --wait` bilan ishga tushirildi: api, worker (Docling bilan), web,
  postgres va alohida konteynerdagi Ollama.
- Til modeli: lokal `gemma4:e4b`, faqat CPU da (GPU yo‘q). Bulut o‘chiq (`LLM_CLOUD_ENABLED=false`).
- Ilmiy manbalar haqiqiy API lar: OpenAlex, Crossref, arXiv. Semantic Scholar va Scopus kalitsiz, shuning uchun
  `not_configured` holatida va namuna natija qaytarmaydi.

## 1. Namoyish senariylari: `demo_scenarios.py --repeat 1 --expect-llm --render --deep`

### Ishga tushirish 1 — kod `4f5354a`
Log: [`logs/2026-12-19-stage5-demo-run1-4f5354a.log`](logs/2026-12-19-stage5-demo-run1-4f5354a.log)

Mashina qayta yuklangandan keyingi birinchi urinish darhol to‘xtadi: Ollama hali tayyor emas edi va so‘rov
503 «Til modeli hozir mavjud emas» bilan qaytdi (`RESULT: failed in repetition 1`). Model yuklangach
(~43 s) skript qayta ishga tushirildi va quyidagi natija olindi.

| Senariy | PASS | WARN | FAIL |
|---|---|---|---|
| Kirish (vaqtinchalik foydalanuvchi) | 1 | 0 | 0 |
| 1 — Tadqiqotchi (qidiruv, kutubxona, PDF → Docling, [n] iqtibosli javoblar) | 15 | 0 | 0 |
| 2 — Iqtisodchi (panel FE/RE + Hausman, AI sharhi, ETS prognoz) | 8 | 0 | 0 |
| 3 — Hisobot (APA va GOST DOCX, LibreOffice orqali PDF) | 16 | 0 | 0 |
| 4 — Tadqiqot yordamchisi (mavzu, metodologiya, gipoteza, tavsiyalar, chuqur tadqiqot) | 22 | 0 | 0 |
| Tozalash | 1 | 0 | 0 |

Natija: `=== 1/1 passed in 2605 s ===`, ogohlantirishsiz. Chuqur tadqiqot 1543 s davom etdi: 3 ta kichik savol,
12 ta manba, 1 marta qayta yozish, yakuniy tekshiruv `ok=True`.

**DOCX ni qo‘lda o‘qiganda topilgan va avtomatik tekshiruv sezmagan kamchiliklar:**
1. Model har bir qism boshida sarlavhani yana yozgan, shuning uchun hujjatda «Kirish / Kirish» kabi takrorlar
   paydo bo‘lgan.
2. Xulosa 600 tokenli chegarada gap o‘rtasida uzilgan («Ochiq savol sifatida, invest»), lekin tekshiruv
   o‘tgan.
3. Matnda yolg‘iz `*` qatorlar qolgan.

Ular `7c5c6e4` commitida tuzatildi:
- takroriy sarlavha va yolg‘iz Markdown belgilari olib tashlanadi;
- javob token chegarasiga yetsa, qism «uzilgan» deb belgilanadi, tekshiruvdan o‘tmaydi va qayta yoziladi;
- qayta yozilgandan keyin ham uzilgan qism oxirgi to‘liq gapgacha qisqartiriladi va ogohlantirish beriladi;
- kirish va xulosa uchun chegara 600 dan 900 tokenga oshirildi.

Bularning hammasiga 10 ta yangi unit test yozildi.

### Ishga tushirish 2 — yakuniy kod `7c5c6e4`
Log: [`logs/2026-12-19-stage5-demo-run2-7c5c6e4.log`](logs/2026-12-19-stage5-demo-run2-7c5c6e4.log)

| Senariy | PASS | WARN | FAIL |
|---|---|---|---|
| Kirish | 1 | 0 | 0 |
| 1 — Tadqiqotchi | 15 | 0 | 0 |
| 2 — Iqtisodchi | 8 | 0 | 0 |
| 3 — Hisobot | 16 | 0 | 0 |
| 4 — Tadqiqot yordamchisi | 22 | 1 | 0 |
| Tozalash | 1 | 0 | 0 |

Natija: `=== 1/1 passed in 3763 s ===`, 1 ta ogohlantirish bilan.

Chuqur tadqiqot 2745 s davom etdi:
- 4 ta kichik savol, 20 ta manba, ularning hammasida DOI yoki URL bor;
- 2 tur qayta yozish bo‘ldi: dastlab 3 ta qism, keyin 2 ta qism tekshiruvdan o‘tmagan edi;
- yakunda **«Kirish» qismi tekshiruvdan o‘tmagan** holda qoldi: matn javob uzunligi chegarasida uzilgan va
  1 ta xatboshida manbaga ishora yo‘q;
- shu qism natijada ham, DOCX da ham ogohlantirish bilan belgilangan. Bu tizim ishlashi kerak bo‘lgan yo‘l:
  tekshiruvdan o‘tmagan qism «tasdiqlangan» deb ko‘rsatilmaydi.

DOCX da takroriy sarlavhalar endi yo‘q, uzilgan qism esa to‘liq gap bilan tugaydi.

## 2. Regressiya: `smoke_test.py --expect-llm` (butun stek, kod `4f5354a`)
Log: [`logs/2026-12-19-stage5-smoke-4f5354a.log`](logs/2026-12-19-stage5-smoke-4f5354a.log)

- 61 ta PASS, 0 ta WARN, 0 ta FAIL, `ALL PASSED`.
- Tekshirilgan modullar: auth, chat (SSE, maxfiylik bo‘yicha marshrutlash), ilmiy qidiruv, PDF yuklash va
  savol-javob, tahlil, World Bank, AI sharhi, kutubxona, adabiyotlar sharhi, DOCX hisobot, va 5-bosqichdan:
  usullar katalogi, gipoteza testi, metodologiya, tavsiyalar, mavzular.
- Smoke ga chuqur tadqiqot API si uchun qo‘shilgan blok (navbatga qo‘yish, ro‘yxat, o‘qish, o‘chirish, shaxsiy
  ma’lumot → 422) ushbu ishga tushirishdan **keyin** yozilgan. U lokal stekda ishga tushirilmagan: birinchi
  marta CI dagi compose e2e ishida bajariladi.

## 3. Avtomatik testlar

- Backend `uv run pytest -q`, haqiqiy Postgres+pgvector bilan: **392 passed, 15 deselected**. Deselected bo‘lganlar
  `live`, `docling` va `docx_render` markerlari: ular alohida CI ishlarida bajariladi.
- `ruff check` va `ruff format --check` toza (174 fayl).
- Web, `feature/research` da: `npm run lint`, `npm run typecheck` va `npm run build` o‘tdi (11 ta marshrut,
  `/research` va `/reports` ham).

## 4. Nima soxta (mock) bilan, nima haqiqiy model bilan tekshirilgan

| Funksiya | Haqiqiy `gemma4:e4b` bilan | Faqat soxta LLM yoki mock bilan |
|---|---|---|
| A1 mavzu yordamchisi (OpenAlex trendi va [n] iqtibosli mavzular) | ✅ demo 1 va 2 | unit va integratsiya testlari |
| A5 metodologiya (usullar faqat katalogdan, H0/H1) | ✅ demo 1 va 2, smoke | testlar |
| A6 gipoteza testi (panel/OLS; hukmni dastur chiqaradi, AI emas) | ✅ demo va smoke; LLM ishlatilmaydi | — |
| B10 dalilga asoslangan tavsiyalar ([R] + [n]) | ✅ demo 1 va 2, smoke | testlar |
| Chuqur tadqiqot (LangGraph, worker, DOCX bo‘limi) | ✅ demo 1 va 2 | 26 ta graf testi (soxta LLM va soxta qidiruv) |
| Chuqur tadqiqot API si (smoke dagi yangi blok) | ⏳ faqat CI da bajariladi | integratsiya testlari |
| `/research` web tablari (mavzu, metodologiya, tavsiyalar, chuqur tadqiqot) | ❌ brauzerda haqiqiy server bilan **sinalmagan** | Playwright va `page.route` mocklari |
| UI yangilanishi (`feature/ui-refresh`, alohida PR) | ❌ haqiqiy server bilan sinalmagan | Playwright mocklari, yorug‘ va qorong‘i rejim, 1280 va 390 px |

## 5. Qolgan kamchiliklar va cheklovlar (haqiqiy model natijasidan)

- **Chuqur tadqiqot sekin.** CPU dagi `gemma4:e4b` bilan bir ishga tushirish 26–46 daqiqa oladi. Namoyishda
  natijani oldindan tayyorlab qo‘yish yoki GPU kerak.
- **Kirish qismi uzun chiqadi.** 900 token ham yetmagan bo‘lishi mumkin: ikkinchi ishga tushirishda kirish
  qismi uzilgan. Tizim buni belgilaydi, lekin matn qisqaroq bo‘lib qoladi.
- **Markdown qoldiqlari.** Model ba’zan `\*1.` yoki `*kursiv*` yozadi va DOCX da ular xom matn bo‘lib ko‘rinadi
  (kosmetik muammo).
- **Mazmun mosligi tekshirilmaydi.** Tekshiruv faqat iqtiboslar va raqamlarni tekshiradi. Masalan, xususiylashtirish
  haqidagi maqola investitsiya da’vosiga dalil qilib keltirilgan. Shuning uchun AI matni ostida «asl
  manbalardan tekshiring» degan ogohlantirish bor.
- **Takroriy gipoteza.** Metodologiyada model bir xil spetsifikatsiyali ikkita gipoteza (H1 = H2) taklif qilgan.
  Takrorlarni olib tashlash hali yo‘q.
- **Tavsiyalar pooled modelga urg‘u beradi.** Tavsiya matni Hausman tanlagan FE natijasi o‘rniga pooled modelning
  ahamiyatli koeffitsientiga urg‘u bergan. Raqamlar to‘g‘ri (tekshiruv o‘tgan), lekin talqin tanlovi zaif.
- **Muallif nomlari.** O‘zbekcha ismlarda muallif familiyasi noto‘g‘ri ajratilishi mumkin (masalan, «kizi»).
  Bu ilmiy bazadagi metama’lumotdan keladi.
- Usullar katalogidagi 4 ta usul EconoAI da hisoblanmaydi. Hausman uchun alpha 0.05 ga qotirilgan. Web da
  `time_effects` tugmasi yo‘q. Chuqur tadqiqotda checkpoint yo‘q: worker qayta ishga tushsa, ish xato bilan
  tugaydi.
- DOCX Microsoft Word da sinalmagan, faqat LibreOffice da.
