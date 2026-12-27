# ADR-027: Chatga asoslangan interfeys — suhbat ichidagi tahlil (1-bosqich)

**Holat:** Qabul qilingan (backend `app/chat/analysis_turn.py`, `POST /api/chat/conversations/{id}/analyze`,
`messages.analysis_run_id` va `messages.dataset_id` — migratsiya 0013; web — `components/chat/`, `ChatApp.tsx`,
bosh sahifadagi yozish maydoni).

**Sana:** 2026-12-27

## Kontekst
- Foydalanuvchi fikri: «Interfeys AI dek emas, UX yoqmayapti». Tahlil uchun alohida sahifaga o‘tish, vosita va
  ustunlarni tanlash kerak edi. Chat esa faqat umumiy savollarga javob berardi.
- AI tahlil yordamchisi (`app/analysis/assistant.py`, ADR-012/013) allaqachon savoldan vosita tanlaydi, dastur
  hisoblaydi, AI sharhlaydi va sharhdagi raqamlar tekshiriladi. Bu oqim faqat `/analysis` sahifasida edi.
- Bu modul emas: A va B modullariga kirish yo‘li (platforma infratuzilmasi). Yangi dependency yo‘q.

## Qaror
1. **Tahlil — suhbatning bir qadami.** `POST /api/chat/conversations/{id}/analyze` (`dataset_id`, `question`)
   mavjud `assistant.prepare` + `assistant.stream_ask` ni o‘raydi va hodisalarni o‘zgartirmay uzatadi. Oldidan
   `turn` (foydalanuvchi xabari saqlandi), oxirida `saved` (javob saqlandi, `run_id`) hodisasi qo‘shiladi.
   Ixtiyoriy `tool` va `params` berilsa, vositani model tanlamaydi: shu vosita hisoblanadi, model faqat sharhlaydi.
2. **Saqlash.** Foydalanuvchi xabarida `dataset_id`, AI javobida `analysis_run_id` (ikkalasi ham
   `ON DELETE SET NULL`): run yoki fayl o‘chirilsa, sharh matni suhbatda qoladi. Jadval va grafik har safar
   saqlangan run dan olinadi — xabarda raqam nusxasi saqlanmaydi (CLAUDE.md 10-qoida).
3. **Rejimni qoida tanlaydi, LLM emas.** Fayl biriktirilgan bo‘lsa — tahlil, aks holda oddiy chat. LLM
   yo‘naltirgich (router) 1-bosqichda yo‘q: xato yo‘nalish ehtimolini va qo‘shimcha model chaqiruvini oldini oladi.
4. **Maxfiylik.** Suhbat maxfiy bo‘lsa, tahlil ham faqat lokal modelda. Maxfiy fayl biriktirilsa yoki savolda
   shaxsiy ma’lumot aniqlansa, suhbat maxfiy bo‘lib qoladi (sabab `sensitive_data`) va buni qaytarib bo‘lmaydi.
5. **Keyingi savollar.** Tahlil sharhi suhbat tarixiga (`history_for_model`) kiradi — fayl ajratilgandan keyin
   oddiy chatda shu natija haqida so‘rash mumkin. Faqat to‘liq javoblar tarixga kiradi.
6. **Web.** Yozish maydonida «Ma’lumot fayli» tugmasi (CSV/XLSX yuklash yoki oldin yuklanganini tanlash).
   Javobda AI qadamlari ko‘rinadi: Reja → Hisob → Sharh → Tekshiruv, so‘ng mavjud natija kartasi (`RunCard`,
   `inChat` rejimi: qayta sharhlash va o‘chirish tugmalarisiz). Kirgan foydalanuvchining bosh sahifasida katta
   yozish maydoni: savol (va fayl) `/chat?q=…&d=…` orqali chatda darhol yuboriladi.

## Oqibatlar
- `/analysis` sahifasi o‘zgarmaydi: qo‘lda vosita tanlash, World Bank/SIAT/IMF importi u yerda qoladi.
- Hujjatlar (PDF) va ilmiy qidiruv chatga hali ulanmagan — keyingi bosqichlar. Ular uchun ham shu naqsh:
  alohida endpoint, qoida bo‘yicha rejim, natija saqlangan obyektdan.
- Uzilgan oqim (`client_disconnected`) javobni `partial` qilib saqlaydi; run hisoblangan bo‘lsa, u bog‘lanadi.
