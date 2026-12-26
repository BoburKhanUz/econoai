# Farqlar farqi (difference-in-differences, DiD)

Vosita `did` «Ma’lumot tahlili» sahifasida (B yo‘nalishi — iqtisodiy muammo tahlili) siyosat, islohot yoki
dastur ta’sirini baholaydi. U siyosat qo‘llangan guruhni (**tajriba guruhi**) qo‘llanmagan guruh (**nazorat
guruhi**) bilan siyosatdan **oldin** va **keyin** solishtiradi. Barcha raqamlar **statsmodels** hisobidan
olinadi. AI faqat vositani tanlaydi va natijani sharhlaydi; sharhdagi raqamlar va farqlar farqi
koeffitsiyentining 5% darajadagi ahamiyati haqidagi gaplar dastur tomonidan hisob bilan solishtiriladi.

## Qanday ma’lumot kerak

Panel ma’lumot (masalan, hudud × yil) yoki takroriy kesim ma’lumoti:

| Ustun | Ma’nosi |
|---|---|
| natija (`y`) | ta’siri o‘rganilayotgan ko‘rsatkich, masalan, bandlik yoki investitsiya |
| tajriba guruhi belgisi (`treated`) | 1 — siyosat qo‘llangan obyekt (hudud, firma), 0 — nazorat guruhi; obyekt uchun doimiy |
| keyingi davr belgisi (`post`) **yoki** siyosat boshlangan davr (`treatment_start`) | 1 — siyosatdan keyingi davr; yoki boshlanish yili, masalan 2017 (u holda vaqt ustuni kerak va `yil ≥ 2017` keyingi davr hisoblanadi) |
| vaqt (`time`), ixtiyoriy | yil; davrlar bo‘yicha o‘rtachalar, parallel trendlar tekshiruvi va vaqt effektlari uchun |
| obyekt (`entity`), ixtiyoriy, lekin panel ma’lumotda zarur | standart xatolar shu ustun bo‘yicha klasterlanadi |
| nazorat o‘zgaruvchilari (`controls`), ixtiyoriy | 10 tagacha sonli ustun |

## Qo‘lda ishga tushirish

1. Ma’lumot to‘plamini oching, «Vositani qo‘lda ishga tushirish» bo‘limida **Farqlar farqi** vositasini tanlang.
2. Natija ko‘rsatkichi, tajriba guruhi belgisi, vaqt ustuni va **siyosatdan keyingi davr**ni belgilang:
   0/1 ustun bo‘yicha yoki boshlanish davri bo‘yicha.
3. **Obyekt** ustunini tanlang (standart xatolar shu bo‘yicha klasterlanadi).
4. Ixtiyoriy: nazorat o‘zgaruvchilari va **Obyekt va vaqt fixed effects**.

AI yordamchida savol yozish kifoya, masalan: «2017 yildagi islohot tajriba hududlarida bandlikka qanday ta’sir
qildi?». Panel ma’lumotda AI rejasida obyekt yoki vaqt ustuni bo‘sh bo‘lsa, dastur ularni o‘zi qo‘yadi va
«reja tuzatildi» belgisida yozadi (D5 qoidasi). Dizayn xatosi (davr belgisi yo‘q, ikkalasi birga berilgan,
fixed effects uchun obyekt/vaqt yo‘q) AI rejasini tekshirishda aniqlanadi va AI ga tuzatish uchun qaytariladi.

## Natija

- **Koeffitsientlar** jadvali. Asosiy qator — `farqlar_farqi` (= tajriba guruhi × keyingi davr, ta’rifi
  natija izohida va «Farqlar farqi o‘zgaruvchisi» maydonida). Uning koeffitsienti δ — farqlar farqi bahosi:
  siyosatdan keyin tajriba guruhida natija nazorat guruhiga nisbatan qancha o‘zgargani. Standart xato, t, p va
  95% ishonch oralig‘i bilan. Qisqacha maydonlarda δ, uning standart xatosi, p-qiymati, ishonch oralig‘i,
  kuzatuvlar va klasterlar soni.
