# VAR, impuls javoblari (IRF), dispersiya dekompozitsiyasi (FEVD) va kointegratsiya testlari (Johansen, Engle–Granger)

Bu beshta vosita «Ma’lumot tahlili» sahifasida (B yo‘nalishi — iqtisodiy muammo tahlili) bir nechta vaqt
qatorining o‘zaro dinamikasini o‘rganadi. Barcha raqamlar **statsmodels** hisobidan olinadi. AI faqat vositani
tanlaydi va natijani sharhlaydi. Sharhdagi raqamlar va xulosalar (barqarorlik, kointegratsiya bor/yo‘q)
dastur tomonidan hisob bilan solishtiriladi.

| Vosita | Nima beradi | Qachon |
|---|---|---|
| **VAR modeli** (`var`) | lag tanlash jadvali (AIC, BIC, HQIC), har bir tenglama koeffitsientlari (std. xato, t, p), barqarorlik (xarakteristik ildizlar), har bir qatorning ADF testi | 2–6 ta ko‘rsatkich bir-biriga o‘tgan qiymatlari orqali qanday bog‘langanini ko‘rish |
| **Impuls javoblari** (`irf`) | ortogonallashtirilgan impuls javoblari, 95% ishonch oralig‘i, qisqacha jadval (darhol javob, eng katta javob va uning davri, ahamiyatli davrlar), grafik | bitta ko‘rsatkichdagi kutilmagan o‘zgarish (zarba) boshqalariga necha davr va qanday ta’sir qilishini ko‘rish |
| **Dispersiya dekompozitsiyasi** (`fevd`) | har bir qator prognoz xatosi dispersiyasining har bir zarbaga to‘g‘ri keladigan ulushi (0–1) 1…h davr uchun, qisqacha jadval (1-davr va oxirgi davr ulushi), grafik | qaysi ko‘rsatkichdagi zarbalar boshqasining o‘zgarishini qisqa va uzoq muddatda ko‘proq tushuntiradi |
| **Johansen testi** (`cointegration`) | trace va maksimal xos qiymat testlari, 10/5/1% kritik qiymatlar, kointegratsiya rangi, normallashtirilgan kointegratsiya vektori, ADF jadvali | nostatsionar (odatda I(1)) qatorlar orasida uzoq muddatli muvozanat munosabati bormi |
| **Engle–Granger testi** (`engle_granger`) | aynan 2 ta qator uchun ikki bosqichli test: kointegratsiya regressiyasi koeffitsientlari, qoldiqlar ADF statistikasi, MacKinnon p-qiymati va 1/5/10% kritik qiymatlar — ikkala yo‘nalishda (y ~ x va x ~ y), ADF jadvali | ikki ko‘rsatkich orasida uzoq muddatli munosabatni sodda, tushunarli usulda tekshirish (Johansen bilan solishtirish uchun ham) |

## Qo‘lda ishga tushirish

1. Ma’lumot to‘plamini oching, «Vositani qo‘lda ishga tushirish» bo‘limida vositani tanlang.
2. **Qatorlar (2–6 ta)** — ko‘rsatkichlarni belgilang. Belgilash tartibi muhim: IRF va FEVD da u Cholesky
   tartibi (pastga qarang). Engle–Granger uchun esa **bog‘liq qator (y)** va **ikkinchi qator (x)** tanlanadi.
3. **Vaqt ustuni** (yil) — qatorlar shu ustun bo‘yicha tartiblanadi. Har bir davrda bitta qiymat bo‘lishi
   kerak; panel ma’lumot (bir yil bir necha marta) xato beradi — avval bitta hududni ajrating.
4. **Lag soni** — bo‘sh qoldirilsa mezon (AIC yoki BIC) tanlaydi. **Sinaladigan eng ko‘p lag** bo‘sh bo‘lsa,
   tanlanma hajmidan aniqlanadi (pastga qarang).
5. **Birinchi farqlar bilan hisoblash** — qatorlar nostatsionar bo‘lsa (ADF jadvaliga qarang).
6. IRF uchun: **gorizont** (1–40 davr), ixtiyoriy ravishda bitta **zarba** va bitta **javob** qatori.
   FEVD uchun: **gorizont** (1–40 prognoz davri).
