# ADR-035: Talab va taklif masalasini dastur o‘zi hisoblaydi

**Holat:** Qabul qilingan (`app/analysis/market_expr.py`, `app/analysis/market.py`, `app/chat/market.py`)
**Sana:** 2026-12-29

## Kontekst
- O‘qituvchi va talabalar chatga mikroiqtisodiyot masalasini yozadi: ikki formula berilgan, muvozanat narxi va
  miqdorini, belgilangan narxda ortiqcha talab yoki taklifni topish kerak. Foydalanuvchi shunday masalani yubordi.
- Oldin bunga til modeli javob berardi va hisobni matn ichida o‘zi bajarardi. Bu 10-qoidaga zid (raqam faqat haqiqiy
  hisobdan). CPU da bir javob 10 daqiqacha olgan, bir safar uchinchi qismi uzilib qolgan.

## Qaror
1. **Model chaqirilmaydi.** Dastur xabardan formulalarni topadi, yechadi va yechimni o‘zi yozadi. Javob darhol
   chiqadi, maxfiy suhbatda ham ishlaydi.
2. **Aniq hisob:** formulalar kasrlar (`fractions.Fraction`) bilan hisoblanadi, yaxlitlangan son oldiga «≈» qo‘yiladi.
   Matn hech qachon kod sifatida bajarilmaydi: o‘qigich faqat son, `P`, `+ − · / ^` va qavsni biladi.
3. **Nimalar hisoblanadi:** muvozanat, berilgan narxda ortiqcha talab/taklif, bir birlikka soliq yoki subsidiya
   (chiziqli formulalar), muvozanatdagi elastiklik. Teskari formulalar (`Pd = 100 − 2Q`), kvadrat va `240/P`
   ko‘rinishi ham o‘qiladi.
4. **Taxmin yo‘q.** Formula xabarda bo‘lmasa, dastur uni so‘raydi. Formulani o‘qiy olmasa (masalan daromad `Y` bor),
   savol oddiy chatga ketadi va hisobni dastur tekshirmasligi aytiladi. Topshiriqning hisoblanmaydigan qismi (kvota,
   iste’molchi yutug‘i, foizli soliq) «Hisoblanmagan qismi» da nomi bilan yoziladi.
5. **Davom savoli** («narx 8 bo‘lsa-chi?») oldingi formulalar bilan yechiladi. Formulasiz yangi masala esa eski
   formulalar bilan yechilmaydi.
6. Hujjat biriktirilgan yoki boshqa vosita tanlangan bo‘lsa, foydalanuvchi tanlovi ustun turadi.

## Ko‘rib chiqilgan boshqa yo‘l
SymPy (BSD) ham yechardi, lekin yangi dependency va matnni ifodaga aylantirishda `eval` ga tayanadi. Bu yerda kerakli
qism 300 qatorga sig‘adi.

## Oqibatlar
- Yangi modul emas: B yo‘nalishidagi mikrotahlil, chat ichida. Migratsiya va yangi dependency yo‘q.
- Faqat ikki formulali bitta bozor. Firma foydasi, monopoliya va boshqa masalalar hozircha AI javobida qoladi.
- Belgilangan narx sotilgan miqdorni o‘zgartirishi matnda izohlanadi, lekin yo‘qotilgan yutuq hisoblanmaydi.
