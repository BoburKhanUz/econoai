# `src/lib` unit testlari

Brauzer yordamchilari (`readSse`, `errorFrom`, `safeNext`/`loginUrl` — `loginRedirect.test.ts`, ochiq yo‘naltirishdan himoya, `plainMath`, UX-1 yordamchilari — `ux.test.ts`: Ctrl+Enter, oxirgi to‘plam tanlovi, hisobotga run qo‘shish, namuna savollar, mavzu sarlavhalari; parol formalari tekshiruvi — `passwordForm.test.ts`; suhbat javobi holati va qadamlari, biriktirilgan fayllar — `turnView.test.ts`) uchun kichik testlar: stek, tarmoq va soxta backend
javoblari yo‘q — faqat funksiyalarning o‘zi. Yangi dependency talab qilinmaydi (Node ≥ 22.7, `node:test`).

```bash
cd apps/web
npm test   # test/*.test.ts hammasi; bitta fayl:
node --experimental-transform-types --import ./test/register.mjs --test test/lib.test.ts
```

`register.mjs` `@/...` importlarini `src/` ga yo‘naltiradi (`tsconfig.json` dagi `paths` bilan bir xil).
CI da `frontend` ishida `npm test` sifatida ishlaydi.