7. Johansen uchun: **deterministik qism** (konstanta yoki deterministik qismsiz) va darajadagi VAR lag soni.
8. Engle–Granger uchun: **kointegratsiya regressiyasi** (konstanta yoki konstanta va chiziqli trend) va
   qoldiqlar ADF testining lag soni (bo‘sh — AIC).

AI yordamchida savol yozish kifoya, masalan: «Investitsiyadagi zarba YHM ga qanday ta’sir qiladi?» (IRF),
«YHM o‘zgarishining qancha qismi investitsiya zarbalari bilan tushuntiriladi?» (FEVD),
«YHM va investitsiya o‘rtasida uzoq muddatli bog‘liqlik bormi?» (Johansen yoki Engle–Granger).

## Dastur qanday tanlaydi (hujjatlashtirilgan qarorlar)

- **Konstanta.** VAR har doim konstanta bilan baholanadi (OLS, har bir tenglama alohida).
- **Lag tanlash.** AIC (sukut bo‘yicha) yoki BIC 0…p_max oralig‘ida, umumiy tanlanmada (barcha laglar uchun
  bir xil kuzatuvlar) solishtiriladi. Tanlangan model so‘ng barcha kuzatuvlar bilan baholanadi. Mezon 0 lagni
  tanlasa, kamida 1 lag olinadi va bu izohda yoziladi.
- **p_max chegarasi** (qisqa qatorda ortiqcha lag bo‘lmasligi uchun): eng kichigi — 12; ADF dagi chegara
  min(12·(n/100)^¼, (n−1)/4); har bir tenglamada kamida 10 ta qoldiq erkinlik darajasi; har bir koeffitsientga
  kamida 3 kuzatuv. Masalan, 2 ta qator bilan VAR uchun kamida 14 kuzatuv kerak; 16 yillik qatorda (15 ta farq)
  faqat 1 lag mumkin.
- **Nostatsionar qatorlar (D4 qoidasi, Granger testidagi kabi).** Har bir natijada qatorlarning ADF jadvali bor.
  Qo‘lda hisoblashda dastur faqat ogohlantiradi. AI rejasida esa darajada nostatsionar qator bo‘lsa, VAR/IRF
  avtomatik ravishda **birinchi farqlar** bilan hisoblanadi va bu «reja tuzatildi» belgisida yoziladi (farqlar
  juda qisqa bo‘lsa, reja o‘zgartirilmaydi). Farqlardagi VAR uzoq muddatli bog‘liqlikni hisobga olmaydi —
  buning uchun Johansen testi bor. Xatoni tuzatish modeli (VECM) bu versiyada **yo‘q**.
- **Barqarorlik.** Kompanion matritsaning xos qiymatlari (xarakteristik ildizlar) modul bo‘yicha 1 dan kichik
  bo‘lsa, VAR barqaror. Barqaror bo‘lmasa, natijada «VAR barqaror emas» izohi chiqadi: impuls javoblari va
  prognozlarga ishonmang.
- **IRF.** Zarba — qator qoldig‘ining bitta standart og‘ishi, javob shu qator birligida. Javoblar qoldiqlar
  kovariatsiyasining Cholesky dekompozitsiyasi bilan ortogonallashtiriladi: **natija ustunlar tartibiga
  bog‘liq**. Birinchi qatordagi zarba boshqalarga shu davrning o‘zida ta’sir qila oladi, oxirgi qatordagisi esa
  faqat keyingi davrlardan. Ishonch oralig‘i asimptotik (delta usuli, statsmodels), 95%. «Ahamiyatli davrlar» —
  oraliq 0 ni o‘z ichiga olmagan davrlar. Farqlardagi VAR da javoblar farqlar uchun (darajadagi jamlangan ta’sir
  emas).
