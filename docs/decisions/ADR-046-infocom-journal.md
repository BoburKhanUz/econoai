# ADR-046: «Raqamli iqtisodiyot» jurnali (infocom.uz) OAI-PMH siz ulanadi

- **Holat:** Qabul qilingan
- **Sana:** 2027-01-01
- **Bog‘liq:** ADR-032 (ochiq to‘liq matn), ADR-039 (jurnallar), ADR-043 (maqolalar xotirasi)

## Muammo
Foydalanuvchi infocom.uz dagi «Raqamli iqtisodiyot» ilmiy-elektron jurnalini qo‘shishni so‘radi. Jurnal OAK ro‘yxatida,
muassisi — «Raqamli iqtisodiyot tadqiqotlari markazi» davlat muassasasi. Saytda ADR-039 dagi kabi OAI-PMH yo‘q.

## Tekshirilgani (2027-01-01)
- Har bir jurnal sonining ochiq sahifasida maqolalar ro‘yxati tayyor ma’lumot ko‘rinishida turadi: sarlavha, mualliflar,
  annotatsiya, kalit so‘zlar, PDF manzili. 25 sonda 2727 ta maqola, 2702 tasida PDF. Kirish (login) so‘ralmaydi.
- Ikki maxsus son (2024-yil dekabr va 2026-yil may) faqat butun jurnal PDF si bo‘lib turadi, maqolalari alohida emas:
  bu qarorda ular ulanmadi (sayt bo‘yicha 439 va 277 maqola); keyin ADR-048 bilan ulandi.
- `api.infocom.uz/robots.txt` hech narsani taqiqlamaydi; `infocom.uz` da bunday fayl yo‘q. Qayta foydalanishni
  taqiqlovchi yoki **ruxsat beruvchi litsenziya matni ham topilmadi**.
- Tasodifiy 16 ta maqola dasturning o‘z o‘quvchisi bilan o‘qildi: 16 tasi to‘liq (7–15 bet).

## Qaror
1. Jurnal `rit` kaliti bilan `JOURNALS` ga qo‘shiladi va o‘sha `harvest-journals` buyrug‘i bilan yig‘iladi
   (`app/journals/infocom.py`). Faqat sonlar sahifasi ochiladi: 26 ta so‘rov, bittadan, orasida 2 soniya. Login so‘ralsa
   yoki sahifa tuzilishi o‘zgarsa, yig‘ish sababini aytib to‘xtaydi; avval saqlangani qoladi.
2. Bazaga **tavsif** yoziladi, havola maqolaning saytdagi sahifasiga beriladi.
3. **To‘liq matn** ADR-032 dagi boshqa ochiq PDF lar kabi savol paytida o‘qiladi va faqat 72 soatlik keshda turadi.
   Litsenziya yo‘qligi uchun maqolalar xotirasiga (ADR-043) **doimiy saqlanmaydi** va fonda ommaviy o‘qilmaydi.
4. Faqat `api.infocom.uz` dagi PDF olinadi; sayt «pullik» deb belgilagan maqolaning PDF si olinmaydi.

## Oqibat
- Yangi sonlar uchun buyruq takrorlanadi; sayt nima o‘zgarganini aytmagani uchun ro‘yxat har safar boshidan o‘qiladi
  (1–2 daqiqa). Saytdan o‘chirilgan maqola bizda qoladi.
- Sayt «test rejimida»: tuzilishi o‘zgarsa, o‘quvchini tuzatish kerak bo‘ladi.
- Tahririyat Creative Commons litsenziyasini ko‘rsatsa yoki yozma ruxsat bersa, matnni doimiy saqlash mumkin bo‘ladi.
