# ADR-041: Amaliy mashg‘ulot masalalari: hisobni dastur bajaradi

**Holat:** Qabul qilingan
**Sana:** 2026-12-30

## Muammo
«Mahsulot tannarxi mavzusida O‘zbekistonga xos 3 ta misol kerak» so‘roviga lokal model 313 soniyada (CPU) birorta ham
hisobli masala bermagan: umumiy gaplar, raqam yo‘q, so‘zlarda xato bor edi. Kichik model masala tuzsa ham, arifmetikada
xato qilishi mumkin va buni foydalanuvchi sezmaydi (10-qoida).

## Qaror
1. **Masala tuzilma sifatida saqlanadi** (`app/analysis/practice.py`): berilganlar (nom, qiymat, birlik) va qadamlar
   (formula, natija birligi). Formulani cheklangan tahlilchi o‘qiydi (sonlar, nomlar, `+ − × /`, qavs), kod sifatida
   bajarilmaydi. Hisob kasrlarda, yaxlitlanmasdan bajariladi.
2. **Birliklar ham hisoblanadi:** turli birliklar qo‘shilsa yoki e’lon qilingan birlik formulaga mos kelmasa, masala
   chiqarilmaydi. Formulada oddiy son (÷ 100, × 10) bo‘lsa, birlik solishtirilmaydi.
3. **Tayyor turlar** (`practice_bank.py`): tannarx, rentabellik, zararsizlik nuqtasi va talab elastikligi bo‘yicha
   12 ta masala turi.
   Har so‘rovda raqamlar yangidan tanlanadi, AI ishlatilmaydi. «yana 3 ta» avval ishlatilmagan turlarni beradi.
4. **Boshqa mavzular:** AI bitta masalani JSON da yozadi, dastur yuqoridagi tekshiruvdan o‘tkazadi va yechadi. Xato
   bo‘lsa, sababi bilan qaytariladi (3 martagacha). Oldingi masalaning sonlari yoki yechimi takrorlansa ham qaytariladi.
   O‘tmagan masala ko‘rsatilmaydi, kam chiqqani javobda aytiladi. Manfiy natija faqat ma’nosi bor joyda (foyda,
   o‘zgarish, elastiklik) qabul qilinadi.
5. **Raqamlar shartli** deb har javobda yoziladi. Solishtirish uchun SIAT dagi rasmiy o‘rtacha ko‘rsatkich havolasi,
   litsenziyasi va olingan sanasi bilan beriladi (hozir bug‘doy, paxta, kartoshka, sut).
6. **Javob tartibi:** avval hamma shartlar, keyin yechimlar — o‘qituvchi shartlarni alohida tarqata oladi. Berilganlar
   jadvali saytda, nusxada va Word hisobotida jadval bo‘lib chiqadi.

## Oqibat
- Tayyor turlardagi xarajat oralig‘i rasmiy me’yor emas, o‘quv uchun tanlangan; darsdan oldin o‘qituvchi ko‘rib chiqadi.
- AI yozgan masalada dastur arifmetika va birliklarni tekshiradi, **formula mavzuga to‘g‘ri kelishini tekshirmaydi**.
  Haqiqiy lokal model bilan o‘lchov (2026-12-30, «aylanma mablag‘lar» va «foyda solig‘i», jami 4 masala): arifmetika
  hammasida to‘g‘ri, formula esa faqat bittasida mavzuga to‘liq mos (masalan, soliq foydadan emas, daromaddan
  olingan). Shuning uchun ogohlantirish javob boshida turadi, ko‘p so‘raladigan mavzu esa tayyor turlarga qo‘shiladi.
- Rasmiy ko‘rsatkichlar 2024-yil uchun kodda turadi, yangilanishi qo‘lda.
- Yangi tur qo‘shish: `practice_bank.py` ga bitta funksiya va test.
