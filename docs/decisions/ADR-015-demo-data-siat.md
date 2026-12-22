# ADR-015: Namoyish ma’lumotlari — SIAT ochiq statistikasi va o‘quv PDF lari (4-bosqich)

**Holat:** Qabul qilingan (4-bosqich).

**Kontekst:**
- Namoyishning 2-senariysi: hududlar bo‘yicha XLSX → panel regressiya → o‘zbekcha sharh → prognoz grafigi.
- Qoidalar:
  - mock ma’lumot va haqiqiy natija aralashtirilmaydi (qoida 6);
  - raqamlar faqat haqiqiy manbadan olinadi (qoida 10);
  - scraping taqiqlanadi;
  - litsenziyasi noma’lum ma’lumot ishlatilmaydi.
- 3-bosqichda SIAT (stat.uz) foydalanish shartlari tekshirilmagani uchun qo‘shilmagan edi.
- World Bank WDI mamlakatlar kesimida bo‘lgani uchun «hududlar» talabiga to‘g‘ri kelmaydi.

## Qaror

1. **Manba: SIAT portali (O‘zbekiston Respublikasi Statistika agentligi), litsenziya CC BY 4.0.**
   - Har bir ko‘rsatkich sahifasi o‘z metama’lumotida (schema.org `Dataset`) quyidagilarni e’lon qiladi:
     - `"license": "https://creativecommons.org/licenses/by/4.0/"`;
     - `"isAccessibleForFree": true`;
     - yuklab olish manzillari (`distribution`).
   - Ma’lumot portal e’lon qilgan ochiq fayllardan olinadi:
     `https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_<id>.json`. HTML sahifalar tahlil qilinmaydi
     (scraping emas).
   - Ishlatilgan ko‘rsatkichlar:
     - 660 — aholi jon boshiga YHM;
     - 1900 — nomoliyaviy aktivlarga investitsiyalar;
     - 246 — doimiy aholi;
     - 2835 — mehnatga layoqatli aholi.

     Kesim: 14 hudud, 2010–2025 yillar.
2. **Shakl: hozircha connector emas, faqat skript.**
   - `scripts/make_demo_data.py` `demo/data/*.xlsx` fayllarini yaratadi. Qiymatlar o‘zgartirilmaydi.
   - Hisoblangan ustunlar (kishi boshiga, ulush, ln) va ularning formulalari, manba, kod, birlik, agentlik izohi,
     yuklab olish sanasi va litsenziya «Manba» varag‘ida yoziladi.
   - Fayllar repozitoriyda saqlanadi, chunki CC BY 4.0 manba ko‘rsatilsa qayta tarqatishga ruxsat beradi.
     Shu sababli namoyish internet holatiga bog‘liq bo‘lmaydi.
   - To‘liq SIAT connectori (qidiruv, provenance, kesh) — MVP dan keyin, alohida qaror bilan
     (qabul qilindi: [ADR-019](ADR-019-siat-connector.md)).
3. **Namoyish PDF lari — o‘zimiz yozgan o‘quv matnlari.**
   - Uchinchi tomon maqolalarini repozitoriyga joylash litsenziya tekshiruvini talab qiladi.
   - Shuning uchun `demo/docs/` dagi ikki matnni EconoAI jamoasi yozgan. Har bir sahifada
     «namoyish uchun, ilmiy nashr emas» belgisi bor.
   - Ulardagi da’volar manbalarga bog‘langan; DOI lar Crossref orqali tekshirilgan.

## Oqibatlar
- 2-senariy haqiqiy rasmiy statistika bilan ishlaydi. Natijalar (koeffitsiyent, Hausman, prognoz) dasturda
  hisoblanadi.
- SIAT ma’lumotlari yangilansa, skriptni qayta ishga tushirish kifoya. Bunda namoyishdagi raqamlar o‘zgarishi
  mumkin, chunki agentlik qayta ko‘rib chiqadi (masalan, 2017 yildan aholi ro‘yxati asosida).
- Panel vositasidagi kamchilik tuzatildi. Ilgari `time_effects` faqat FE ga qo‘llanardi. Endi pooled va RE ga ham
  davr dummy o‘zgaruvchilari qo‘shiladi, shuning uchun Hausman testi bir xil spetsifikatsiyani solishtiradi.
  Golden test: statsmodels OLS bilan `C(year)` va LSDV.
