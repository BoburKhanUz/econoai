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
   (c) aniq ibora («maqolalarni top») → qidiruv, model chaqirilmaydi; (d) dastur biladigan ikki ko‘rsatkich va
   «bog‘liq/ta’sir» so‘zi → rasmiy ma’lumot va hisob (kichik model bu savolni goh chatga, goh qidiruvga
   yuborardi); (e) qolganida model bitta qisqa JSON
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
7. **Qayta yozish** (2026-12-29, `/turn` va `/analyze` da `replace: true`). Faqat oxirgi savolga, o‘sha fayllar bilan;
   aks holda 409. Savol ikkinchi marta saqlanmaydi, model eski javobni ko‘rmaydi. Yangi javob eskisining o‘rniga
   **tugagandan keyingina** yoziladi: xato, uzilish, to‘xtatish yoki bo‘sh qidiruvda tugallangan eski javob joyida
   qoladi (`saved.message_id: null`). Avvalgi hisob (`analysis_runs`) o‘chirilmaydi.

## O‘lchov (haqiqiy lokal model, 2026-12-27)
Router 18 ta o‘zbekcha savolda sinaldi: 18/18 to‘g‘ri; 15 tasini model (1.3–10 s), 3 tasini (d) qoida tanladi.
Prompt va (d) qoida shu savollarning bir qismi bo‘yicha sozlangan, shuning uchun yangi savollarda aniqlik pastroq
bo‘lishi mumkin. Sozlash davomidagi oraliq natijalar: 12/13, 11/12, 8/10, 17/18 — xatolarning ko‘pi «X va Y
bog‘liqmi?» turidagi savollar edi, (d) qoida shu sabab qo‘shildi.

## Oqibatlar
- Aniq bo‘lmagan savolda bitta qo‘shimcha qisqa model chaqiruvi bor (kechikish).
- Kichik model noto‘g‘ri vosita tanlashi mumkin; foydalanuvchi rejimni qo‘lda tanlab tuzatadi.
- `/search` va `/documents` sahifalari o‘zgarmaydi.
- Rasmiy statistika (`data` vositasi: SIAT, World Bank) shu yo‘naltirgich orqali ishlaydi — ADR-029.