- **2×2 o‘rtachalar** jadvali: har bir guruhning siyosatdan oldingi va keyingi o‘rtachasi, o‘zgarishi va
  ularning farqi. Nazorat o‘zgaruvchilari va fixed effects bo‘lmaganda bu jadvaldagi «farqlar farqi» δ ga aynan
  teng.
- **Davrlar bo‘yicha o‘rtachalar** (vaqt ustuni berilsa): har bir yil uchun ikki guruh o‘rtachasi va farqi,
  bosqich (oldin/keyin), grafik (siyosat boshlangan davr chiziq bilan belgilangan).
- **Parallel trendlar tekshiruvi** (kamida 2 ta oldingi davr bo‘lsa): siyosatdan oldingi davrlarda tajriba
  guruhining nazorat guruhiga nisbatan qo‘shimcha chiziqli trendi (y ~ guruh + davr effektlari +
  guruh × vaqt, faqat oldingi davrlar). H0: oldingi davrlarda trendlar bir xil.

## Dastur qanday hisoblaydi (hujjatlashtirilgan qarorlar, ADR-023)

- **Model.** Sukut bo‘yicha klassik 2×2 regressiya: y = a + b·treated + c·post + δ·(treated × post)
  [+ nazorat o‘zgaruvchilari], OLS. **Fixed effects** belgilansa — ikki yo‘nalishli fixed effects (TWFE):
  y = α_obyekt + λ_davr + δ·D [+ nazorat], obyekt va davr dummy o‘zgaruvchilari bilan; guruh va davr belgilari
  fixed effects ga singib ketadi (agar obyekt yoki davr ichida o‘zgarmasa) va jadvalda ko‘rsatilmaydi,
  konstanta ham ko‘rsatilmaydi.
- **Standart xatolar.** Obyekt ustuni berilsa — obyektlar bo‘yicha klasterlangan (CR1: G/(G−1)·(N−1)/(N−K),
  K — barcha regressorlar, dummy lar ham; t taqsimoti G − 1 erkinlik darajasi bilan). Bu Stata
  `regress …, vce(cluster obyekt)` bilan bir xil. Obyekt berilmasa — faqat geteroskedastiklikka chidamli (HC1),
  bu holda natijada ogohlantirish bor: panel ma’lumotda klasterlanmagan xatolar p-qiymatni haddan tashqari
  kichik ko‘rsatadi (Bertrand, Duflo va Mullainathan, 2004).
- **Dizayn tekshiruvi.** Nazorat guruhi yo‘q, tajriba guruhi yo‘q, oldingi yoki keyingi davr yo‘q, yoki 2×2
  kataklardan biri bo‘sh bo‘lsa — hisob bajarilmaydi va sababi o‘zbek tilida yoziladi. Guruh/davr belgisi 0 va
  1 dan boshqa qiymatli bo‘lsa ham rad etiladi. Nazorat o‘zgaruvchisi guruh yoki davr belgisini takrorlasa
  (chiziqli bog‘liq) — rad etiladi.
- **Ogohlantirishlar.** Klasterlar kam (jami < 20 yoki tajriba guruhida < 5); guruh belgisi obyekt ichida
  o‘zgaradi (ehtimol bu ustun allaqachon treated × post); tajriba guruhidagi obyektlarda siyosat turli
  davrlarda boshlangan (bosqichma-bosqich joriy etish) — bunda TWFE bahosi noto‘g‘ri bo‘lishi mumkin
  (Goodman-Bacon, 2021); parallel trendlar tekshiruvida H0 rad etilgan.

## Cheklovlar (bilib qo‘ying)

- **Parallel trendlar farazini isbotlab bo‘lmaydi.** δ ni sababiy ta’sir deb talqin qilish shu farazga
  tayanadi: siyosat bo‘lmaganda ikki guruh natijasi bir xil sur’atda o‘zgargan bo‘lardi. Tekshiruvda H0 rad
  etilmasligi farazni tasdiqlamaydi (oldingi davrlar kam bo‘lsa testning kuchi past).
