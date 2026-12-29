# ADR-031: Suhbatdan Word hisobot

**Holat:** Qabul qilingan (backend `app/reports/conversation.py`, `POST /api/reports/conversations/{id}`,
web: suhbat sarlavhasidagi «Word hisobot»)
**Sana:** 2026-12-27

## Kontekst
- Hisobot (ADR-014) «Kutubxona va hisobotlar» sahifasida qo‘lda yig‘iladi. Suhbatda savol-javob, hisob va manbalar
  allaqachon tartib bilan turadi — foydalanuvchi ularni qayta terishi shart emas.
- Yangi modul emas: mavjud DOCX dvigateli ishlatiladi. Yangi dependency yo‘q.

## Qaror
1. **Har bir savol — bitta bo‘lim.** Sarlavha — savol matni. Hisoblangan javob mavjud `RunSection` orqali chiqadi:
   parametrlar, jadvallar, grafik, sharh va uning tekshiruvi, ma’lumot manbasi saqlangan run dan olinadi.
2. **Boshqa javoblar** (`AnswerSection`): matn va javob turi belgisi. Qidiruvda `[n]` belgilar hisobotning
   iqtibos uslubiga o‘giriladi, adabiyotlar ro‘yxatiga javobda keltirilgan ishlar (hech biri keltirilmagan bo‘lsa —
   topilganlarning hammasi) kiradi. Hujjat javobida parchalar hujjat nomi va beti bilan sanaladi; o‘chirilgan
   hujjat nomi ko‘rsatilmaydi. Manbasiz chat javobi «manbasiz, tekshirilmagan» deb belgilanadi.
3. **Model chaqirilmaydi**, matn qayta yozilmaydi (10-qoida). Tekshiruv ogohlantirishlari hisobotda ham ko‘rinadi.
4. **Mijoz tayyor javob yubora olmaydi:** `AnswerSection` faqat server ichida; `POST /api/reports/docx` uni rad etadi,
   shuning uchun begona matn «tekshirilgan AI javobi» bo‘lib chiqmaydi.
5. Tugallanmagan yoki xatoli javoblar va aniqlashtiruvchi savollar kiritilmaydi. Hisob bajarilib, sharhi uzilgan
   bo‘lsa, hisob sharhsiz kiradi. Chegara: 40 ta javob, 20 ta tahlil.
6. **Bitta javob** (2026-12-29): `message_id` berilsa, hisobotga faqat shu javob va uning savoli kiradi; raqamlash va
   adabiyotlar ro‘yxati shu javob uchun tuziladi. Begona yoki topilmagan javob — 404, tugallanmagani — 422.

## Oqibatlar
- Iqtibos uslubi API da tanlanadi (`style`: `apa` | `gost`), tugma APA beradi. Bo‘limlarni tanlash va tahrirlash
  kerak bo‘lsa — «Kutubxona va hisobotlar» sahifasi yoki Word ning o‘zi.
- Maxfiy suhbat hisoboti ham shu serverda tuziladi; tashqariga hech narsa yuborilmaydi.
