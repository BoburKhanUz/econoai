# AI sharhi tekshiruvi: kasrni foiz deb yozish — 2026-12-26

Asos: `2026-12-26-claims-new-tools.md`, «Qolgan cheklovlar» — «Kasr ulushni foiz deb yozish tekshirilmaydi».
Branch: `feature/fraction-percent` (`develop` 5dd44a0 dan). Xom natijalar: `logs/2026-12-26-fraction-percent/`.

## Muammo
Haqiqiy model (`gemma4:e4b`, 2026-12-26 after-run fevd2) FEVD ulushini (kasr, 0 dan 1 gacha) foiz belgisi bilan
yozgan: «… 10-yilda esa **0.006917%** ulushi investitsiya zarbasidan tushuntiriladi». Jadvalda ulush 0.006917,
ya’ni **0.69%**: matn uni 100 marta kichik ko‘rsatgan. Raqam tekshiruvi buni o‘tkazib yuborgan, chunki 0.006917
natijada bor.

## O‘zgarishlar (`services/api/app/analysis/`)
- `numbers.fractions_as_percent`: «%» yoki «foiz» bilan yozilgan raqamni quyidagi shartlarda belgilaydi:
  - raqam 0 dan katta va 1 dan oshmaydi;
  - u ko‘rsatilgan yaxlitlashda natijaning biror *kasr* qiymatiga teng (FEVD `share`, `share_first`, `share_last`;
    `r_squared`, `adj_r_squared`, `r2_*`);
  - u natijaning boshqa birorta qiymatiga teng emas: na o‘zi, na ×100 ko‘rinishi. Masalan, foizda o‘lchangan
    o‘zgaruvchi koeffitsiyenti yoki boshqa ulushning to‘g‘ri foizi bo‘lsa, gap tekshirilmaydi. Savol va
    yorliqlardagi raqamlar ham shunday hisoblanadi;
  - kamida 2 ta qiymatli raqam («0.8%» tekshirilmaydi);
  - an’anaviy daraja emas («0.1%», «1%», «5%», «10%»; «0.10%» ham).
- `claims.check_claims`: topilma «kasr (ulush) foiz belgisi bilan yozilgan». U yoziladigan foizni ham beradi
  (««0.006917%» o‘rniga «0.6917%» yoki «0.00691662 ulush» deb yozing»), shuning uchun bitta avtomatik qayta
  yozish aniq ko‘rsatma oladi.
- `assistant.RULE_FEVD` (faqat FEVD natijasida): «`share` — 0 dan 1 gacha kasr: foiz deb yozsangiz, 100 ga
  ko‘paytiring», noto‘g‘ri va to‘g‘ri misol bilan.

## Avtomatik testlar (LLMsiz)
`tests/unit/test_analysis_fraction_percent.py` — 18 ta test. FEVD natijasi statsmodels macrodata da haqiqiy
run rejasi bilan hisoblanadi; R² holatlari qo‘lda tuzilgan natija bilan sinaladi. Tekshiriladi:
- haqiqiy model matni belgilanadi, to‘g‘ri gap iqtibos qilinadi va to‘g‘ri foiz beriladi;
- to‘g‘ri foiz, kasrning o‘zi, 0.0%, an’anaviy darajalar va bitta qiymatli raqam belgilanmaydi;
- noaniq holatlar ham belgilanmaydi: raqam natijada boshqa ma’noda bor yoki savolda yozilgan;
- «foiz» so‘zi «%» bilan teng hisoblanadi.

Mutatsiya tekshiruvi: noaniqlik sharti o‘chirilsa 2 ta test, daraja sharti o‘chirilsa 1 ta test yiqiladi.
To‘liq backend to‘plami: 1299 passed.

## Haqiqiy model bilan
**1. Saqlangan matnlarda qayta tekshirish** (`recheck-saved-texts.txt`):
- 2026-12-25/26 loglaridagi 35 ta matn va shu probaning 7 ta matni — jami 42 ta.
- Topilma faqat after-fevd2 da: birinchi va yakuniy matnda (yakuniy matn — rad etilgan qayta yozishdan keyingi
  matn). Bu aynan ma’lum bo‘lgan bitta xato.
