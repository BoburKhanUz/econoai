# ADR-029: Savoldan rasmiy ma’lumotni avtomatik topish va yuklash

**Holat:** Qabul qilingan (backend moduli `app/datasources/auto.py`, `auto_match.py`; chatda —
`app/chat/tool_turn.py`, `data` vositasi, ADR-028).

**Sana:** 2026-12-27

## Kontekst
- Tahlil ishlashi uchun foydalanuvchi jadval yuklashi yoki «Ma’lumot tahlili» sahifasida ko‘rsatkichni o‘zi topib
  import qilishi kerak edi. «O‘zbekistonda inflyatsiya oxirgi 15 yilda qanday o‘zgargan?» degan savolga chat
  ma’lumotsiz javob bera olmasdi.
- Import mexanizmlari tayyor: World Bank (WDI) va SIAT (ADR-019) — kesh, stale-if-error, provenance bilan.
- Qoidalar: LLM raqam o‘ylab topmaydi (qoida 10), manba ko‘rsatiladi (qoida 11), yangi dependency yo‘q.

## Qaror
1. **LLM faqat atamalarni ajratadi.** Model JSON qaytaradi: ko‘pi bilan 3 ta ko‘rsatkich nomi (o‘zbekcha va
   inglizcha sinonimlar), mamlakat (ISO3) va savolda yozilgan yillar. Kod, qiymat yoki havola so‘ralmaydi;
   javobda bo‘lsa ham e’tiborga olinmaydi. Qolgan hamma ish — oddiy kod. `query_builder` bilan bir xil yondashuv.
2. **Atama → ko‘rsatkich, ikki bosqichda.**
   - *Tanlangan jadval* (`CONCEPTS`): eng ko‘p so‘raladigan makroko‘rsatkichlar, o‘zbekcha va inglizcha nomlari,
     World Bank kodi va (bor bo‘lsa) SIAT raqami. Har bir WDI kodi 2026-12-27 da jonli API v2 (`source=2`) dan
     UZB va KAZ uchun so‘raldi va UZB uchun yillik qiymat qaytardi; SIAT raqamlari o‘sha kuni portalda
     ochilib, respublika qatori borligi tekshirildi. Qayta tekshirish — `pytest -m live`.
   - *SIAT katalogi*: jadvalda yo‘q atama butun katalogning yillik ko‘rsatkichlari nomlari bilan ball bo‘yicha
     solishtiriladi.
   - Ikkalasida ham qoida bitta: atamaning **har bir** ma’noli so‘zi tushuntirilishi shart. «Paxta eksporti»
     hech qachon «eksport» ga aylanmaydi, «avtomobil ishlab chiqarish» — «avtomobil dvigatellari» ga.
   - So‘zlar yengil o‘zak bo‘yicha solishtiriladi (kelishik, egalik, ko‘plik qo‘shimchalari; apostrof
     variantlari): inflyatsiyaning, eksportiga, YaIMdagi.
3. **Taxmin qilinmaydi.** Chegaradan past moslik ishlatilmaydi: `no_match` xatosi eng yaqin nomlar bilan
   qaytadi. Bir nechta yaqin nomzod bo‘lsa, tanlangani va qolganlari `notes` da yoziladi. Bitta atama topilmasa
   ham to‘plam yaratilmaydi — aks holda «X va Y bog‘liqligi» savoliga jimgina faqat X yuklanardi.
4. **Model qoldirib ketgan ko‘rsatkich savoldan qo‘shiladi.** Haqiqiy model (gemma4:e4b, 6 ta savol) ikki marta
   ikkita ko‘rsatkichdan birini qaytarmadi («ishsizlik iqtisodiy o‘sishga...» → faqat ishsizlik). Shuning uchun
   jadvaldagi nomlar savol matnidan ham qidiriladi va qo‘shilgani `notes` da aytiladi.
