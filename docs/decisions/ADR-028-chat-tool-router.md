# ADR-028: Chatda vositani AI tanlaydi (ilmiy qidiruv va hujjatlar)

**Holat:** Qabul qilingan (backend `app/chat/routing.py`, `app/chat/tool_turn.py`,
`POST /api/chat/conversations/{id}/turn`, `messages.tool` va `messages.tool_data` — migratsiya 0014).

**Sana:** 2026-12-27

## Kontekst
- ADR-027 da tahlil suhbatga kirdi, lekin ilmiy qidiruv va hujjat bo‘yicha savol-javob alohida sahifalarda qoldi.
  «Bu haqda olimlar nima deydi?» degan savolga chat manbasiz javob berar edi yoki rad etardi.
- Vositalarning o‘zi tayyor va sinovdan o‘tgan: `connectors.service.run_search` (OpenAlex, Crossref, Semantic
  Scholar, arXiv), `documents.qa` (qidiruv, iqtibos tekshiruvi). Yangi modul ham, yangi dependency ham yo‘q.

## Qaror
1. **Tanlash tartibi.** (a) hujjat biriktirilgan → hujjatlar; (b) foydalanuvchi rejimni o‘zi tanlagan → shu vosita;
   (c) aniq ibora («maqolalarni top») → qidiruv, model chaqirilmaydi; (d) qolganida model bitta qisqa JSON
   javobda vositani tanlaydi. Noto‘g‘ri JSON, taklif qilinmagan vosita yoki model yo‘qligi → oddiy chat.
2. **LLM faqat tanlaydi.** U vosita nomini va qidiruv tushunchalarini beradi. So‘rov matnini `query_builder`
   tuzadi, ishlar faqat haqiqiy API lardan `Provenance` bilan keladi.
3. **Qidiruv javobi.** Annotatsiyasi bor ishlar oldinga qo‘yiladi va raqamlanadi; model faqat birinchi 6 tasining
   annotatsiyasini o‘qib, [n] bilan xulosa yozadi. Keyin kod tekshiradi: [n] ro‘yxatda bormi, raqamlar
   annotatsiyalarda bormi (`qa.answer_check`). Ish topilmasa yoki bazalar javob bermasa, matnni dastur yozadi.
4. **Saqlash.** Javob nimaga tayangani `messages.tool_data` da: ishlar (annotatsiya ≤ 1500 belgi) yoki hujjat
   parchalari. Bu nusxa ataylab: bazalar javobi vaqt o‘tishi bilan o‘zgaradi, suhbat esa o‘sha paytdagi manbani
   ko‘rsatishi kerak. Hujjat o‘chirilsa, uning parchalari suhbatlardan ham o‘chiriladi (javob matni qoladi).
5. **Maxfiylik.** Maxfiy suhbatda va savolda shaxsiy ma’lumot bo‘lganda qidiruv taklif qilinmaydi: qidiruv
   so‘zlari ham tashqariga chiqadi. Biriktirilmagan maxfiy hujjatni AI o‘zi o‘qimaydi. Maxfiy hujjat biriktirilsa,
   suhbat maxfiy bo‘lib qoladi.
6. **Hodisalar.** `turn`, `route`, `tool_data`, `start`, `delta`, `done` yoki `error`, oxirida doim `saved`.
   Manbalar javob matnidan oldin ko‘rinadi, shuning uchun model yo‘q bo‘lsa ham topilgan ishlar qoladi.

## Oqibatlar
- Aniq bo‘lmagan savolda bitta qo‘shimcha qisqa model chaqiruvi bor (kechikish).
- Kichik model noto‘g‘ri vosita tanlashi mumkin; foydalanuvchi rejimni qo‘lda tanlab tuzatadi.
- `/search` va `/documents` sahifalari o‘zgarmaydi.
- Rasmiy statistika (`data` vositasi: SIAT, World Bank) shu yo‘naltirgich orqali ishlaydi — ADR-029.
