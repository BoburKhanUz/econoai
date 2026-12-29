# ADR-039: O‘zbekiston iqtisodiyot jurnallari o‘z bazamizda (OAI-PMH)

**Holat:** Qabul qilingan
**Sana:** 2026-12-29

## Muammo
Mahalliy olimlarning ko‘p maqolasi OpenAlex, Crossref va DOAJ da yo‘q. Jurnal saytlarida qidiruv uchun API ham yo‘q.
Lekin ular (OJS) maqolalar ro‘yxatini aynan boshqa tizimlar yig‘ishi uchun **OAI-PMH** orqali beradi.

## Qaror
1. **Ikki jurnal ulanadi:** «Yashil iqtisodiyot va taraqqiyot» (13,5 ming yozuv) va TDIU ning «Iqtisodiyot va innovatsion
   texnologiyalar» jurnali (800 dan ortiq yozuv). Ro‘yxat kodda: `app/journals/oai.py` (`JOURNALS`).
2. **Maqola tavsifi bizning bazaga yig‘iladi** (sarlavha, mualliflar, annotatsiya, kalit so‘zlar, DOI, litsenziya,
   havola): `python -m app.cli harvest-journals`. Bu buyruq qo‘lda beriladi; keyingi safar faqat o‘zgarganlari
   so‘raladi. Saytdan o‘chirilgan maqola bizdan ham o‘chadi.
3. **Saytga ehtiyotkorlik bilan murojaat qilinadi:** bittadan so‘rov, orasida 2 soniya; TDIU saytining `robots.txt` ida
   aytilganidek 10 soniya. Rad javobi kelsa, qayta so‘ralmaydi. Sahifalar varaqlanmaydi (scraping emas).
4. **Qidiruv o‘z bazamizda** (`uz_journals` manbasi): so‘z boshi bo‘yicha, lotin va kirill bir xil ko‘riladi, sarlavhadagi
   so‘z annotatsiyadagidan ustun. Muallif bo‘yicha ham qidiradi (ADR-038). Tashqariga so‘rov ketmaydi, internetsiz ham
   ishlaydi, natija keshlanmaydi.
5. **To‘liq matn** faqat yozuvning o‘zida Creative Commons litsenziyasi bo‘lsa o‘qiladi (ADR-032 qoidalari bilan).
   Litsenziyasiz yozuvning tavsifi va havolasi ko‘rsatiladi, PDF si olinmaydi.
6. **DOI ochilishi tekshiriladi.** Jurnal DOI ni sahifada ko‘rsatib, ro‘yxatdan o‘tkazmagan holatlar ko‘p
   (1328 tadan 274 tasi, 2026-12-29). Nashriyotning ro‘yxatdan o‘tgan DOI lari Crossref dan olinadi; ro‘yxatda
   bo‘lmagan DOI ko‘rsatilmaydi, havola maqolaning jurnaldagi sahifasiga beriladi.
7. Yig‘ilmaguncha manba `not_configured`: namuna natija qaytarilmaydi. `SEARCH_JOURNALS=false` uni o‘chiradi.

Yangi kutubxona qo‘shilmadi: javob Python ning o‘z XML o‘quvchisi bilan o‘qiladi, `DOCTYPE` bo‘lgan javob rad etiladi.

## Oqibat
- O‘rnatishdan keyin buyruq bir marta beriladi; yangi maqolalar uchun vaqti-vaqti bilan takrorlanadi.
- Yozuvlardagi xatolar (chala sarlavha, noto‘g‘ri til belgisi) mualliflarniki; juda qisqa sarlavha va annotatsiya
  olinmaydi.
- Bu jurnallarda iqtiboslar soni yo‘q: tartiblashda bilib bo‘lmaydi, iqtibosi noma’lum ish kabi olinadi.
- Yana qo‘shish mumkin bo‘lgan OAI-PMH manbalar: in-academy.uz, inlibrary.uz, tadqiqot.uz (hali ulanmagan).
