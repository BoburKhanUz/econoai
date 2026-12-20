# ADR-017: Brauzer e2e testlari — Playwright, haqiqiy stek, so‘rovlarni soxtalashtirmasdan

**Holat:** Qabul qilingan (namoyishga tayyorgarlik).

**Kontekst:**
- Veb UI (`apps/web`, Next.js 16) shu paytgacha faqat Playwright `page.route` soxta javoblari bilan tekshirilgan.
  `scripts/smoke_test.py` esa API ni brauzersiz tekshiradi: tugmalar, formalar, sahifa xatolari va 390px ekran sinalmagan.
- Qoida 6: soxta ma’lumot va haqiqiy API natijasi aralashtirilmaydi. Qoida 5: sinalmagan narsa ishlayapti deb ko‘rsatilmaydi.
- Namoyish (2027-01-17) brauzerda bo‘ladi: UI haqiqiy stekda (web → proxy → api → postgres → worker → Ollama) ishlashi kerak.

## Qaror

1. **Kutubxona: `@playwright/test` 1.63.0** (`apps/web` devDependency, aniq versiya).
   - Litsenziya: Apache-2.0 (tranzitiv `playwright`, `playwright-core` ham Apache-2.0; macOS da ixtiyoriy `fsevents` — MIT).
   - Faol yuritiladi (Microsoft): 2026-09 dan 2026-12 gacha 8 ta reliz, oxirgisi 1.66.1 (2026-12-17).
   - 1.63.0 tanlandi, chunki ishlab chiqish muhitida o‘rnatilgan Chromium (revision 1243) aynan shu versiyaga mos:
     lokal brauzer yuklab olinmaydi. CI da brauzer `npx playwright install --with-deps chromium` bilan o‘rnatiladi.
     Yangilash — alohida, kichik o‘zgarish (`package.json` + lockfile).
   - Production image ga ta’sir yo‘q: paket faqat devDependency, brauzer `npm ci` da yuklanmaydi.

2. **Testlar haqiqiy stekka qarshi** (`apps/web/e2e/`, `playwright.config.ts`): `page.route` yoki boshqa so‘rov
   soxtalashtirish yo‘q. Global setup `docker compose exec api python -m app.cli create-user` bilan vaqtinchalik
   foydalanuvchi yaratadi, teardown uni o‘chiradi (bog‘liq yozuvlar kaskad bilan); testlar o‘zi yaratgan narsalarni
   (dataset, suhbat, chuqur tadqiqot) o‘chiradi. Har bir test sahifa xatosi yoki `/api` dagi 5xx javobda yiqiladi.
   - Qamrov: kirish/chiqish va o‘zbekcha xato; yon panel guruhlari va barcha sahifalar; 390px da gorizontal siljish yo‘q;
     panel regressiya («Hisoblangan natija»); 8 ta usul katalogi DOI bilan; haqiqiy ilmiy qidiruv (manba javob bermasa —
     o‘zbekcha holat qabul qilinadi, smoke test kabi); SSE chat (faqat tuzilma: oqim, AI kartasi, «Lokal», tugash);
     chuqur tadqiqot navbati va o‘chirish.
   - LLM javobi sifati baholanmaydi. `E2E_EXPECT_LLM=1` (CI) da lokal model javob berishi shart, aks holda
     o‘zbekcha «model javob bermadi» holati ham qabul qilinadi.

3. **CI:** mavjud `e2e` (Docker Compose) jobida smoke testdan keyin, stek ishlab turganida: Node 22, `npm ci`,
   Chromium o‘rnatish, `npx playwright test --trace retain-on-failure`; yiqilsa HTML hisobot artifact sifatida yuklanadi.
   Trace sukut bo‘yicha o‘chiq (`trace: "off"`).

- Muqobillar: Cypress (MIT, lekin bir nechta tab/SSE va bir nechta brauzer konteksti bilan ishlash noqulayroq, loyihada
  allaqachon Playwright tajribasi bor); faqat `smoke_test.py` (brauzer xatolari, a11y nomlari va layout ni ko‘rmaydi).

## Oqibatlar
- Yangi devDependency bitta (`@playwright/test`); runtime kodiga va Docker image ga o‘zgartirish yo‘q.
- CI e2e jobi 1–3 daqiqaga uzayadi (brauzer o‘rnatish + testlar). Testlar ketma-ket (`workers: 1`), CI da bitta qayta urinish.
- Tashqi ilmiy API lar uzilsa, qidiruv testi o‘tadi, lekin hisobotda ogohlantirish (annotation) qoldiradi.
- Ishga tushirish va muhit o‘zgaruvchilari: `apps/web/e2e/README.md`.
