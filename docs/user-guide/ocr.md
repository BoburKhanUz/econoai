# Skanerlangan PDF va OCR

EconoAI skanerlangan PDF dagi matnni **OCR** (optik belgi tanish) orqali o‘qiydi. Skanerlangan PDF — matni
alohida qatlam emas, faqat rasm bo‘lgan PDF: skaner yoki telefon kamerasi bilan olingan sahifalar.
Texnik qaror: [ADR-020](../decisions/ADR-020-ocr-scanned-pdf.md).

## Qanday ishlaydi

1. «Hujjatlar» sahifasida PDF yuklang — boshqa PDF lar kabi.
2. Tizim har bir sahifada matn qatlami bor-yo‘qligini tekshiradi.
   - **Oddiy PDF** (Word dan saqlangan, jurnal maqolasi va h.k.) — avvalgidek, OCR siz o‘qiladi. Tezlik
     o‘zgarmaydi.
   - **Skanerlangan sahifa** — matni OCR bilan tanib olinadi. Bunga har bir bet uchun taxminan 1–2 soniya
     qo‘shiladi. Birinchi skanerlangan hujjatda OCR modeli yuklangani uchun biroz ko‘proq vaqt ketadi.
3. Tanib olinadigan tillar: **o‘zbek (lotin va kirill), rus, ingliz**. Bir hujjatda yoki bir sahifada
   aralash kelsa ham bo‘ladi.
4. Hujjat «Tayyor» bo‘lgach, unga oddiy hujjat kabi savol bering. Javobda bet raqami turadi;
   u bosilsa, o‘sha betdan o‘qilgan matn ochiladi.

Word (.docx) fayllar OCR qilinmaydi: ularda matn doim bor.

## Hujjat ro‘yxatida nima ko‘rinadi

Matni OCR orqali o‘qilgan hujjatda:
- tafsilotlar qatorida **«N bet OCR»** yozuvi turadi;
- quyidagi ogohlantirish chiqadi:

  > Skanerlangan N bet matni OCR orqali tanib olindi — xatolar bo‘lishi mumkin. Muhim raqam va
  > iqtiboslarni asl hujjat bilan solishtiring.

OCR xato qilishi mumkin: o‘xshash harflar (l/I, 0/O), o‘ va g‘ dagi belgi, kasr vergullari. Raqam yoki
iqtibosni ishlatishdan oldin [n] havolani ochib, uni asl sahifa bilan solishtiring.

## Yaxshi natija uchun

- **Skaner:** 300 dpi, oq-qora yoki kulrang rejim, sahifa tekis.
- **Telefon:** yorug‘ joyda, soyasiz, sahifaga tik qarab suratga oling. Iloji bo‘lsa, «hujjat skaneri»
  rejimidan foydalaning.
- Juda xira, dog‘li yoki shovqinli skanlar yomon tanib olinadi.
- Qo‘lyozma matn tanib olinmaydi.

## Xato xabarlari

| Xabar | Ma’nosi | Nima qilish kerak |
|---|---|---|
| «Hujjatdan matn topilmadi: skanerlangan sahifalar OCR orqali ham o‘qilmadi …» | OCR sahifadan matn topa olmadi | Sifatliroq skan yuklang (300 dpi, tekis, yorug‘) |
| «Skanerlangan hujjat: matnni tanib bo‘lmadi — OCR vositasi ishga tushmadi …» | Serverda OCR vositasi yoki til fayli o‘rnatilmagan | Administratorga xabar bering |
| «Hujjatdan matn topilmadi (… OCR o‘chirilgan …)» | OCR sozlamada o‘chirilgan | Administratorga xabar bering |

## Administrator uchun

Sozlamalar `.env` faylida (standart qiymatlar `.env.example` da):

| O‘zgaruvchi | Standart qiymat | Ma’nosi |
|---|---|---|
| `DOCS_OCR_ENABLED` | `true` | OCR yoqilgan. `false` bo‘lsa, skan PDF «matn topilmadi» bilan tugaydi |
| `DOCS_OCR_ENGINE` | `tesseract` | Muqobil: `rapidocr` (pastga qarang) |
| `DOCS_OCR_LANGS` | `uzb,uzb_cyrl,rus,eng` | Tesseract til fayllari (worker image da o‘rnatilgan) |
| `DOCS_OCR_MIN_CHARS` | `20` | Matn qatlamida shundan kam belgi bor va rasmi bor sahifa skan hisoblanadi |

O‘zgartirgandan keyin: `docker compose up -d worker`.

- **Tesseract** va til fayllari worker image ichida. Ishlash paytida internet kerak emas.
- **Muqobil vosita:** `DOCS_OCR_ENGINE=rapidocr` va `DOCS_OCR_LANGS=iso:uz`. Kuchli shovqinli lotin
  skanlarda yaxshiroq bo‘lishi mumkin. Lekin u bir vaqtda faqat bitta yozuvni o‘qiydi, image da faqat lotin
  modeli bor, va o‘/g‘ dagi belgini tashlab yuboradi.
- **Xotira:** birinchi skanerlangan hujjatdan keyin worker xotirasi ~0,6 GB ko‘payadi (jami ~1,9 GB).
  Sababi — OCR li ikkinchi Docling konverteri.
- **Log:** worker logidagi `OSD failed ... Too few characters` yozuvlari zararsiz.

## Cheklovlar (sinalmagan)

- Barcha o‘lchovlar sintetik (dasturda yaratilgan) skan sahifalarda qilingan. Haqiqiy foydalanuvchi
  skanlari, eski mashinka matni va murakkab jadvalli skanlar hali sinalmagan.
- Kirill matn sifati faqat bitta sintetik sahifada tekshirilgan.
- Aralash PDF da (matnli betlar + skan betlar) matnli betlardagi rasm va grafiklar ham OCR qilinadi.
  Grafik yozuvlari matnga qo‘shilib qolishi mumkin.
