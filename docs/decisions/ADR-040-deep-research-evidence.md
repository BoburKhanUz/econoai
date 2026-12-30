# ADR-040: Chuqur tadqiqotda manba tanlash va hududning rasmiy ko‘rsatkichlari

**Holat:** Qabul qilingan
**Sana:** 2026-12-30

## Muammo
«Hududlarda elektron biznesni rivojlantirish (Andijon viloyati misolida)» mavzusidagi ikki hisobotda o‘quvchilarning
jismoniy rivojlanishi, kremniy va ekoturizm haqidagi ishlar manba bo‘lib qolgan. Sabab: har bir kichik savolga bazalar
qaytargan birinchi 5 ta ish olinardi, mavzuga mosligi tekshirilmasdi. «regional development factors Uzbekistan» kabi
umumiy so‘rovga bazalar turizm ishlarini birinchi qaytaradi. Andijon bo‘yicha raqam ham yo‘q edi, holbuki SIAT da bor.

## Qaror
1. **Mavzuni model ajratadi, moslikni dastur tekshiradi** (`app/research/deep/evidence.py`). Reja JSON ida `subject` va
   `subject_en` bor. Sarlavhasi yoki annotatsiyasi mavzuni tilga olmagan ish hisobotga kirmaydi. Nomning so‘zlari matnda
   yonma-yon turishi kerak. Model noto‘g‘ri nomlagan ma’lum mavzular («pul o‘tkazmalari» — «cash transfers») tuzatiladi.
2. **Mavzuning o‘zi alohida qidiriladi:** hudud va respublika bilan, o‘zbek manbalarida ham (`uz_journals`, ZiyoNET,
   OpenAlex dagi O‘zbekiston ishlari). Kichik savol so‘rovida mavzu bo‘lmasa, dastur uni qo‘shadi.
3. **Tartib:** so‘ralgan hudud, respublika, kichik savol so‘zlari, sarlavhadagi mavzu, iqtiboslar. Boshqa mamlakat
   tajribasi uchun bitta joy qoldiriladi. Oldingi bo‘limda ishlatilgan ish pastga tushadi.
4. **Mos ish topilmasa, hisobot to‘ldirilmaydi:** bo‘lim yozilmaydi yoki tadqiqot sababi bilan to‘xtaydi.
5. **Savolda hudud bo‘lsa,** SIAT ko‘rsatkichlarini dastur o‘qiydi va jadval qiladi: oxirgi yil, 5 yil oldingi qiymat,
   14 hudud ichidagi o‘rni yoki respublikadagi ulushi. Ko‘rsatkichlar qo‘lda tekshirilgan ro‘yxatdan olinadi. Raqamlar
   modelga berilmaydi (10-qoida). Hududlar kesimida e’lon qilinmagan ko‘rsatkich shunday deb yoziladi.
6. **Hudud haqida ilmiy manba yo‘q yoki kam bo‘lsa,** bu hisobotning boshida aytiladi.
7. **Tekshiruv nomi aniqlashtirildi:** «tekshirildi» o‘rniga «havola va raqamlar manbalarda bor». Gap manbadagi fikrga
   mosligini dastur tekshirmaydi, bu ham yozilgan.

## Oqibat
- Mavzu so‘zi tilga olingan, lekin boshqa narsa haqidagi ish baribir o‘tishi mumkin.
- To‘rt harfdan qisqa mavzu nomi («tax») tanilmaydi; bunday savolda saralash bo‘lmaydi va ogohlantirish chiqadi.
- Mavzu bo‘yicha qo‘shimcha qidiruv vaqtni taxminan yarim daqiqaga oshiradi.
- Hisobot hali ham annotatsiyalarga tayanadi: to‘liq matn o‘qilmaydi, da’vo va manba mazmuni solishtirilmaydi.
