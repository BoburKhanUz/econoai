# ADR-037: Umumiy kutubxona — admin ochgan kitoblar hamma uchun

- **Holat:** Qabul qilingan
- **Sana:** 2026-12-29
- **Bog‘liq:** ADR-009 (maxfiylik), ADR-026 (harakatlar jurnali), ADR-028 (chat vositalari), ADR-033 (nashr qilingan ish)

## Muammo
1. Har kim faqat o‘z hujjatidan foydalanardi: fakultet darsligini har o‘qituvchi alohida yuklab, har safar qaytadan
   o‘qilishini kutishi kerak edi (553 betlik kitob noutbukda 20–25 daqiqa).
2. Darsliklarning o‘zi «maxfiy» bo‘lib qolardi. 553 betlik o‘quv qo‘llanma shifrlash haqidagi gaplardagi «konfidensial»,
   «maxfiylik» so‘zlari va muallifning pochtasi uchun belgilangan. Bunday kitobni AI suhbatda o‘zi ochmaydi.

## Qaror
- `documents.shared` ustuni (0015-migratsiya, sukut bo‘yicha `false`): mavjud hujjatlar egasida qoladi.
- **Kim ochadi:** faqat administrator va faqat **o‘z** hujjatini (`PATCH /api/documents/{id}` `{"shared": true}`).
  Administrator boshqalarning hujjatini ko‘rmaydi va ocholmaydi. Ochish va yopish harakatlar jurnaliga yoziladi.
- **Kim o‘qiydi:** barcha foydalanuvchilar — ro‘yxat, savol-javob, suhbat (biriktirmasdan ham), kitobning asl matni.
  Nomini o‘zgartirish, maxfiy qilish va o‘chirish faqat egasida. Qoida bitta joyda: `documents/service.py: readable_by`.
- **Maxfiy hujjat hech qachon umumiy bo‘lmaydi:** ochish rad etiladi; ochilgan hujjat maxfiy qilinsa, u yopiladi;
  o‘qish sharti ham `confidential = false` ni alohida tekshiradi.
- Umumiy hujjat o‘chirilsa, undan olingan parchalar hamma foydalanuvchining suhbatidan olinadi (javob matni qoladi).
- **Nashr qilingan ish** endi bibliografik tavsif («Toshkent: TDPU, 2020, 554 bet») yoki annotatsiya bilan kalit so‘zlar
  orqali ham taniladi. Unda «maxfiy» so‘zi faqat belgi sifatida hisoblanadi: alohida qisqa satr, bosh harflar yoki
  «xizmat doirasida foydalanish uchun». JSHSHIR, pasport, karta va hisob raqami avvalgidek maxfiy qiladi.

## Oqibatlar
- Model o‘qitilmaydi: kitoblar savol paytida qidiriladi (RAG), yangi kitob o‘qib bo‘linishi bilan ishlaydi.
- Umumiy kitobni tarqatish huquqi uchun administrator javobgar: ochishdan oldin dastur buni so‘raydi.
- Nashr qilinmagan qo‘lyozmada ham annotatsiya va kalit so‘zlar bo‘lsa, undagi pochta va telefon uni maxfiy qilmaydi.
  Bunday faylni yuklashda **Maxfiy** ni yoqish kerak.
- Administrator hisobi o‘chirilsa (`delete-user`), u ochgan kitoblar ham o‘chadi.
- Chuqur tadqiqot va adabiyotlar sharhi hozircha kutubxonadan foydalanmaydi.
- Avval noto‘g‘ri belgilangan hujjatlar: `python -m app.cli rescan-confidential --source document --apply`.
