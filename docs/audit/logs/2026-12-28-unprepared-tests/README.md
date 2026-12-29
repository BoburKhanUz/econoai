# Tayyorlanmagan savollar, haqiqiy kitob va 20 foydalanuvchi (2026-12-28)

Maqsad: 3-yanvar namoyishidan oldin shu paytgacha **sinalmagan** uchta narsani sinash va topilgan xatoni tuzatish.
Bulut mashina (4 CPU, GPU yo‘q), lokal `gemma4:e4b` va `bge-m3`, bulut modellari o‘chiq. Ma’lumot manbalari — haqiqiy
World Bank, XVF (IMF) va SIAT. Qarorlar: [ADR-033](../../../decisions/ADR-033-published-documents-and-comparison.md).

## Natijalar

| Sinov | Oldin | Tuzatilgandan keyin | Fayl |
|---|---|---|---|
| 30 ta tayyorlanmagan savol: AI to‘g‘ri yo‘lni tanlaydimi (o‘zbek lotin/kirill, rus, ingliz, imlo xatosi bilan) | 30/30 | — | `1-routing-30-questions.log` |
| 20 foydalanuvchi bir vaqtda (6 tasi AI dan so‘raydi): xatolar | 5 (20 ta qidiruvdan) | 0 | `2-users-before.log`, `3-users-after.log` |
| — qidiruv, median | 61.2 s | 18.5 s | |
| — AI javobi tugagan | 6/6 | 6/6, 18–125 s | |
| 106 betlik kitob (PDF): savolga javob, bet bilan | kitob «maxfiy» deb rad etildi | 4/4: uchta mazmunli javob, bitta «javob topilmadi» (kitobda yo‘q mavzu) | `4-book-answers.log` |
| Oddiy qiymat, o‘zgarish va solishtirish savollari | qiymat o‘rniga prognoz, soxta «ishonch oralig‘i», qayta savol | to‘g‘ri, 7–18 s (AI navbati bo‘sh bo‘lsa) | `5-values-before.log`, `6-values-after.log` |

Kitob CPU da 2222 s da o‘qildi (286 parcha, 6 bet OCR). Javoblardagi 6.4%, 0.70%, 37%, 90% va 600 mln dollar kitob
matni bilan qo‘lda solishtirildi: mos.

`6-values-after.log` da uchta bosqich bor. Birinchi ikkisida (`ask-dyn`, `ask-dyn2`) SIAT jadvallari uchun eski xato
hali ko‘rinadi: bu tuzatish yo‘lida topilgan, `ask-dyn3` va `ask-dyn4` da yo‘q.

## Regressiya

| Tekshiruv | Natija | Fayl |
|---|---|---|
| `demo_scenarios.py --only 6 --expect-llm --render` | o‘tdi, 513 s, ogohlantirishsiz | `7-demo6.log` |
| Playwright, haqiqiy model (`E2E_EXPECT_LLM`, `E2E_EXPECT_PLAN`) | 46/46, 17.9 daqiqa | `8-playwright.log` |
| `smoke_test.py --expect-llm` | o‘tdi: 90 PASS, 0 FAIL, 0 WARN | `9-smoke.log` |
| `demo_scenarios.py --only 1,2,3,4,5 --deep --expect-llm --render` (`develop` `762ac5c`) | o‘tdi: 78 PASS, 0 FAIL, 0 WARN, 2730 s | `10-demo-1-5.log` |
| Backend to‘plami, yakuniy kodda | 1365 unit + 419 integratsiya va kontrakt, 0 xato | — |

Regressiyadan keyin faqat gap va yozuvlar o‘zgardi (`fix(chat): clearer sentences…`, `fix(web): do not call…`); ular
unit, integratsiya va web (82) testlari hamda ekranda qayta tekshirildi. 1–5-ssenariylar bugun qayta yurgizilmadi
([oxirgisi](../2026-12-27-final-regression/README.md)).

## Qolgan cheklovlar
- Lokal kichik modelning o‘zbekchasi ba’zi joyda g‘aliz (kitob javoblarida ko‘rinadi). Raqam va betlar tekshiriladi, uslub yo‘q.
- 30 ta savolda faqat yo‘l tanlash tekshirildi; to‘liq javobi haqiqiy model bilan tekshirilgani — `5`, `6` va `4` fayllardagilar.
- «Paxta hosildorligi» rasmiy ro‘yxatda topilmaydi: dastur buni aytadi va yaqin nomlarni ko‘rsatadi.
- Noutbuk GPU sida va Microsoft Word da sinalmagan.

## Word hisobotini o‘qib topilgan nuqsonlar

1–5-ssenariylar xatosiz o‘tdi, lekin chuqur tadqiqot hisobotini o‘qiganda avtomatik tekshiruv ko‘rmaydigan uchta nuqson chiqdi:

1. Hisobot boshida «Barcha raqamlar statsmodels/linearmodels hisob-kitobidan olingan» deyilgan, aslida bu hisobotdagi raqamlar maqolalardan olingan. Endi izoh hisobot mazmuniga qarab yoziladi.
2. «Foydalanilgan adabiyotlar» ga matnda keltirilmagan 4 ta manba ham kirgan. Endi chuqur tadqiqotda faqat keltirilganlari yoziladi.
3. Muallif «World Bank» ro‘yxatda «Bank, W.» bo‘lib chiqqan. Endi tashkilot nomi butun yoziladi.

## «Scopus dan elektron biznes bo‘yicha maqolalarni topib ber» (2026-12-29)

Haqiqiy model (`gemma4:e4b`) va haqiqiy bazalar bilan, `11-scopus-question.log`:

- **Topilgan xato:** AI «Scopus» ni mavzu deb tushunib, `e-business Scopus database` ni qidirdi va Scopus haqidagi
  bibliometrik ishlarni berdi. Endi baza nomi qidiruvga kirmaydi, ulanmagan baza nomi so‘ralsa, buni dastur o‘zi aytadi.
- **Ikkinchi xato:** «e-business» oddiy «business» deb sanalib, «Business Ready 2025» uchinchi o‘ringa chiqqan edi.
  Endi «e-…» so‘zi butun solishtiriladi va shu ish 17-o‘ringa tushdi.
- **Cheklov:** sinov paytida OpenAlex javob bermadi (kalitsiz limit, keyin 503), shuning uchun eng ko‘p iqtibos olingan ishlar
  ro‘yxatda yo‘q. OpenAlex kaliti bilan sinalmagan.

### Saralash (2026-12-29, `12-search-order.log`)

Sakkizta mavzu bo‘yicha haqiqiy bazalarning bir xil javoblarida eski va yangi tartib solishtirildi, so‘ng ikki savol haqiqiy
model bilan berildi. OpenAlex bu safar ishladi (kalitsiz).

- Faqat mamlakat nomi mos kelgan ishlar («yong‘oq genetikasi», «Business Ready 2025») chiqmaydi: ikkala savolda 20/20 ish mavzuga oid.
- Mavzuga bir xil mos ishlar orasida yiliga ko‘p iqtibos olgani yuqorida; Amit va Zott (2001) birinchi o‘rinda.
- Har bazadan 10 emas, 25 ta ish olinadi; O‘zbekiston ishlariga kamida 4 o‘rin ajratiladi.
- **Cheklov:** `/search` sahifasi va chuqur tadqiqot eski tartibda qoldi. OpenAlex ishlamasa, mashhur ishlar baribir kamroq chiqadi.
