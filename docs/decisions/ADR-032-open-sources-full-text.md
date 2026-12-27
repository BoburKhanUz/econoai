# ADR-032: Ochiq to‘liq matn va yangi ilmiy manbalar

**Holat:** Qabul qilingan
**Sana:** 2026-12-27

## Kontekst
- Chatdagi ilmiy qidiruv faqat annotatsiyani o‘qir edi; ilmiy ishning usuli va natijasi ko‘pincha matn ichida.
- O‘zbekistondagi ishlar umumiy qidiruvda chet el ishlari ostida qolib ketadi.
- Scopus, ScienceDirect va shunga o‘xshash bazalarni scraping qilish so‘ralgan edi. Bu ADR-006 va loyiha
  qoidalariga zid; o‘rniga rasmiy ochiq yo‘llar kengaytiriladi
  ([manbalar rejasi](../architecture/ilmiy-manbalar-rejasi.md)).

## Qaror
1. **Yangi manbalar:** `doaj`, `openaire`, `hal`, `worldbank_okr` (`SEARCH_EXTRA_SOURCES`), `openalex_uz`, `ziyonet` (`SEARCH_LOCAL_SOURCES`).
   Alohida sozlama, chunki mavjud `.env` dagi `SEARCH_SOURCES` ularni o‘chirib qo‘ymasligi kerak.
   Jahon bankining Documents & Reports API si olinmadi: umumiy shartlari foydalanuvchilar bilan kelishuv talab
   qiladi. O‘rniga har bir ishi litsenziyasi bilan chiqadigan ochiq repozitoriysi (OKR) ulandi.
2. **Mahalliy manbalarga o‘zbekcha atama yuboriladi** (savoldan ajratilgan tushuncha nomlari), ZiyoNET ga lotin va
   kirill yozuvida. ZiyoNET dan faqat iqtibos keltirsa bo‘ladigan turlar olinadi (referat va kurs ishi emas).
3. **Tartibni dastur belgilaydi:** sarlavha va annotatsiyada savolning nechta tushunchasi borligiga qarab.
4. **Ochiq PDF o‘qiladi** (`app/connectors/fulltext.py`): baza ochiq deb bergan manzil yoki Zenodo API. Robots.txt
   hurmat qilinadi, 403 dan keyin urinilmaydi, hajm va vaqt chegarasi bor. Olib bo‘lmasa — annotatsiya.
5. **Xavfsizlik:** manzil tashqaridan keladi, shuning uchun har bir yo‘naltirishda faqat ommaviy IP ga ruxsat (SSRF);
   PDF alohida jarayonda, xotira va vaqt chegarasi bilan ochiladi. OCR qilinmaydi.
6. **Modelga butun matn emas, parchalar beriladi:** har ishdan 2 tagacha, savol tushunchalari va natija so‘zlari
   bo‘yicha tanlanadi. Parcha beti, PDF manzili, litsenziyasi va olingan vaqti bilan saqlanadi va foydalanuvchiga
   ko‘rinadi; raqam tekshiruvi ham shu matnlar bilan ishlaydi.
7. **Yangi dependency — `pypdfium2`** (BSD-3-Clause / Apache-2.0; PDFium). Docling orqali lock faylda allaqachon bor
   edi, faol yangilanadi. Docling bu yerda ishlatilmaydi: og‘ir va faqat worker da.
8. **Chuqur tadqiqot eski manbalarda qoladi:** reja va chegaralari shular bilan o‘lchangan.

## Oqibatlar
- Javob bir necha soniyaga kechikadi; topilgan ishlar esa o‘qish tugamasdan ko‘rinadi.
- Ba’zi saytlar (ScienceDirect, Wiley, NBER) avtomatik yuklashni rad etadi — ular annotatsiya bilan qoladi.
- Skaner qilingan PDF o‘qilmaydi. O‘qilgan matn keshda saqlanadi va oflayn namoyishda ishlaydi.
- Parcha matni suhbatda saqlanadi, Word hisobotga ko‘chirilmaydi.
