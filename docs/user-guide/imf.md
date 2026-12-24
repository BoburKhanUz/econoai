# IMF ko‘rsatkichlari (World Economic Outlook) — foydalanuvchi qo‘llanmasi

«Ma’lumot tahlili» sahifasida **IMF ko‘rsatkichlari (World Economic Outlook)** bloki bor. U Xalqaro valyuta
jamg‘armasining (IMF) World Economic Outlook (WEO) bazasidan makroiqtisodiy ko‘rsatkichlarni to‘g‘ridan-to‘g‘ri
tahlil uchun ma’lumotlar to‘plami sifatida olib keladi. Texnik qaror: `docs/decisions/ADR-021-imf-weo-connector.md`.

## Nima bor
- **Ko‘rsatkichlar:** YaIM (real o‘sish, joriy narxlarda, aholi jon boshiga, PPP), inflyatsiya (iste’mol narxlari
  indeksi), ishsizlik, aholi, davlat daromadi, xarajati, balansi va qarzi, joriy hisob balansi, jamg‘arma va
  investitsiya, eksport va import hajmi o‘sishi. O‘zbekiston uchun 38 ta ko‘rsatkich bor (2026-yil oktabr nashri).
- **Mamlakatlar:** IMF a’zolari (ISO3 kodi bilan, masalan `UZB`, `KAZ`, `KGZ`, `TJK`, `TKM`).
- **Davriylik:** faqat yillik. Qatorlar odatda 1990-yillardan boshlanadi.
- **Til:** ko‘rsatkich nomlari IMF e’lon qilganidek — inglizcha.
- **Kalit kerak emas.** Natija 7 kun keshda saqlanadi.

## Qanday import qilinadi
1. **Mamlakatlar** maydoniga ISO3 kodlarini vergul bilan yozing. Sukut bo‘yicha — `UZB`.
2. **Ko‘rsatkichni qidirish** maydoniga inglizcha so‘z yoki IMF kodini yozing. Misollar:
   - `GDP`, `consumer price`, `unemployment`, `gross debt`, `current account`;
   - `NGDP_RPCH` (YaIM real o‘sishi), `PCPIPCH` (inflyatsiya).

   Tez qidiruv tugmalari ham bor. Ro‘yxatda har bir ko‘rsatkich yonida birinchi mamlakat uchun «ma’lumot bor» yoki
   «ma’lumot yo‘q» belgisi turadi. Ma’lumoti borlari yuqorida.
3. Kerakli ko‘rsatkichlarni belgilang (ko‘pi bilan 5 ta). Har bir tanlangan ko‘rsatkich ostida mamlakatlar
   bo‘yicha yillar ko‘rinadi, masalan: «UZB: 1992–2031 (haqiqiy 2025 gacha, keyin IMF prognozi)».
4. Xohlasangiz, **Yildan / Yilgacha** maydonlarini to‘ldiring. Bo‘sh qolsa, mavjud barcha yillar olinadi.
5. **IMF prognozlarini ham qo‘shish** — sukut bo‘yicha o‘chiq (pastda batafsil).
6. **Import qilish** tugmasini bosing. Yangi to‘plam ro‘yxatga qo‘shiladi va darhol tanlanadi.

## Jadval ko‘rinishi
`iso3, country, year, imf_<KOD>, …` — har bir mamlakat va yil uchun bitta qator. Masalan, `imf_NGDP_RPCH`
ustuni — YaIM real o‘sishi, %. Ustun tanlagichda va AI sharhida ko‘rsatkichning to‘liq IMF nomi ko‘rsatiladi.
Bu jadvalda tavsifiy statistika, korrelyatsiya, regressiya va panel modelini (`iso3` — obyekt, `year` — vaqt)
ishlatish mumkin. Vaqt qatori tahlili uchun bitta mamlakatni tanlang.

**Qiymatlar to‘liq birlikda.** Masalan, `NGDPD` (YaIM, AQSh dollari) 2024-yil O‘zbekiston uchun 121 352 102 000.
IMF jadvallarida bu son «121,352 milliard» deb ko‘rsatiladi. EconoAI masshtabni o‘zgartirmaydi; tozalash
hisobotida bu haqda izoh bor.

