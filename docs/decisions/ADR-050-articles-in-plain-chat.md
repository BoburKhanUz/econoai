# ADR-050: O‘qilgan maqolalar oddiy savolga ham javob beradi

- **Holat:** Qabul qilingan
- **Sana:** 2027-01-02
- **Bog‘liq:** ADR-022 (embedding), ADR-043 (o‘qilgan maqolalar xotirasi), ADR-049 (avval kitob)

## Muammo
ADR-049 dan keyin oddiy savol avval yuklangan kitoblar bilan solishtiriladi. O‘qib saqlangan maqolalar esa faqat ilmiy
qidiruvda ishlatilardi: «Muammoli kreditlar bank foydasiga qanday ta’sir qiladi?» degan savolga, xotirada shu haqda
bir nechta maqola bo‘lsa ham, model umumiy bilimidan manbasiz javob berardi.

## Qaror
1. Har bir maqolaning sarlavha va annotatsiyasi lokal embedding modeli bilan vektorga aylantiriladi
   (`read_articles.embedding`, 0019-migratsiya).
2. AI oddiy suhbatni tanlagan va hujjatlarda mavzu topilmagan savol shu vektorlar bilan solishtiriladi. Yaqinligi
   **0,61** va undan yuqori bo‘lgan 4 tagacha maqoladan javob yoziladi: ilmiy qidiruvdagi kabi raqamli havolalar va
   tekshiruv bilan. Ilmiy bazalarga so‘rov yuborilmaydi.
3. Model o‘zi qo‘shgan gaplar alohida «Umumiy bilimdan qo‘shimcha» sarlavhasi ostida turadi.
4. Maqolalarda javob bo‘lmasa, umumiy bilimdan javob beriladi va bu aytiladi.
5. Tartib: biriktirilgan fayl → yuklangan hujjat va umumiy kutubxona → o‘qilgan maqolalar → umumiy bilim.
   Foydalanuvchi «Suhbat» ni o‘zi tanlasa, hech qaysisiga qaralmaydi.
6. Xotira hamma foydalanuvchi uchun umumiy, unda faqat ochiq litsenziyali nashrlar bor.

Vektorsiz maqolalar: worker o‘qigach hisoblaydi; `read-articles` va `reembed-documents` buyruqlari hammasini to‘ldiradi;
savol berilganda ko‘pi bilan 4 tasi hisoblanadi, shuning uchun savol uzoq kutmaydi.

## O‘lchov (bge-m3, 61 ta maqola, 46 ta savol)
| Savollar | Soni | 0,61 va undan yuqori |
|---|---|---|
| Xotirada shu mavzuda maqola bor | 20 | 16 |
| Mavzusi yo‘q, qisqa gaplar | 26 | 0 (eng yaqini 0,582) |

Topilmagan 4 tasi umumiy bilimdan javob oladi; «olimlar nima deydi?» deb so‘ralsa, ilmiy qidiruv ishlaydi.

## Ko‘rib chiqilgan boshqa yo‘l
- **Chegarani pasaytirish (0,55):** yana 2 savol topiladi, lekin «Budjet taqchilligi nimaga olib keladi?» ga bog‘cha
  xarajatlari haqidagi maqola javob berardi.
- **Har bir betni vektorlash:** aniqroq bo‘lishi mumkin, lekin CPU da bitta matnga taxminan 0,4 soniya ketadi, maqolada esa
  o‘nlab parcha bor. Betlar avvalgidek so‘z bo‘yicha tanlanadi.

## Oqibatlar
- Bunday savolda modelga yana bitta qisqa so‘rov ketadi (tushunchalarni ikki tilda yozish).
- Chuqur tadqiqot va adabiyotlar sharhi xotiradan hali foydalanmaydi.
