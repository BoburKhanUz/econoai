# apps/web — EconoAI frontend

Next.js 16 + TypeScript (App Router). Barcha UI matnlari — `src/i18n/uz.ts` (o‘zbek, lotin).

## Backend bilan aloqa
Brauzer faqat `/api/*` ga so‘rov yuboradi. `src/app/api/[...path]/route.ts` uni
`API_INTERNAL_URL` (default `http://localhost:8000`) ga **ishga tushish vaqtida** yo‘naltiradi —
bir xil image lokal va serverda ishlaydi (ADR-007), CORS kerak emas.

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