- **Johansen.** Trace testi H0: rang ≤ r; maksimal xos qiymat testi H0: rang = r (muqobil r + 1). Testlar
  r = 0 dan boshlab ketma-ket o‘qiladi, 5% darajada; rang — birinchi rad etilmagan H0. Kritik qiymatlar —
  MacKinnon, Haug va Michelis (1999) jadvali. Deterministik qism:
  - **konstanta** (sukut bo‘yicha) — cheklanmagan konstanta: darajalarda chiziqli trend bo‘lishi mumkin,
    kointegratsiya munosabatida trend yo‘q (makroiqtisodiy qatorlar uchun odatiy tanlov);
  - **deterministik qismsiz** — qatorlar o‘rtachasi nolga yaqin bo‘lgandagina.
  Lag soni darajadagi VAR uchun AIC bilan tanlanadi; VECM da undan 1 ta kam farq lagi bo‘ladi. Test **kamida 2
  lag** (bitta farq lagi) bilan hisoblanadi.
  Rang qatorlar soniga teng chiqsa, bu kointegratsiya emas — qatorlar darajada statsionar ko‘rinadi.
  Rang 1 yoki undan ko‘p bo‘lsa, kointegratsiya vektori birinchi ustun koeffitsienti 1 ga teng qilib ko‘rsatiladi
  (standart xatosiz).
- **FEVD.** IRF bilan bir xil VAR va bir xil **Cholesky tartibi** (belgilangan ustunlar tartibi; natija
  izohida aniq yoziladi). h-davr ulushi = Σ_{i<h} θ_i[k, j]² / Σ_j Σ_{i<h} θ_i[k, j]², bu yerda θ_i —
  ortogonallashtirilgan impuls javoblari (Lütkepohl, 2005). 1-davr — zarba davri (IRF ning 0-qadami): tartibda
  birinchi turgan qatorning 1-davrdagi prognoz xatosi to‘liq o‘z zarbasiga to‘g‘ri keladi. Har bir qator va davr
  uchun ulushlar yig‘indisi 1. Ulushlar uchun ishonch oralig‘i hisoblanmaydi. AI rejasida FEVD ham VAR/IRF kabi
  D4 qoidasiga bo‘ysunadi (nostatsionar darajalar → birinchi farqlar).
- **Engle–Granger.** 1-bosqich: y = α + β·x (+ γ·trend) OLS bilan; 2-bosqich: qoldiqlarga deterministik
  qismsiz ADF testi (`statsmodels.tsa.stattools.coint`, Stata `egranger` bilan bir xil). H0: kointegratsiya yo‘q
  (qoldiqlarda birlik ildiz). Xulosa MacKinnon (1994) p-qiymati bo‘yicha (p < 0.05 → H0 rad etildi), yonida
  MacKinnon (2010) chekli tanlanma kritik qiymatlari; ikkalasi zid bo‘lsa «chegaraviy» izohi chiqadi. Oddiy
  ADF kritik qiymatlari bu yerda yaramaydi — qoldiqlar baholangan regressiyadan olingan. Test qaysi qator bog‘liq
  qilib olinishiga sezgir, shuning uchun ikkala yo‘nalish ham hisoblanadi; xulosalar farq qilsa izoh chiqadi.
  1-bosqich koeffitsientlari uzoq muddatli munosabat shaklini ko‘rsatadi; ularning standart xatolari va
  t-testlari noto‘g‘ri bo‘lgani uchun ko‘rsatilmaydi. Johansen kabi, darajadagi va 1-farqdagi ADF jadvali
  bor: darajada statsionar ko‘ringan qator yoki 1-farqda ham nostatsionar (I(2)?) qator uchun ogohlantirish
  chiqadi. Test hech qachon farqlanmaydi (darajalar testi). Kamida 20 kuzatuv kerak.

## Cheklovlar (bilib qo‘ying)

- **Qisqa qatorlar.** 30 kuzatuvdan kam bo‘lsa, natijada ogohlantirish bor. Johansen testi 2 ta qator uchun
  kamida 17 kuzatuv talab qiladi, shuning uchun 16 yillik namoyish ma’lumotida u «qator juda qisqa» deb rad
  etiladi. 50 kuzatuvdan kichik tanlanmada asimptotik kritik qiymatlar H0 ni ortiqcha rad etishga moyil.