5. **Yillarni kod hisoblaydi.** «Oxirgi 15 yil» — oxirgi to‘liq yilgacha 15 yil. Model bergan yil faqat savolda
   aynan yozilgan bo‘lsa olinadi (model o‘sha savolga 2010–2024 deb javob berdi). Davr aytilmasa — 2000-yildan.
6. **Manba tanlash.** Barcha ko‘rsatkichlar bitta manbadan olinadi: avval World Bank (bir xil birliklar, uzun
   qator), ishsizlik uchun — SIAT (World Bank dagi tanlangan qator — XMT modeli bahosi). Tanlangan manba javob bermasa yoki
   qiymati bo‘lmasa, hammasi bor ikkinchi manba ishlatiladi. Bittasi yetmasa, ikkalasi yil bo‘yicha
   birlashtiriladi. Har ikki holat `notes` da yoziladi.
7. **Bitta milliy yillik jadval:** `Yil` va o‘qiladigan ASCII ustunlar (`inflyatsiya`, `yaim_osishi`) — kichik
   model ustun nomini aynan takrorlay olishi uchun. To‘liq nom va birlik ustun izohida va `indicator_meta` da
   (`column_labels`). Qiymat o‘zgartirilmaydi, bo‘sh yil to‘ldirilmaydi.
8. **Provenance mavjud importlardan olinadi.** `import_worldbank` va `import_siat` ikkiga bo‘lindi: `prepare_*`
   (jadval va provenance) va saqlash; ularning natijasi o‘zgarmadi. Aralash to‘plam SIAT ko‘rinishida
   saqlanadi, `publisher` da ikkala manba (CC BY 4.0) yoziladi, to‘liq asl provenance’lar — `sources` da.
9. **Takror yaratilmaydi.** Foydalanuvchida aynan shu ko‘rsatkichlar, yillar va qiymatlar bilan avtomatik
   yuklangan to‘plam bo‘lsa, o‘sha qaytariladi. Manba qiymatni yangilagan bo‘lsa, yangi to‘plam yaratiladi.
10. **Maxfiylik.** Statistika API lariga faqat ko‘rsatkich kodi, mamlakat va yillar ketadi, savol matni emas.
    `sensitive` bo‘lsa, hech qanday so‘rov yuborilmaydi. `local_only` faqat LLM provayderini cheklaydi.

11. **Chatda.** Router (ADR-028) `data` vositasini tanlasa, jadval yuklanadi va mavjud tahlil yordamchisi
    o‘zgarishsiz ishlaydi: reja, hisob, sharh, raqamlar tekshiruvi; run suhbat xabariga bog‘lanadi. «Endi prognoz
    qil» kabi davom savolida router oldingi tahlil jadvalini tanlashi mumkin — yangi so‘rov yuborilmaydi.

## Oqibatlar
- Chat jadval yuklanmagan savolga rasmiy ma’lumot bilan tahlil boshlay oladi; manba va sana har doim saqlanadi.
- Lokal modelda (CPU) atamalarni ajratish 26–72 soniya oldi. Chat o‘z router so‘rovida atamalarni birga so‘rab
  (`TERMS_SCHEMA_PROMPT`), `terms` ni uzatsa, bu chaqiruv bo‘lmaydi.
- Ma’lum cheklovlar:
  - faqat milliy yillik qatorlar, bitta mamlakat; hududlar, choraklik va oylik ma’lumot — qo‘lda import;
  - hududlar kesimida bo‘lmagan (tasniflagichli) SIAT ko‘rsatkichlari olinmaydi;
  - jadvalda yo‘q atama boshqa mamlakat uchun topilmaydi (SIAT faqat O‘zbekiston);
  - model atamani umumlashtirib yuborsa («paxta eksporti» o‘rniga «eksport»), kod buni bilmaydi — shuning uchun
    tanlangan ko‘rsatkich nomi javobda ko‘rsatilishi kerak.
- Aralash to‘plam bo‘yicha DOCX hisobotda ikkala manba ham matnda va adabiyotlar ro‘yxatida ko‘rsatiladi.
