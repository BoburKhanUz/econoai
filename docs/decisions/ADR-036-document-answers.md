# ADR-036: Hujjat bo‘yicha javob — bet raqami, asl matn va umumiy savollar

- **Holat:** Qabul qilingan
- **Sana:** 2026-12-29
- **Bog‘liq:** ADR-028 (chat vositalari), ADR-034 (yagona interfeys)

## Muammo
1. Javobdagi `[1]` o‘quvchiga hech narsa demaydi: kitobning qaysi beti ekanini bilish uchun ro‘yxatni ochish kerak edi,
   ro‘yxatda esa bo‘lakning faqat boshi (300 belgi) ko‘rinardi.
2. «Hujjatning qisqacha mazmunini ber» kabi savolda qidiriladigan mavzu yo‘q. Haqiqiy 106 betlik kitobda qidiruv havo
   ifloslanishi grafigi va qisqartmalar ro‘yxatini topdi, kitobning o‘z «Brief summary» bo‘limini emas.

## Qaror
- **Bet raqami.** Hujjat javobida belgi o‘rnida bet ko‘rsatiladi («48-bet»; bir nechta hujjat bo‘lsa, nomi bilan). Beti
  yo‘q Word faylda raqam qoladi. Model matni va tekshiruv o‘zgarmagan: model `[n]` yozadi, server uni tekshiradi.
- **Asl matn.** Belgi yoki karta bosilsa, o‘ngda bo‘lakning to‘liq matni ochiladi:
  `GET /api/documents/{id}/chunks/{chunk_id}` (faqat egasiga). Manba bilan birga `chunk_id` saqlanadi. Eski javoblarda u
  yo‘q — saqlangan boshlanishi ko‘rsatiladi va buni panel aytadi.
- **Gapni bo‘yash** (`apps/web/src/lib/quote.ts`) — oddiy qoida, model chaqirilmaydi: da’vodagi raqamlar (yil va
  foizsiz bir xonali sonlar hisobga olinmaydi), raqam bo‘lmasa bir tildagi so‘zlarning ko‘pi mos kelishi. Mos gap ikkitadan ko‘p yoki aniq
  bo‘lmasa, hech narsa bo‘yalmaydi: noto‘g‘ri bo‘yalgan gap bo‘yalmaganidan yomon.
- **Umumiy savol** (`app/documents/overview.py`). Savolda «mazmun», «nima haqida», «raqamlar» kabi so‘z bo‘lib, boshqa
  mavzu so‘zi bo‘lmasa, javob xulosa bo‘limlaridan olinadi; ular bo‘lmasa — kirish va xulosadan, ular ham bo‘lmasa —
  hujjat boshidan. «Raqamlar» so‘ralsa, raqami ko‘p bo‘laklar tanlanadi. Mavzu so‘zi bor har qanday savol avvalgidek qidiriladi.
- **Savol namunalari** hujjatning o‘zidan: uchta umumiy va eng katta raqamlangan bo‘lim haqida bitta
  (`GET /api/documents/{id}/sections`). Bo‘lim topilmasa, uchtasi qoladi.

## Oqibatlar
- Yangi kutubxona, jadval va migratsiya yo‘q; qayta indekslash kerak emas.
- O‘zbekcha da’vo inglizcha kitobdan faqat raqam orqali topiladi: raqamsiz gapda bo‘lak ochiladi, lekin bo‘yalmaydi.
- Umumiy savol so‘z ro‘yxati bilan aniqlanadi; ro‘yxatda yo‘q ibora oddiy qidiruvga tushadi.
- «Hujjatlar» sahifasidagi savol-javob saqlanmaydi, shuning uchun u yerda Word tugmasi yo‘q; saqlanadigani — suhbat.