- **Trend bilan Johansen varianti** (trend kointegratsiya munosabatida) taklif qilinmaydi: statsmodels dagi
  bu variant ma’lumotni trenddan tozalaydi va darslikdagi testdan farq qiladi (daniya ma’lumotida ~10%).
  Shuningdek, statsmodels testi farq lagisiz noto‘g‘ri regressor ishlatadi, shuning uchun kamida 1 ta farq lagi
  majburiy. Ikkalasi ham avtomatik testlarda aniqlangan (`tests/unit/test_analysis_golden.py`).
- **VECM / xatoni tuzatish modeli (ECM), strukturaviy VAR (SVAR), VAR ichidagi Granger testi** yo‘q.
  Ikki qator orasidagi Granger testi alohida vosita sifatida bor. Engle–Granger testi faqat 2 ta qator uchun
  (3 va undan ko‘p qator — Johansen).
- **AI sharhi tekshiruvi.** Raqamlar barcha jadvallar bilan solishtiriladi. Xulosalardan VAR barqarorligi
  (VAR va IRF natijasida) va Johansen bo‘yicha kointegratsiya bor/yo‘qligi tekshiriladi. Bundan tashqari dastur
  quyidagilarni belgilaydi (va bir marta avtomatik qayta yozdiradi): bir xil H0 uchun ham «rad etildi», ham
  «rad etilmadi» deyilishi (bitta gapda yoki bitta xatboshida); yillik ma’lumotda davrlarni «oy» yoki «chorak»
  deb atash (vaqt birligi vaqt ustunidan aniqlanadi va AI ga aytiladi); Johansen natijasida «darajada statsionar
  ko‘rinadi», I(2) yoki to‘liq rang ogohlantirishi bo‘la turib, ogohlantirishni cheklov sifatida aytmasdan «uzoq
  muddatli muvozanat (kointegratsiya) bor» deyish; natijada yo‘q testni (Breusch–Pagan, Jarque–Bera va h.k.)
  natija sifatida aytish. Yana quyidagilar ham belgilanadi:
  - **Engle–Granger:** kointegratsiya bor/yo‘q yoki «H0 rad etildi/etilmadi» deyish jadval qatoriga zid bo‘lsa.
    Qator gapdagi p-qiymat, yo‘nalish («y ~ x», «teskari yo‘nalish») yoki ikki yo‘nalish xulosasi bir xilligi
    bo‘yicha tanlanadi. Ikki yo‘nalish xulosasi har xil bo‘lib, gap qaysi yo‘nalish haqida ekani noma’lum bo‘lsa,
    gap tekshirilmaydi. Kointegratsiya regressiyasi koeffitsiyentlarini «ahamiyatli/ahamiyatsiz» deyish ham
    belgilanadi: ularning standart xatosi hisoblanmaydi.
  - **FEVD:** ulush noto‘g‘ri zarba/qator juftligiga yoki noto‘g‘ri davrga yozilgan bo‘lsa (masalan, 10-davr
    ulushi «birinchi yilda» deb). Gapda zarba («X zarbasi») va qator («Y o‘zgarishining», «Y prognoz xatosi»)
    aniq aytilgan bo‘lishi kerak. Ulushni «faqat qisman» yoki «katta qismi» deyish jadvalga zid bo‘lsa ham,
    aytilgan davrdagi «eng katta ulush» boshqa zarbaga tegishli bo‘lsa ham belgilanadi.
  - **VAR koeffitsienti:** tenglama («X uchun», «X tenglamasida» yoki «o‘zining»), qator va lag («(t-1)», «1
    yil oldingi») aniq bo‘lgan gapdagi 5% ahamiyat xulosasi.
  - **p-qiymat:** minus bilan yozilgan (masalan «-0.0095 darajasida ahamiyatli») yoki 1 dan katta p-qiymat.
  - **Kasr foiz deb yozilgan:** FEVD ulushi yoki R² (0 dan 1 gacha kasr) «%» yoki «foiz» bilan yozilgan bo‘lsa
    (masalan, ulush 0.006917 «0.006917% ulushi» deb — aslida 0.69%). Bir xil raqam natijada boshqa ma’noda ham
    bo‘lsa (foizda o‘lchangan o‘zgaruvchi, boshqa ulushning foizi) yoki savolda yozilgan bo‘lsa, gap
    tekshirilmaydi. Bitta qiymatli raqamlar («0.8%») va an’anaviy darajalar («1%», «0.1%») ham tekshirilmaydi.

  IRF qiymati, FEVD dagi barqarorlik gaplari va yuqoridagi shakllarga tushmaydigan gaplar avtomatik
  tekshirilmaydi, faqat raqamlarning o‘zi tekshiriladi. Ularni jadvaldan o‘zingiz solishtiring.
