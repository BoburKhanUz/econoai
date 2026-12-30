# Brauzer e2e testlari (Playwright)

Haqiqiy ishlab turgan stekka qarshi (`docker compose`: web :3000 → api → postgres, worker, Ollama).
**So‘rovlar soxtalashtirilmaydi** (`page.route` yo‘q) — CLAUDE.md qoida 6. Qaror: `docs/decisions/ADR-017-playwright-browser-e2e.md`.
Yagona istisno — `15-ux-fewer-steps` (pastda): LLM ni ishga tushirmaslik uchun u Ctrl+Enter so‘rovini serverga
yetmasdan `route.abort()` bilan to‘xtatadi (natija ko‘rsatilmaydi), mavzu, «To‘xtatish» va tayyor hisobot testlarida esa javob
faqat shu fayl ichidagi **NAMUNA** (`route.fulfill`) — ilova kodida soxta javob yo‘q.

## Ishga tushirish

```bash
docker compose up -d --wait            # repozitoriy ildizida, .env bilan
cd apps/web && npm ci
npx playwright install chromium        # bir marta (brauzer o‘rnatilmagan bo‘lsa)
NO_PROXY=localhost,127.0.0.1 npx playwright test --trace off
```

Global setup vaqtinchalik foydalanuvchi yaratadi (`docker compose exec -T api python -m app.cli create-user ...
--password-stdin`), teardown uni o‘chiradi (`delete-user`). Testlar o‘zi yaratgan dataset, suhbat va chuqur
tadqiqotni o‘chiradi.

| O‘zgaruvchi | Ma’nosi |
|---|---|
| `E2E_BASE_URL` | web manzili (sukut: `http://localhost:3000`) |
| `E2E_COMPOSE_DIR` | `docker-compose.yml` va `.env` turgan papka (sukut: repozitoriy ildizi) |
| `E2E_EXPECT_LLM=1` | lokal model javob berishi shart (CI). Bo‘lmasa, o‘zbekcha «javob olinmadi» holati ham qabul qilinadi |
| `E2E_CHROMIUM_EXECUTABLE` | boshqa Chromium binari (faqat berilganda ishlatiladi) |
| `E2E_APP_CLI` | `app.cli` uchun boshqa buyruq (compose’siz lokal backend uchun, masalan `uv run --directory <repo>/services/api python -m app.cli`; `DATABASE_URL` meros qilinadi). Berilmasa — `docker compose exec -T api python -m app.cli` (CI) |
| `E2E_EXPECT_CITATIONS=1` | (`E2E_EXPECT_LLM=1` bilan) hujjat javobida kamida bitta to‘g‘ri `[n]` havola bo‘lishi shart (`18-documents-ocr`). Haqiqiy namoyish modeli uchun; CI dagi kichik model (64 token) `[n]` yozmaydi (smoke: `cited=[]`), shuning uchun CI da berilmaydi — unda havolasiz javobga serverning «manba raqami ko‘rsatilmagan» ogohlantirishi chiqishi tekshiriladi |
| `E2E_EXPECT_PLAN=1` | (`E2E_EXPECT_LLM=1` bilan) model savolning o‘zidan to‘g‘ri tahlil vositasini (`19`) va qidiruv so‘zlarini (`20`) chiqarishi shart. Haqiqiy namoyish modeli uchun; CI dagi kichik model uchun berilmaydi |
| `E2E_SIAT_LIVE=0` | `16-siat-import` va `21-chat-data` ni o‘tkazib yuborish (stekdan `api.siat.stat.uz` ga chiqish bo‘lmasa). Sukut — ishga tushadi |