- Boshqa 40 ta matnda belgi yo‘q. Ular orasida «16.74%», «7.38%», «100 foizini» kabi to‘g‘ri ×100 foizlar bor.

**2. Yangi proba** (`probe.log`, `frac-*.json`):
- Shu branch kodi, `gemma4:e4b`, CPU; FEVD bo‘yicha 2 ta savol × 2 marta; jami 4 ta run.

| Run | Vaqt | Qayta yozish | Kasr foiz deb yozilganmi | Yakuniy tekshiruv |
|---|---|---|---|---|
| frac-a fevd1 | 166.8 s | yo‘q | yo‘q (foiz yozilmagan) | ziddiyat 0, tasdiqlanmagan raqam yo‘q |
| frac-a fevd2 | 511.0 s | 1, olinmadi | yo‘q (foiz yozilmagan) | **1 ziddiyat qoldi**: «YaIM zarbasi investitsiyaga … 0.851911» — boshqa juftlik ulushi (mavjud FEVD tekshiruvi topdi, qayta yozish tuzatmadi) |
| frac-b fevd1 | 180.3 s | 1, olindi | yo‘q | ziddiyat 0 (birinchi matndagi 2 ta davr xatosi tuzatildi) |
| frac-b fevd2 | 171.4 s | 1, olindi | yo‘q: foizlar ×100 bilan («7.38%», «16.59%») | ziddiyat 0, tasdiqlanmagan raqam yo‘q |

- 4 ta yangi matnning birortasida kasr foiz deb yozilmagan. Yangi qoida va prompt misoli natijaga ta’sir
  qildimi, 4 ta run bilan aytib bo‘lmaydi: oldin ham bu xato saqlangan 35 ta matndan faqat 1 tasida chiqqan.
- Prompt misolidagi raqamlar (0.006917, 0.69%) hech bir yangi matnga ko‘chmagan.

## Topilgan, lekin bu PR da tuzatilmagan
**frac-b fevd2 yakuniy matni** (Cholesky tartibi: ln_investitsiya → ln_yaim):
> «2-yilda investitsiya zarbasi YaIM prognoz xatosi dispersiyasining 7.38% ulushini tashkil etadi, YaIM
> zarbasi esa 20.89% ulushini tashkil etadi.»

- Jadvalda 7.38% — YaIM zarbasining *investitsiya*dagi ulushi. Investitsiya zarbasining YaIM dagi ulushi esa
  79.1%. 5- va 10-yil gaplarida ham xuddi shunday (16.59%, 16.74%).
- Mavjud FEVD juftlik tekshiruvi bu gaplarni o‘tkazib yubordi, chunki bitta gapda ikkita zarba bor. Ular
  noto‘g‘ri belgidan qochish uchun ataylab tekshirilmaydi (`2026-12-26-claims-new-tools.md`, «FEVD qator/zarbani
  aniqlash ehtiyotkor»).
- Gaplar alohida yozilsa, uchala foiz ham «ulush boshqa zarba va qator juftligiga tegishli» deb belgilanadi
  (lokal tekshirildi).
- Bu — juftlik tekshiruvining cheklovi, bu PR doirasidan tashqarida. **Keyin tuzatildi:**
  [`2026-12-26-fevd-two-shocks.md`](2026-12-26-fevd-two-shocks.md).

## Qolgan cheklovlar
- Faqat FEVD ulushlari va R² «kasr» deb olinadi. Boshqa 0–1 qiymatlar tekshirilmaydi: p-qiymat (masalan
  «0.03%»), korrelyatsiya, ehtimollik.
- Bitta qiymatli raqam («0.7%») va an’anaviy darajaga teng raqam («0.10%») ataylab tekshirilmaydi.
- Raqam natijada boshqa ma’noda ham bo‘lsa, gap tekshirilmaydi: noto‘g‘ri belgidan ko‘ra o‘tkazib yuborish
  afzal ko‘rilgan.