- **Bosqichma-bosqich joriy etish** (staggered adoption) uchun Callaway–Sant’Anna kabi zamonaviy baholovchilar,
  event-study (har bir davr uchun alohida effekt) va sintetik nazorat **yo‘q** — dastur faqat ogohlantiradi.
- Obyekt sonlari ko‘p bo‘lsa (yuzlab) fixed effects dummy lari bilan hisob sekinlashadi; MVP ma’lumotlari
  (hududlar, 10–30 yil) uchun bu muammo emas.
- **AI sharhi tekshiruvi.** Raqamlar barcha jadvallar bilan solishtiriladi. Quyidagi gaplar natija bilan
  solishtiriladi; xato topilsa, AI ga matnni bir marta avtomatik qayta yozdiradi:
  - δ (`farqlar_farqi`; matnda «farqlar farqi», «δ», «ATT», «siyosat/islohot ta’siri») va nazorat
    o‘zgaruvchilari koeffitsiyentining 5% darajadagi ahamiyati;
  - δ ning yo‘nalishi: «… nazorat guruhiga nisbatan oshgan/kamaygan», «δ musbat/manfiy»;
  - ahamiyatsiz δ uchun cheklovsiz «oshgan» deyish, ahamiyatli δ uchun «ta’sir aniqlanmadi» deyish;
  - «ishonch oralig‘i nolni o‘z ichiga oladi / olmaydi»;
  - parallel trendlar testining H0 xulosasi. Test H0 ni rad etgan bo‘lsa, cheklovsiz «parallel trendlar sharti
    bajarilgan» yoki «farqli trend aniqlanmadi» deyish ham xato hisoblanadi.

  Guruh ustuni oddiy so‘z bo‘lsa (masalan `tajriba`), uning koeffitsiyenti faqat «tajriba koeffitsiyenti …»
  deb atalganda tekshiriladi: «tajriba guruhida …» gapi guruh haqida, koeffitsiyent haqida emas. Bir guruhning
  xom o‘zgarishi («tajriba guruhida bandlik oshgan») va shartli gaplar tekshirilmaydi.

## Tekshiruv (golden testlar)

`tests/unit/test_analysis_golden.py` (CI dagi «Econometrics golden tests» bosqichi). Litsenziyasi aniq bo‘lgan
ochiq DiD ma’lumoti (masalan, Card–Krueger) ishlatilmadi — uning litsenziyasini aniqlay olmadik. O‘rniga
ma’lum effektli simulyatsiya qilingan panel (faqat testlarda):

- shovqinsiz panel y = α_obyekt + λ_davr + 0.8·z + 1.5·D: TWFE bahosi aynan 1.5; 2×2 o‘rtachalar farqlar
  farqi ham aynan 1.5;
- shovqinli panel: δ, standart xato, p-qiymat va ishonch oralig‘i numpy da yozilgan OLS (o‘zaro ta’sir
  o‘zgaruvchisi bilan) va CR1 klaster «sendvich» formulasi bilan mos (nisbiy farq 1e-9), haqiqiy effekt 1.5
  ishonch oralig‘ida — fixed effects bilan ham, ularsiz ham.

## Adabiyotlar

- Bertrand, M., Duflo, E., & Mullainathan, S. (2004). How much should we trust differences-in-differences
  estimates? *The Quarterly Journal of Economics*, 119(1), 249–275. https://doi.org/10.1162/003355304772839588
- Goodman-Bacon, A. (2021). Difference-in-differences with variation in treatment timing. *Journal of
  Econometrics*, 225(2), 254–277. https://doi.org/10.1016/j.jeconom.2021.03.014
- Callaway, B., & Sant’Anna, P. H. C. (2021). Difference-in-differences with multiple time periods. *Journal of
  Econometrics*, 225(2), 200–230. https://doi.org/10.1016/j.jeconom.2020.12.001
- Seabold, S., & Perktold, J. (2010). Statsmodels: Econometric and statistical modeling with Python.
  *Proceedings of the 9th Python in Science Conference*, 92–96. https://doi.org/10.25080/majora-92bf1922-011
