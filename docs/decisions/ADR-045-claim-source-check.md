# ADR-045: Javobdagi fikr ko‘rsatilgan manbada bormi — ma’no tekshiruvi

- **Holat:** Qabul qilingan
- **Sana:** 2027-01-01
- **Bog‘liq:** ADR-022 (bge-m3), ADR-032 (ochiq to‘liq matn), ADR-044 (to‘liqroq javoblar)

## Muammo
Ilmiy qidiruv javobi bir necha maqoladan yig‘iladi. Havola raqami va sonlar tekshirilardi, lekin fikr **aynan o‘sha** ishda
bor-yo‘qligi tekshirilmasdi. Haqiqiy javobda mazmun to‘g‘ri, ammo ikki fikr Nigeriya haqidagi ish o‘rniga Nepal
haqidagisiga yozilgan edi; modeldagi taxminiy hisob esa oddiy natija kabi aytilgan edi.

## Qaror
1. Javob yozilgach, havolali har bir gap manbalarning annotatsiyasi va parchalari bilan **ma’nosi bo‘yicha** solishtiriladi
   (bge-m3, tillar har xil bo‘lsa ham ishlaydi): `app/references/support.py`.
2. Ko‘rsatilgan ishda fikr topilmay, boshqa ishda aniq ko‘rinsa — **havola raqami o‘sha ishga ko‘chiriladi**. Gap matni
   o‘zgarmaydi. Hech bir ishda topilmasa — foydalanuvchiga ogohlantirish chiqadi.
3. Chegaralar 13 ta haqiqiy javobdagi 83 ta fikrda tanlandi: o‘z manbasiga yaqinlik 0,65 dan past va boshqa ish kamida 0,58
   hamda 0,05 ga yaqinroq bo‘lsa — ko‘chadi; 0,52 dan past bo‘lsa — ogohlantirish.
4. Model ko‘rsatmasi: taxmin, model hisobi va prognoz sharti bilan aytiladi; ish boshqa mualliflardan keltirgan fikr «boshqa
   tadqiqotlarga ko‘ra» deb yoziladi.
5. To‘liq matndan olinadigan 3 parchaning bittasi **xulosa** bo‘limidan bo‘ladi.
6. Embedding modeli bo‘lmasa yoki sekin bo‘lsa, javob kutib qolmaydi: tekshiruv o‘tkazilmaydi va bu haqda «tekshirildi»
   deb yozilmaydi.

## O‘lchov (gemma4:e4b, CPU)
- Chegara tanlangan 83 fikrda: 2 havola ko‘chdi (ikkalasi to‘g‘ri), 1 ogohlantirish (to‘g‘ri), noto‘g‘ri belgi yo‘q.
- Ataylab almashtirilgan havolalarning taxminan 80 % i topildi.
- Yangi kod bilan 3 ta yangi javob, 43 fikr: 1 havola ko‘chdi — yangi manba ham shuni aytadi, lekin eskisi ham to‘g‘ri edi
  (zararsiz, ammo keraksiz ko‘chish). Ogohlantirish chiqmadi.
- Tekshiruv javobga CPU da taxminan 20 soniya qo‘shadi.

## Cheklovlar
- Yaqinlik **yo‘nalish xatosini** («oshiradi» / «kamaytiradi») va tushib qolgan shartni ko‘rmaydi. Atama xato tarjima
  qilinganini ham sezmaydi.
- Butunlay begona mavzudagi gapning faqat 37 % i chegaradan past tushdi: ogohlantirish yo‘qligi kafolat emas.
- Faqat ilmiy qidiruv javobi tekshiriladi; hujjat bo‘yicha savol, oddiy suhbat va chuqur tadqiqot — yo‘q.
