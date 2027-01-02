# ADR-049: Oddiy chat avval yuklangan kitob va hujjatlarga qaraydi

- **Holat:** Qabul qilingan
- **Sana:** 2027-01-02
- **Bog‘liq:** ADR-022 (embedding), ADR-028 (chatdagi vositalar), ADR-036 (hujjatdan javob), ADR-037 (umumiy kutubxona)

## Muammo
Foydalanuvchi kitob yuklagan, lekin chatda hujjatni tanlamasdan savol berganda AI ko‘pincha o‘z bilimidan, manbasiz javob
yozardi. Qaysi yo‘lni tanlashni kichik model hal qiladi, u esa faqat hujjat nomini ko‘radi, mazmunini emas.

## Qaror
1. **Avval kitobga qaraladi.** Model «suhbat» yo‘lini tanlasa (yoki tanlay olmasa), savol foydalanuvchi o‘qiy oladigan
   hujjatlar bilan ma’nosi bo‘yicha solishtiriladi (`documents.service.about`, lokal embedding). Eng yaqin parcha
   chegaradan o‘tsa, javob hujjatdan, bet raqami bilan yoziladi. Bu model tanlashiga emas, o‘lchovga tayanadi.
2. **Umumiy bilim alohida turadi.** Kitobdan olingan javob oxirida «Umumiy bilimdan qo‘shimcha» sarlavhasi bo‘lishi mumkin:
   unda manba raqami, statistika va muallif nomi bo‘lmaydi. Kitobdagi fikr bilan AI fikri aralashmaydi.
3. **Kitobda javob bo‘lmasa,** model buni aytadi, bu gap ko‘rsatilmaydi va savolga umumiy bilimdan javob yoziladi.
   Javob tepasida «Hujjatlaringizda bu savolga javob topilmadi» degan izoh turadi.
4. **Manbasiz javob belgilanadi.** Model o‘z bilimidan yozgan har bir javob tagida shu haqda ogohlantirish bor.
5. **Maxfiylik o‘zgarmaydi.** Maxfiy hujjat o‘zi ochilmaydi: savol mavzusi unda bo‘lsa, faqat nomi va uni qanday
   biriktirish aytiladi. Solishtirish shu kompyuterdagi modelda bajariladi.
6. Foydalanuvchi «Suhbat» usulini o‘zi tanlasa, hujjatlarga qaralmaydi.

## Chegara qanday tanlandi (2027-01-02, haqiqiy darslikning 150 beti va 5 ta boshqa hujjat, bge-m3)
Yaqinlik — savol va eng yaqin parcha orasidagi kosinus. 99 ta savol: 55 tasi bilan chegara tanlandi, 44 tasi bilan
tekshirildi (3 tasi ikkala to‘plamda ham bor).

| Savol turi | 0,555 dan o‘tdi | 0,61 dan o‘tdi |
|---|---|---|
| Mavzusi hujjatlarda bor (38) | 35 | 23 |
| Mavzusi hujjatlarda yo‘q (38) | 4 | 0 |
| Davom so‘rovi yoki oddiy gap (23) | 1 | 0 |

Avval bitta chegara — 0,555 sinaldi. «Valyuta kursi qanday aniqlanadi?» savoliga haqiqiy model (gemma4:e4b) darslikdagi
kriptovalyuta parchalaridan tor, noo‘rin javob yozdi va «javob topilmadi» demadi. Kichik modelga bu qarorni ishonib
bo‘lmaydi, shuning uchun ikki daraja bor:
- **0,61 va yuqori** — javob hujjatdan yoziladi;
- **0,555–0,61** — umumiy javob yoziladi, tepasida «Bu mavzu «…» da ham uchrashi mumkin» degan izoh turadi. Savolga
  «kitobda» so‘zi qo‘shilsa, javob albatta hujjatdan olinadi: buni model emas, qoida hal qiladi.

Savol so‘zlarining parchada yoki bo‘lim sarlavhasida uchrashi va savolni «nima», «qanday» so‘zlarisiz solishtirish ham
sinaldi: ikki guruhni ishonchli ajratmadi.

## Oqibatlar
- Kitob qo‘shilgani sari ko‘proq savolga manbali javob beriladi. Model o‘rgatilmaydi: bilim bazada turadi, shuning uchun
  model almashsa ham saqlanadi.
- Kitobda javob bo‘lmagan, lekin mavzusi yaqin savolda model ikki marta yozadi, javob sekinroq keladi.
- «Yana batafsilroq yoz» kabi davom so‘rovlari kitobga qaramaydi, suhbatdagi oldingi javobga tayanadi.
- Embedding modeli ishlamasa yoki hujjat vektorlari bo‘lmasa, chat avvalgidek ishlaydi.
