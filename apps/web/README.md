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
