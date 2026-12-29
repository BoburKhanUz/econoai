# ADR-038: Muallif bo‘yicha qidiruv va topilgan ro‘yxat haqidagi savol

**Holat:** Qabul qilingan
**Sana:** 2026-12-29

## Muammo
Foydalanuvchi bir olimning maqolalarini so‘radi. Model ismni mavzu deb oldi, bazalar umuman boshqa ishlarni qaytardi.
«Nechinchi yilgachasi chiqyabdi?» degan keyingi savol esa ro‘yxat haqida edi, lekin yangi qidiruvga ketdi va
«bir yil» so‘zi bor tibbiyot maqolalarini topdi.

## Qaror
1. **Ismni dastur taniydi, model emas** (`app/search/authors.py`): o‘zbekcha familiya qo‘shimchalari (-ov, -yev, -ova,
   -yeva) va qidiruv so‘zi yoki matnning o‘zi faqat ism. «To‘lov», «saylov» kabi so‘zlar chiqarib tashlangan.
   Boshqa ko‘rinishdagi ism (ikkita bosh harfli so‘z) ham sinab ko‘riladi; bunday muallif topilmasa, qidiruv odatdagidek
   mavzu bo‘yicha davom etadi.
2. **Bazalarning muallif maydoni so‘raladi:** OpenAlex (`raw_author_name.search`), Crossref (`query.author`), DOAJ
   (`bibjson.author.name`), har biri familiyaning bir necha yozilishi bilan (-oyeva, -oeva, -ayeva, -aeva, kirillcha).
   Boshqa manbalarda bunday maydon ulanmagan, ular so‘ralmaydi.
3. **Ishning mualliflar ro‘yxatini dastur solishtiradi.** Familiya va ism mos kelgan ishlargina ko‘rsatiladi. Faqat bosh
   harf mos kelsa — oxirida va izoh bilan. Hech narsa topilmasa, shu familiyali boshqa mualliflar nomi aytiladi, lekin ishlari
   ko‘rsatilmaydi.
4. **Javobni dastur yozadi**, model chaqirilmaydi: kichik model ismdoshlarning ishini so‘ralgan odamniki deb yozardi.
5. **Ro‘yxatdagi yillar haqidagi savolga** dastur saqlangan ro‘yxatdan sanab javob beradi. Ro‘yxat haqidagi boshqa savollar
   uchun modelga oldingi javob ro‘yxat bo‘lgani aytiladi.

## Oqibat
- Ism-familiyasi bir xil ikki olim ajratilmaydi (ORCID bo‘yicha qidirilmaydi): javobda bu aytiladi.
- Har bir bazadan eng ko‘pi 50 ta ish so‘raladi, shuning uchun ishi juda ko‘p olimda ro‘yxat to‘liq emas.
- Ko‘p mahalliy jurnal bu bazalarda yo‘q: «topilmadi» — «maqolasi yo‘q» degani emas.
