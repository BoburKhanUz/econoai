# ADR-014: DOCX hisobot va manbalar kutubxonasi (4-bosqich)

**Holat:** Qabul qilingan (4-bosqich).

**Kontekst:**
- 4-bosqich talabi: jadval, grafik va APA/GOST uslubidagi adabiyotlar ro‘yxati bilan DOCX hisobot.
  Qabul mezoni: fayl Word va LibreOffice’da to‘g‘ri ochiladi.
- Qoida 10: raqamlar faqat hisobdan olinadi. Qoida 11: har bir ilmiy da’vo manbaga (DOI/URL) bog‘lanadi.
- Grafiklar 3-bosqichda server tomonida matplotlib bilan chiziladi (ADR-013).

## Qaror

1. **DOCX kutubxonasi: `python-docx` 1.2.0**
   - Litsenziya: MIT. Oxirgi reliz 2025-06-16, Python ≥ 3.9 talab qiladi, faol yuritiladi.
   - Bog‘liqligi `lxml` (BSD-3) va `typing_extensions`. Ikkalasi ham Docling orqali `uv.lock` da allaqachon bor edi,
     shuning uchun lock fayliga yangi paket qo‘shilmadi, faqat asosiy dependency ro‘yxatiga ko‘chdi.
   - Muqobillar:
     - `docxtpl` shablonlari Jinja qatlami qo‘shadi, bizga kerak emas;
     - LibreOffice orqali HTML → DOCX konvertatsiyasi API konteynerida ~500 MB qo‘shadi va natijasi kamroq nazorat qilinadi;
     - Pandoc alohida binar talab qiladi.

2. **Hisobot holatsiz (stateless):** `POST /api/reports/docx` spetsifikatsiyani qabul qilib, faylni darhol qaytaradi.
   - Spetsifikatsiya tarkibi: sarlavha, muallif, uslub, tartiblangan bo‘limlar (matn, tahlil natijasi, adabiyotlar sharhi)
     va kutubxonadagi manbalar.
   - Hisobot jadvali yo‘q: hamma narsa saqlangan natijalar (`analysis_runs`) va manbalardan (`saved_works`) qayta yig‘iladi.
     Bir xil spetsifikatsiya har doim bir xil mazmun beradi. Hisobot tuzish holati brauzerda (localStorage) saqlanadi.
   - Saqlangan hisobotlar ro‘yxati kerak bo‘lsa, keyin alohida migratsiya bilan qo‘shiladi.

3. **Hisobot mazmuni**
   - Grafik — UI’dagi aynan o‘sha matplotlib figurasi, PNG formatda (200 dpi).
   - Jadvallar — saqlangan `AnalysisResult` dan. Raqam formati UI bilan bir xil.
   - Ma’lumot manbai provenance’dan olinadi:
     - World Bank uchun ko‘rsatkichlar, mamlakatlar, yillar, olingan sana va CC BY 4.0;
     - `is_sample` bo‘lsa, «NAMUNA MA’LUMOT» deb belgilanadi.
   - AI sharhi doim «avtomatik yaratilgan» deb belgilanadi. Unda model nomi va raqam tekshiruvi natijasi ko‘rsatiladi.
     Tasdiqlanmagan raqamlar sariq rang bilan ajratiladi va ogohlantirish beriladi. Tekshiruvsiz sharh «tekshirilmagan» deb yoziladi.
   - Adabiyotlar ro‘yxati quyidagilardan tuziladi:
     - tanlangan manbalar;
     - avtomatik qo‘shiladigan manbalar:
       - World Bank WDI (agar uning ma’lumoti ishlatilgan bo‘lsa; CC BY talab qiladigan atribut);
       - statsmodels (Seabold & Perktold, 2010, DOI 10.25080/Majora-92bf1922-011, Crossref’da tekshirilgan);
       - linearmodels (dasturiy ta’minot sifatida, URL bilan; yili ma’lum emas, shuning uchun «n.d.»).
     - SciPy 1.0 maqolasining 112 muallifi bor, ro‘yxatga kiritilmadi.
   - APA uchun matnda «(World Bank, 2026)» ko‘rinishidagi iqtibos ishlatiladi, GOST uchun «[n]».

4. **Iqtibos uslublari o‘zimizniki** (`app/references/styles.py`).
   - citeproc-py va CSL uslub fayllari ko‘rib chiqildi, lekin ishlatilmadi. Sabablari:
     - GOST CSL fayllari asosan rus tilidagi yorliqlarga mo‘ljallangan;
     - bizga faqat ikkita uslub va oltita manba turi kerak.
   - Formatlovchi kursivni hisobga olgan segmentlar qaytaradi. Bir xil natija UI’da HTML, hisobotda DOCX run sifatida chiqadi.
   - Sarlavha registri o‘zgartirilmaydi, chunki avtomatik sentence case ishonchli emas.

5. **Manbalar kutubxonasi (`saved_works`)**
   - Qidiruv natijasi saqlanganda, DOI bo‘lsa Crossref `/works/{doi}` orqali jild, son, sahifa va nashriyot olinadi.
     Kesh va provenance ishlatiladi.
   - Crossref javob bermasa, qidiruv natijasining o‘z ma’lumoti ishlatiladi va bu belgilanadi.
   - Kutubxona scraping qilmaydi va Scopus’ga murojaat qilmaydi (ADR-006).

6. **Tekshiruv**
   - Har bir hisobot testi:
     - DOCX’ni python-docx bilan qayta ochadi;
     - jadval, rasm va adabiyotlar sonini tekshiradi.
   - `-m docx_render` belgili test faylni LibreOffice headless orqali PDF’ga aylantiradi.
     Bu test lokal ishlatiladi va CI’da alohida qadam sifatida ishga tushiriladi.

## Oqibatlar
- API image’iga yangi tizim paketi qo‘shilmaydi. LibreOffice faqat test bosqichida kerak.
- Word’da ochilishi lokal sinalmagan, chunki muhitda Word yo‘q. Tekshiruv LibreOffice va python-docx bilan qilinadi.
  OOXML strukturasi python-docx tomonidan yaratiladi.
