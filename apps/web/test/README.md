# `src/lib` unit testlari

Brauzer yordamchilari (`readSse`, `errorFrom`, `safeNext`) uchun kichik testlar: stek, tarmoq va soxta backend
javoblari yo‘q — faqat funksiyalarning o‘zi. Yangi dependency talab qilinmaydi (Node ≥ 22.7, `node:test`).

```bash
cd apps/web
node --experimental-transform-types --import ./test/register.mjs --test test/lib.test.ts
```

`register.mjs` `@/...` importlarini `src/` ga yo‘naltiradi (`tsconfig.json` dagi `paths` bilan bir xil).
Hozircha CI ga ulanmagan (`.github/workflows/ci.yml` — DevOps jamoasi fayli).