## Haqiqiy ma’lumot va IMF prognozi
WEO har bir mamlakat uchun **oxirgi haqiqiy yil**ni e’lon qiladi. Undan keyingi yillar — IMF xodimlarining
**prognozi**, haqiqiy kuzatuv emas. Masalan, 2026-yil oktabr nashrida: O‘zbekiston uchun haqiqiy 2025 gacha,
Qozog‘iston uchun 2024 gacha.
- Sukut bo‘yicha EconoAI **faqat haqiqiy ma’lumotni** oladi. Tashlab yuborilgan prognoz yillari tozalash
  hisobotida yoziladi.
- «IMF prognozlarini ham qo‘shish» belgilansa, prognoz yillari ham olinadi. Ular to‘plam manbasida, tozalash
  hisobotida va DOCX hisobotida alohida ko‘rsatiladi. Regressiya yoki prognoz modelida haqiqiy ma’lumot bilan
  aralashtirishdan oldin o‘ylab ko‘ring.

## Manba va atributsiya
Har bir IMF to‘plamida quyidagilar ko‘rsatiladi:
- jadval ustida: «Manba: International Monetary Fund, World Economic Outlook (WEO)», dataset sahifasi va
  foydalanish shartlariga havola, olingan sana;
- prognoz kiritilgan yoki kiritilmagani;
- API so‘rovlari ro‘yxati (natijani qayta olish uchun).

DOCX hisobotda manba qatori IMF talab qilgan shaklda yoziladi: «International Monetary Fund, World Economic
Outlook (WEO), https://data.imf.org/en/datasets/IMF.RES:WEO». Unga foydalanish shartlari havolasi, o‘zgartirishlar
tavsifi va adabiyotlar ro‘yxatidagi yozuv qo‘shiladi.

## Foydalanish shartlari (qisqacha)
To‘liq matn: https://www.imf.org/en/about/copyright-and-terms («Special Terms for Statistical Data»).
- IMF ma’lumotini yuklab olish, nusxalash, undan jadval/grafik/hisobot yaratish va tarqatish mumkin. Shart —
  **IMF manba sifatida ko‘rsatiladi** (EconoAI buni avtomatik qiladi).
- Ma’lumot buzilmaydi. Jiddiy o‘zgartirish bo‘lsa, bu ochiq yoziladi.
- **Tijoriy foydalanish** uchun IMF ruxsati kerak (copyright@imf.org).
- IMF ma’lumotini **LLM modellarini o‘qitish** uchun ruxsatsiz ishlatish mumkin emas.
- IMF logotipini ishlatmang; IMF bilan hamkorlik yoki IMF tasdig‘i borligini bildirmang.

## Xatolar va oflayn holat
- **«IMF (api.imf.org) javob bermadi»** — IMF serveri vaqtincha ishlamayapti. Keshda nusxa bo‘lsa, u ishlatiladi
  va «Diqqat: IMF hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi» deb yoziladi. Bo‘lmasa, keyinroq urinib
  ko‘ring.
- **«ko‘rsatkichi tanlangan mamlakat(lar) uchun topilmadi»** — IMF bu mamlakat uchun shu ko‘rsatkichni e’lon
  qilmagan (qidiruvdagi «ma’lumot yo‘q» belgisiga qarang).
- **«IMF WEO bu mamlakat kodlarini bilmaydi»** — ISO3 kodini tekshiring (masalan, `UZB`, `Uzbekistan` emas).
- **«Tanlangan davr va mamlakatlar uchun IMF WEO da qiymatlar yo‘q»** — yillar oralig‘ini kengaytiring.

## Cheklovlar
- Faqat World Economic Outlook bazasi; boshqa IMF bazalari (IFS, BOP, GFS) ulanmagan.
- Faqat yillik ma’lumot.
- Ko‘rsatkich nomlari inglizcha.
