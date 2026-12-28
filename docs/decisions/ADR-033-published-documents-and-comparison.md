# ADR-033: Nashr qilingan hujjatlar, davlatlarni solishtirish va baza ulanishlari

**Holat:** Qabul qilingan
**Sana:** 2026-12-28

## Kontekst
Tayyorlanmagan 30 ta savol, 106 betlik haqiqiy kitob va bir vaqtda ishlagan 20 foydalanuvchi sinovida oltita
kamchilik topildi ([natijalar](../audit/logs/2026-12-28-unprepared-tests/README.md)):
1. Nashriyotning elektron pochtasi va grafik o‘qidagi sonlar («4000 3000 2000 1000» Lun tekshiruvidan ham o‘tadi)
   kitobni «maxfiy» qildi. Maxfiy hujjatni AI o‘zi ochmaydi, shuning uchun «kitob berilmadi» deb javob berdi.
2. «Qozog‘iston YaIMi bilan O‘zbekistonnikini solishtir» savolida faqat bitta davlat yuklandi.
3. Davlat qarzi ko‘rsatkichi topilmadi: World Bank da O‘zbekiston bo‘yicha qiymat yo‘q.
4. 20 ta qidiruvdan 5 tasi xato berdi: har bir so‘rov kirish tekshiruvidan qolgan baza ulanishini oxirigacha ushlab
   turgan. AI javobi ham butun yozilish davomida bitta ulanishni band qilgan.
5. «Kitobda suv resurslari haqida nima deyilgan?» savoliga faqat adabiyotlar ro‘yxatidagi nomlar topildi: javob
   kitob mazmuni emas, boshqa kitoblar ro‘yxati bo‘ldi.
6. Oddiy qiymat savoliga vosita yo‘q edi: «2024 yilda ish haqi qancha» savoliga lokal model 2024-yil qiymatini
   «prognoz», 2023 va 2025-yil qiymatlarini esa «95% ishonch chegarasi» deb berdi. Raqamlar natijada bor edi, shuning
   uchun raqam tekshiruvi buni ushlay olmaydi. «Hozir qancha?» savoliga prognoz berildi, «solishtir» deyilganda AI
   qayta savol so‘radi.

## Qaror
1. **Nashr qilingan ishdagi e-pochta va telefon maxfiylik belgisi emas.** Hujjatning birinchi 8000 belgisida ISSN,
   ISBN, UDK, JEL, DOI, ochiq litsenziya yoki mualliflik huquqi yozuvi bo‘lsa, shu ikki topilma hisobga olinmaydi.
   JSHSHIR, pasport, hisob raqami, karta va «maxfiy» so‘zi har doim hisobga olinadi. Boshqa hujjatlarda, ma’lumot
   to‘plamlarida va savol matnida qoida o‘zgarmadi.
2. **Karta raqami** to‘lov tizimi bilan boshlanishi va 4 talik guruhlarda yoki yaxlit yozilishi kerak; guruhlari bir
   xil qadam bilan o‘zgaradigan sonlar grafik o‘qi deb olinadi.
3. **Maxfiy hujjat haqidagi savolga dastur o‘zi javob beradi:** hujjat nomi va uni qanday biriktirish kerakligi.
   AI maxfiy hujjatni o‘zi ochmasligi haqidagi qoida (ADR-028) o‘zgarmadi.
4. **Eski belgilar** `rescan-confidential --source document --apply` bilan olib tashlanadi; fayl qayta o‘qilmaydi.
5. **XVF (WEO) — avtomatik ma’lumotning uchinchi manbasi** (ADR-021, ADR-029). Faqat haqiqiy yillar olinadi, XVF
   prognozi emas. Boshqa ko‘rsatkich ham XVF da bo‘lsa, hammasi XVF dan; bo‘lmasa World Bank bilan yil bo‘yicha
   birlashtiriladi va bu ko‘rsatiladi. SIAT bilan birlashtirilmaydi.
6. **Davlatlarni solishtirish:** ko‘pi bilan 4 ta davlat, bitta ko‘rsatkich, **hammasi bitta manbadan** — aks holda
   usul farqi davlat farqi bo‘lib ko‘rinadi. Bir davlatdan ikkinchisiga oqim (pul o‘tkazmasi, savdo) solishtirish
   emas.
7. **Baza ulanishi so‘rov kutayotganda ushlab turilmaydi:** kirish tekshiruvi tranzaksiyani yakunlaydi, sessiya esa
   javob oqimi boshlanishidan oldin yopiladi (`Depends(get_session, scope="function")`). Ulanishlar chegarasi 30.
8. **Adabiyotlar ro‘yxati va mundarija mazmun haqidagi savolda qidirilmaydi** (bo‘lim sarlavhasidan aniqlanadi);
   ular so‘ralsa — qidiriladi. Savolning o‘z so‘zlari («kitobda», «haqida», «nima») qidiruv so‘zi emas.
9. **Qiymat, o‘zgarish va solishtirish savoliga dastur o‘zi javob beradi** (`dynamics` vositasi,
   `app/analysis/dynamics.py`): qiymatni ham, gapni ham dastur tuzadi, til modeli qatnashmaydi. Bunday savol so‘zlariga
   qarab taniladi va faqat dastur o‘zi yuklagan yillik jadvalda ishlaydi. Prognoz, ta’sir, sabab, test so‘ralsa yoki
   hali kelmagan yil aytilsa, avvalgidek model rejalaydi. Vosita modelga taklif qilinmaydi: uning boshqa tanlovlari
   o‘zgarmasin.

## Oqibatlar
- Dastur tuzgan matn bir xil qolipda yoziladi, izohi yo‘q; ekranda va Word hisobotda «AI sharhi» deb atalmaydi.
- Qoida tanimagan savol modelga ketadi, ya’ni eski xato u yerda takrorlanishi mumkin. Foydalanuvchi yuklagan
  jadvallarda ham shunday.
- Birinchi betlarida bunday belgilari bor, lekin nashr qilinmagan hujjatdagi telefon va e-pochta maxfiylik belgisini
  bermaydi. Bunday hujjatni foydalanuvchi o‘zi «maxfiy» deb belgilashi kerak.
- Nashr belgisi yo‘q maqola avvalgidek maxfiy bo‘lib qolishi mumkin; chat endi sababini aytadi.
- Davlatlar ro‘yxati 26 ta (qo‘shnilar va asosiy savdo hamkorlari); boshqasi so‘ralsa, solishtirish ishlamaydi.
- Javob oqimi ichida bazaga murojaat alohida qisqa sessiya bilan bo‘lishi shart
  (`tests/integration/test_db_connections.py`).
