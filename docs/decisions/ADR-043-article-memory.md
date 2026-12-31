# ADR-043: O‘qilgan maqolalar xotirasi

- **Holat:** Qabul qilingan
- **Sana:** 2026-12-31
- **Bog‘liq:** ADR-004 (navbat), ADR-032 (ochiq to‘liq matn), ADR-037 (umumiy kutubxona), ADR-039 (jurnallar)

## Muammo
AI topilgan maqolaning ochiq matnini o‘qirdi, lekin matn faqat 72 soatlik keshda turardi va faqat **o‘sha maqola** yana
topilganda ishlatilardi. Boshqa savolda uning ichidan qidirilmasdi: foydalanuvchi «maqolani topyapti, lekin saqlab
ishlatmayapti» dedi.

## Qaror
1. **Saqlash:** o‘qilgan matn `read_articles` jadvalida (0017-migratsiya) doimiy qoladi: maqola tavsifi, betlari,
   litsenziyasi, PDF manzili, o‘qilgan vaqti. Faqat Creative Commons yoki public domain; «bepul o‘qish mumkin» yetmaydi.
2. **Ko‘payish:** javob kutmagan ochiq maqolalarni (bitta qidiruvdan 8 tagacha) worker fonda o‘qiydi (`read_articles`
   ishi). robots.txt va rad javobi avvalgidek hurmat qilinadi; o‘qilmagan fayl bir hafta qayta so‘ralmaydi.
   Mavzuni oldindan o‘qitish: `python -m app.cli read-articles --topic "..."`.
3. **Ishlatish:** chatdagi ilmiy qidiruvda saqlangan matnlar ichidan ham qidiriladi (Postgres FTS, savol tushunchalarining
   o‘zbekcha va inglizcha nomi bilan). Mos 3 tagacha maqola yangi o‘qilganlariga qo‘shiladi. Bazalar javob bermasa ham ishlaydi.
4. **Moslik qoidasi:** birinchi tushuncha va yana bittasi sarlavha/annotatsiyada yoki bitta parchada birga uchrashi kerak;
   ikkinchi holda matnning kamida 3 joyi birinchi tushuncha haqida bo‘ladi. Bitta tushunchali savolda sarlavha yoki
   annotatsiya mos kelishi shart.
5. **Butun jurnal soni:** PDF da 3 va undan ko‘p maqola bo‘lsa, faqat sarlavhadagi maqola betlari olinadi; topilmasa,
   matn ishlatilmaydi. Aks holda boshqa muallifning gapi shu ishga yozilardi (haqiqiy holat: 80 betlik fayl).
6. **Ko‘rinishi:** ishda «avval o‘qilgan» belgisi; «Kutubxona va hisobotlar» sahifasida o‘qilgan maqolalar ro‘yxati.
7. O‘chirish: `SEARCH_MEMORY=false`.

## Ko‘rib chiqilgan boshqa yo‘l
- **Modelni o‘qitish (fine-tuning):** manbasiz javob beradi, manba betini ko‘rsata olmaydi, kuchli GPU kerak. Rad etildi.
- **Umumiy kutubxonaga hujjat qilib qo‘shish:** foydalanuvchi hujjatlariga aralashadi, Docling navbatni band qiladi.
- **Embedding:** tushunchalar ikki tilda berilgani uchun hozircha kerak bo‘lmadi; keyin qo‘shish mumkin.

## Oqibatlar
- Model o‘zgarmaydi: u ko‘proq o‘qilgan manbaga tayanadi. Uslub va imlo bundan yaxshilanmaydi.
- Xotira hamma uchun umumiy; unda faqat nashr qilingan ishlar bor, kim so‘ragani yozilmaydi.
- Zaxira nusxaga kiradi. Hajm chegarasi yo‘q.
- Oddiy suhbat, chuqur tadqiqot va adabiyotlar sharhi xotiradan hozircha foydalanmaydi.