- AI uchun natijaning har bir jadvalidan faqat dastlabki 40 qator yuboriladi. Shuning uchun IRF va FEVD da avval
  qisqacha jadval beriladi. DOCX hisobotda jadvallarning dastlabki 60 qatori bo‘ladi (qolgani soni yoziladi).

## Tekshiruv (golden testlar)

`tests/unit/test_analysis_golden.py` (CI dagi «Econometrics golden tests» bosqichi):

- VAR(2): Δlog(realgdp, realcons, realinv), AQSh makro ma’lumotlari (statsmodels bilan birga keladi).
  Koeffitsientlar, standart xatolar, AIC/BIC/HQIC va ortogonallashtirilgan IRF R `vars` paketi natijasi bilan
  mos (nisbiy farq 1e-8 dan kichik).
- VAR(4) darajada: koeffitsientlar, ildizlar va lag tanlash (AIC 4, BIC 2) JMulTi natijasi bilan mos. Bu model
  barqaror emas (ildiz |z| = 0.9958): dastur shunday deb ko‘rsatadi.
- Johansen: daniya pul talabi ma’lumoti (Johansen va Juselius, 1990). Statistikalar mustaqil darslik formulasi
  (reduced-rank regression, numpy) bilan mos. Oxirgi gipotezaning kritik qiymatlari χ²(1) kvantillariga teng.
- FEVD: 1–6-davr ulushlari R `vars` ortogonallashtirilgan impuls javoblaridan qayta qurilgan ulushlar bilan,
  10-davrgacha esa numpy da mustaqil baholangan VAR(2) ning MA ko‘rinishidan hisoblangan ulushlar bilan mos
  (nisbiy farq 1e-7 dan kichik).
- Engle–Granger: statsmodels test to‘plamidagi simulyatsiya ma’lumotida (RandomState(123)) Stata `egranger`
  natijasi bilan mos — konstanta va konstanta + trend variantlari, 4 lag (statistika nisbiy farqi 1e-9 dan
  kichik, kritik qiymatlar 6e-7 aniqlikda; Stata 1% kritik qiymati faqat 4 xonagacha mos, 5e-4). Statistika
  qo‘lda (numpy: OLS qoldiqlari va konstantasiz ADF regressiyasi) ham qayta hisoblanadi.
- IRF ishonch oralig‘i uchun mustaqil e’lon qilingan qiymat topilmadi: u faqat statsmodels hisobi
  (sinalmagan — boshqa dastur bilan solishtirilmagan).

## Adabiyotlar

- Sims, C. A. (1980). Macroeconomics and reality. *Econometrica*, 48(1), 1–48.
  https://doi.org/10.2307/1912017
- Engle, R. F., & Granger, C. W. J. (1987). Co-integration and error correction: Representation, estimation,
  and testing. *Econometrica*, 55(2), 251–276. https://doi.org/10.2307/1913236
- Lütkepohl, H. (2005). *New introduction to multiple time series analysis*. Springer.
  https://doi.org/10.1007/978-3-540-27752-1
- Johansen, S. (1988). Statistical analysis of cointegration vectors. *Journal of Economic Dynamics and
  Control*, 12(2–3), 231–254. https://doi.org/10.1016/0165-1889(88)90041-3
- Seabold, S., & Perktold, J. (2010). Statsmodels: Econometric and statistical modeling with Python.
  *Proceedings of the 9th Python in Science Conference*, 92–96. https://doi.org/10.25080/majora-92bf1922-011