## Testlar
| Fayl | Nima tekshiriladi | LLM |
|---|---|---|
| `01-auth` | kirish formasi, noto‘g‘ri parol (o‘zbekcha xato), chiqish va sessiya bekor qilinishi; kirmagan foydalanuvchi har bir himoyalangan sahifadan `/login?next=...` ga («avval kiring»), kirgach o‘sha sahifa (`/research#chuqur` — hash bilan) ochiladi; tashqi `next` e’tiborsiz (FE-5) | yo‘q |
| `02-navigation` | yon panel va «Vositalar»: har bir sahifa xatosiz ochiladi; kirgan foydalanuvchi bosh sahifadan suhbatga o‘tadi; suhbatlar manzilda turadi, ro‘yxatdan ochiladi va nomi bo‘yicha topiladi; 390px da gorizontal siljish yo‘q; 360px da maydon tugmalari ichida qoladi; suhbat tugmalari yuqori panelda, maydon shrifti 16px dan kichik emas; noto‘g‘ri manzil o‘zbekcha; mobil menyu | yo‘q |
| `03-analysis` | `demo/data/hududlar_panel_2010_2025.xlsx` yuklash, panel model (FE/RE/Hausman), «Hisoblangan natija» | yo‘q |
| `03b-var-irf` | respublika qatorlari (16 yil): IRF qo‘lda (1-farqlar, Cholesky tartibi, grafik, qisqacha jadval, yig‘ilgan qadamlar jadvali 95% ustunlari bilan), VAR (lag tanlash, koeffitsientlar, barqarorlik), Johansen — 16 kuzatuvda o‘zbekcha rad etish | yo‘q |
| `04-methodology` | usullar katalogi: 8 ta usul, har biri DOI havolasi bilan; metodologiya oqimi (SSE): jarayon belgisi, natija kartalari yoki o‘zbekcha xato (faqat tuzilma, sifat emas) | yo‘q / ha |
| `05-search` | haqiqiy qidiruv (OpenAlex, Crossref, arXiv): DOI havolalari va manba; manba javob bermasa — o‘zbekcha holat; tanlangan bazalar so‘raladi, noto‘g‘ri yil bilan qidirilmaydi, ish kutubxonaga saqlanadi | yo‘q |
| `06-chat-llm` | SSE chat: oqim, AI kartasi, «Lokal» belgisi, tugash (faqat tuzilma, sifat emas) | ha |
| `07-deep-research` | chuqur tadqiqot navbatga qo‘yiladi, holat belgisi, o‘chirish (to‘liq bajarilishi kutilmaydi) | yo‘q* |
| `08-admin` | oddiy foydalanuvchiga «Boshqaruv» menyusi yo‘q va `/admin` rad etiladi; administrator foydalanuvchini faolsizlantiradi (seansi tugaydi, kira olmaydi), qayta faollashtiradi va rolini almashtiradi; web orqali foydalanuvchi qo‘shadi (vaqtinchalik parol bir marta ko‘rsatiladi, nusxalash, takroriy email rad etiladi, ro‘yxatda parol yo‘q), vaqtinchalik parol bilan kirish, `/account` da parolni o‘zgartirish (noto‘g‘ri joriy parol, mos kelmaslik; boshqa seans tugaydi), «Parolni tiklash» (barcha seanslar tugaydi, faqat yangi parol ishlaydi); ismni o‘zgartirish yon panelda darhol ko‘rinadi; umumiy ko‘rinish, vazifalar, harakatlar tarixi va tizim bo‘limlari | yo‘q |
| `09-session` | seans tugaganda himoyalangan so‘rov `/login?next=...&expired=1` ga yo‘naltiradi, «Seans tugagan» xabari, qayta kirgach o‘sha sahifaga qaytish (tashqi manbaga so‘rov ketmaydi) | yo‘q |
| `10-long-format` | SIAT ko‘rinishidagi keng XLSX (yillar ustunlarda; test ichida yaratiladi): katakchasiz — keng jadval, «Uzun formatga o‘tkazish» bilan — `Hudud`/`Yil`/`Qiymat`, qatorlar soni va ko‘rinish (D-03) | yo‘q |
| `11-documents-qa-llm` | PDF yuklash (Docling, worker), hujjat bo‘yicha savol: javob, manba kartasi bosilganda hujjatning asl matni, tekshiruv natijasi (R-6: soxta [n] belgilari matnda va ogohlantirishda bir xil; faqat tuzilma, sifat emas). Faqat `E2E_EXPECT_LLM=1` da | ha |
| `12-documents` | noto‘g‘ri fayllar (matn, eski `.doc`, bo‘sh) o‘zbekcha rad etiladi; test ichida yaratilgan DOCX yuklanadi, worker tahlili «Tayyor» (yoki «Xato» sababi bilan — test yiqiladi), parchalar soni API bilan bir xil, yangi hujjat o‘zi tanlanadi va savol namunalari chiqadi, «Maxfiy» belgisi, o‘chirish (QA-4); ro‘yxat bo‘sh bo‘lsa yuklash joyi, sudrab tashlangan fayl maxfiy bo‘lib yuklanadi | yo‘q |
| `13-reports` | kutubxona (ikki haqiqiy nashr, API orqali saqlanadi): APA va GOST matni server formatlagani bilan bir xil; DOI shakli (noto‘g‘ri DOI — o‘zbekcha xato, bor DOI — «kutubxonada bor»); hisobot quruvchisi qayta yuklashda saqlanadi; DOCX yuklab olinadi (fayl nomi, `PK` zip, sarlavha, bo‘lim matni, adabiyotlar ro‘yxati va DOI lar); manbani o‘chirish (QA-4) | yo‘q |
| `14-home-siat` | oddiy foydalanuvchiga tizim holati bo‘limi ko‘rsatilmaydi; SIAT demo fayli — manba, litsenziya havolasi va «Manba» varag‘i | yo‘q |
| `15-ux-fewer-steps` | oxirgi to‘plam qayta ochiladi, ma’lumot manbalari bittadan ochiladi; yangi natija kartasi ko‘rinadi, «Hisobotga qo‘shish» → `/reports` (takrorlanmaydi); namuna savollar maydonni to‘ldiradi (yubormaydi); tahlilda Enter yuboradi, Shift+Enter — yangi qator, tadqiqotda Ctrl+Enter (`route.abort`); ma’lumotsiz yozilgan savol to‘plam tanlangach yuboriladi; tavsiyalarda eng yangi natija tanlangan; mavzu → metodologiya, «To‘xtatish» va tayyor chuqur tadqiqot hisobotini o‘qish (NAMUNA javoblar bilan); bosh sahifa mehmonga ochiladi, `.env` maslahati faqat administratorga | yo‘q |
| `16-siat-import` | SIAT bloki (ADR-019) **haqiqiy backend va haqiqiy SIAT portali** bilan (soxtalashtirish yo‘q): blok ochiq va World Bank’dan yuqorida; «aholi» qidiruvi → 246 belgilanadi (yorliqda 14 hudud) → yillar 2015–2020 → import: so‘rov tanasi (sukutlar yuborilmaydi), yangi to‘plam tanlanadi va eslab qolinadi, 84 qator, «SIAT (stat.uz)» belgisi, manba (CC BY 4.0, siat.stat.uz, API so‘rovi havolasi, «varaq» matni yo‘q). Tez qidiruv chipi faqat haqiqiy qidiruvni boshlaydi; yillik + choraklik → ogohlantirish va tugma o‘chadi; teskari yillar — xato; blok yopilgani eslab qolinadi. Tarmoq kerak (`E2E_SIAT_LIVE=0` — o‘tkazib yuborish) | yo‘q |
| `17-imf-import` | IMF WEO bloki (ADR-021) **haqiqiy backend va haqiqiy `api.imf.org`** bilan: blok yopiq, sukut mamlakat `UZB`, manba havolalari; `NGDP_RPCH` qidiruvi → «UZB uchun ma’lumot bor» → belgilash (yorliqda IMF e’lon qilgan yillar, `countryYears`) → import: so‘rov tanasi faqat `{indicators, countries}`, yangi to‘plam tanlanadi va eslab qolinadi; qatorlar soni = haqiqiy yillar (prognoz yillari olinmaydi), API da `is_sample=false`, `stale=false`, `years` = birinchi yil…oxirgi haqiqiy yil; manba: IMF, «IMF ochiq SDMX API sidan…», «prognozlar kiritilmagan», `api.imf.org` so‘rov havolasi; tahlilda ochiladi: `imf_NGDP_RPCH` sukut ustun, «Tavsifiy statistika» — server hisobida `count` = qatorlar soni, ustun ma’nosi kartada. IMF javob bermasa yoki katalog/ma’lumot eski kesh nusxasi bo‘lsa — test **aniq xabar bilan yiqiladi** (o‘tkazib yuborilmaydi). Backend javobi 7 kunlik keshdan bo‘lishi mumkin (u ham haqiqiy IMF javobi, `stale=false`) | yo‘q |
| `18-documents-ocr` | skanerlangan PDF (ADR-020): test ichida yaratiladi — `e2e/fixtures/scanned-pdf.ts` o‘zimiz yozgan matnni brauzerda rasmga aylantiradi va matn qatlamisiz 1 betlik PDF (faqat JPEG) qiladi; worker (Docling + Tesseract): «Tayyor», API da `pages=1`, `ocr_pages=1`; sahifada OCR belgisi va ogohlantirishi (`doc-ocr`, «…» menyusida), o‘chirish. `E2E_EXPECT_LLM=1` da: shu hujjat bo‘yicha savol — xatosiz javob, ochilgan asl matnda OCR qilingan «Samarqand» so‘zi, kamida bitta to‘g‘ri `[n]` havola (berilgan parchaga), soxta `[n]` matnda va server ogohlantirishida bir xil (javob mazmuni baholanmaydi). CPU da OCR bir necha soniyadan (bo‘sh mashina) 8 daqiqagacha (band mashina) | yo‘q / ha |
| `19-chat-analysis` | suhbatda jadval faylini biriktirib savol: AI qadamlari, hisoblangan karta, tarixdan qayta ochish; vosita aniq berilgan tahlil (har qanday modelda); noaniq savolda AI variantlari va variantni bosish (`E2E_EXPECT_PLAN=1`); bosh sahifadagi yozish maydonidan suhbatga o‘tish (`/turn`); `/chat?d=…&q=…` havolasi; to‘xtatilgan javob savol bilan qoladi | ha |
| `20-chat-tools` | suhbat vositalari (`/turn`, haqiqiy bazalar va worker): «Ilmiy qidiruv» majburan — so‘rov tanasi, qadamlar, topilgan ishlar havolasi bilan, `[n]` bosilganda ish kartasiga o‘tish, tarixdan ochilganda kartalar joyida, «Word hisobot» fayli (savol va adabiyotlar ro‘yxati), yangi suhbatda «Avto»; ilmiy bazalar javob bermasa — ogohlantirish bilan qabul qilinadi. DOCX biriktirish — tayyor bo‘lguncha savolni yuborib bo‘lmaydi, manba kartasi bosilsa hujjatning asl matni yonda ochiladi (tarixdan ochilganda ham), hujjat biriktirilgan holda qoladi. «Qayta yozish» oxirgi javobning o‘rniga yozadi, «Word» faqat shu javobni beradi. Javob mazmuni baholanmaydi | yo‘q / ha |
| `21-chat-data` | suhbatda faylsiz savol (`/turn`, haqiqiy World Bank / SIAT): rasmiy ko‘rsatkichlar topiladi va manbaga havola bilan ko‘rsatiladi. `E2E_EXPECT_PLAN=1` da: savoldagi ikkala ko‘rsatkich yuklanadi, hisob va sharh chiqadi, davom savoli («endi prognoz qil») shu jadvalda bajariladi, tarixdan ochilganda kartalar joyida. Vosita qoida bilan tanlanadi, shuning uchun CI dagi kichik modelda ma’lumot topilmasa xato holati tekshiriladi. `E2E_SIAT_LIVE=0` da o‘tkazib yuboriladi | ha |
| `22-market` | talab va taklif masalasi (ADR-035): dastur yechadi, grafik (muvozanat, ortiqcha taklif va tanqislik, klaviatura), davom savoli, tarixdan ochilishi; formula bo‘lmasa so‘raydi | yo‘q |
| `23-library` | umumiy kutubxona (ADR-037): admin hujjatni hammaga ochadi (tasdiq bilan), oddiy foydalanuvchi uni «Umumiy kutubxona» bo‘limida ko‘radi va tanlaydi, lekin o‘zgartira yoki o‘chira olmaydi; o‘chirilsa, hammada yo‘qoladi | yo‘q |
| `24-practice` | amaliy mashg‘ulot masalalari (ADR-041): shartlar jadvalda, yechimlar oxirida, rasmiy ko‘rsatkich havolasi, «yana 2 ta», tarixdan ochilishi | yo‘q |

\* Navbatdagi ishni worker olishi mumkin; test uni darhol o‘chiradi.

Skan fixture’ni ko‘rib chiqish (matn qatlami yo‘q: `pdftotext` bo‘sh, `pdfimages -list` — 1 ta JPEG):
`node --experimental-transform-types --no-warnings=ExperimentalWarning e2e/fixtures/scanned-pdf.ts /tmp/skan.pdf`.

Har bir test sahifadagi ushlanmagan xato (`pageerror`) yoki `/api` dagi 5xx javobda yiqiladi (`fixtures.ts`).
UI matnlari `src/i18n/uz.ts` dan olinadi; backend xabarlari (`env.ts` → `BACKEND`) smoke test bilan bir xil.
