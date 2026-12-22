# apps/web — EconoAI frontend

Next.js 16 + TypeScript (App Router). Barcha UI matnlari — `src/i18n/uz.ts` (o‘zbek, lotin).

## Backend bilan aloqa
Brauzer faqat `/api/*` ga so‘rov yuboradi. `src/app/api/[...path]/route.ts` uni
`API_INTERNAL_URL` (default `http://localhost:8000`) ga **ishga tushish vaqtida** yo‘naltiradi —
bir xil image lokal va serverda ishlaydi (ADR-007), CORS kerak emas.

## Sahifalar
| Yo‘l | Mazmuni |
|---|---|
| `/` | tizim va til modellari holati |
| `/login`, `/register` | kirish; taklif kodi bilan ro‘yxatdan o‘tish (yopiq bo‘lsa, xabar chiqadi) |
| `/chat` | suhbatlar, SSE oqimi (`src/lib/chatStream.ts`), maxfiy suhbat, lokal/bulut belgisi |
| `/search` | AI so‘rov generatori (Scopus so‘rovi faqat matn), ko‘p manbali qidiruv, manba holati, DOI havolalari |
| `/documents` | PDF yuklash (xom body), tahlil holati, maxfiy belgisi, [n] iqtiboslar bilan savol-javob (`src/lib/askStream.ts`) |
| `/analysis` | CSV/XLSX va World Bank to‘plamlari, tozalash hisoboti, vositalar (qo‘lda), SVG grafiklar, AI yordamchi — tasdiqlanmagan raqamlar belgilanadi (`src/lib/analysisStream.ts`) |
| `/research` | Tadqiqot yordamchisi (5-bosqich). «Mavzu» (`#mavzu`): SSE oqimi (`src/lib/researchStream.ts`) — bosqichlar, OpenAlex/Scopus so‘rovi (natija emas), yillik nashrlar diagrammasi (joriy yil shtrixlangan, jadval ko‘rinishi), o‘sish, provenance, [n] manbalar va kutubxonaga saqlash, iqtibos/raqam tekshiruvi. «Metodologiya va gipoteza» (`#metodologiya`): katalogdagi usullar (DOI bilan), tadqiqot savollari, gipotezalar va «Tekshirish» — natija dasturda hisoblanadi, `/analysis?dataset=<id>#run-<n>` havolasi bilan |

## AI oqimlari: «Qayta urinish» (FE-4)
Barcha SSE oqimlari `readSse` (`src/lib/chatStream.ts`) orqali o‘qiladi. Oqim uzilsa (`stream_cut`), server `error`
hodisasini yuborsa yoki so‘rov xato bilan tugasa, sahifa umumiy `src/components/ui/RetryError.tsx` ni ko‘rsatadi:
xabar, ko‘rsatilgan matn to‘liq bo‘lmasa — «to‘liq emas» belgisi va «Qayta urinish» tugmasi (`data-testid="retry"`).
Tugma **oxirgi so‘rovni o‘zgartirmasdan** qayta yuboradi (forma keyin tahrirlangan bo‘lsa ham). «To‘xtatish»
bosilganda tugma chiqmaydi — «To‘xtatildi.» xabari qoladi. Qoidalar `src/lib/streamFailure.ts` da (unit test:
`test/streamFailure.test.ts`). `/analysis` dagi tahlil kartasida (`RunCard`) alohida tugma yo‘q: u yerda mavjud
«Qayta sharhlash» tugmasi xuddi shu so‘rovni qayta yuboradi, «to‘liq emas» izohi xabar matniga qo‘shiladi. Chatda qayta urinish savol pufakchasini takrorlamaydi: uzilgan javob «to‘liq emas» belgisi bilan
qoladi, yangi javob uning ostiga qo‘shiladi. Birinchi urinish serverga yetib borgan bo‘lsa, backend savolni har
yuborishda saqlaydi — suhbat qayta ochilganda savol ikki marta ko‘rinadi.

Sessiya `httpOnly` cookie da turadi, shuning uchun JavaScript tokenni ko‘rmaydi. Proxy `X-Forwarded-Host` ni
uzatadi (backenddagi CSRF tekshiruvi uchun) va bir nechta `Set-Cookie` header larini saqlaydi.

## Buyruqlar
Node.js ≥ 20.9 kerak.

```bash
cd apps/web && npm ci
```

```bash
npm run dev
```

```bash
npm run lint && npm run typecheck && npm run build
```

Backend lokal ishlamasa, sahifada "Backend bilan aloqa yo‘q" chiqadi — bu kutilgan holat.
