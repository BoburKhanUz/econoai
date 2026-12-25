# VAR, impuls javoblari (IRF) va Johansen kointegratsiya testi

Bu uchta vosita «Ma’lumot tahlili» sahifasida (B yo‘nalishi — iqtisodiy muammo tahlili) bir nechta vaqt
qatorining o‘zaro dinamikasini o‘rganadi. Barcha raqamlar **statsmodels** hisobidan olinadi. AI faqat vositani
tanlaydi va natijani sharhlaydi. Sharhdagi raqamlar va xulosalar (barqarorlik, kointegratsiya bor/yo‘q)
dastur tomonidan hisob bilan solishtiriladi.

| Vosita | Nima beradi | Qachon |
|---|---|---|
| **VAR modeli** (`var`) | lag tanlash jadvali (AIC, BIC, HQIC), har bir tenglama koeffitsientlari (std. xato, t, p), barqarorlik (xarakteristik ildizlar), har bir qatorning ADF testi | 2–6 ta ko‘rsatkich bir-biriga o‘tgan qiymatlari orqali qanday bog‘langanini ko‘rish |
| **Impuls javoblari** (`irf`) | ortogonallashtirilgan impuls javoblari, 95% ishonch oralig‘i, qisqacha jadval (darhol javob, eng katta javob va uning davri, ahamiyatli davrlar), grafik | bitta ko‘rsatkichdagi kutilmagan o‘zgarish (zarba) boshqalariga necha davr va qanday ta’sir qilishini ko‘rish |
| **Johansen testi** (`cointegration`) | trace va maksimal xos qiymat testlari, 10/5/1% kritik qiymatlar, kointegratsiya rangi, normallashtirilgan kointegratsiya vektori, ADF jadvali | nostatsionar (odatda I(1)) qatorlar orasida uzoq muddatli muvozanat munosabati bormi |

## Qo‘lda ishga tushirish

1. Ma’lumot to‘plamini oching, «Vositani qo‘lda ishga tushirish» bo‘limida vositani tanlang.
2. **Qatorlar (2–6 ta)** — ko‘rsatkichlarni belgilang. Belgilash tartibi muhim: IRF da u Cholesky tartibi
   (pastga qarang).
3. **Vaqt ustuni** (yil) — qatorlar shu ustun bo‘yicha tartiblanadi. Har bir davrda bitta qiymat bo‘lishi
   kerak; panel ma’lumot (bir yil bir necha marta) xato beradi — avval bitta hududni ajrating.
4. **Lag soni** — bo‘sh qoldirilsa mezon (AIC yoki BIC) tanlaydi. **Sinaladigan eng ko‘p lag** bo‘sh bo‘lsa,
   tanlanma hajmidan aniqlanadi (pastga qarang).
5. **Birinchi farqlar bilan hisoblash** — qatorlar nostatsionar bo‘lsa (ADF jadvaliga qarang).
6. IRF uchun: **gorizont** (1–40 davr), ixtiyoriy ravishda bitta **zarba** va bitta **javob** qatori.
7. Johansen uchun: **deterministik qism** (konstanta yoki deterministik qismsiz) va darajadagi VAR lag soni.

AI yordamchida savol yozish kifoya, masalan: «Investitsiyadagi zarba YHM ga qanday ta’sir qiladi?» (IRF),
«YHM va investitsiya o‘rtasida uzoq muddatli bog‘liqlik bormi?» (Johansen).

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

## Cheklovlar (bilib qo‘ying)

- **Qisqa qatorlar.** 30 kuzatuvdan kam bo‘lsa, natijada ogohlantirish bor. Johansen testi 2 ta qator uchun
  kamida 17 kuzatuv talab qiladi, shuning uchun 16 yillik namoyish ma’lumotida u «qator juda qisqa» deb rad
  etiladi. 50 kuzatuvdan kichik tanlanmada asimptotik kritik qiymatlar H0 ni ortiqcha rad etishga moyil.
- **Trend bilan Johansen varianti** (trend kointegratsiya munosabatida) taklif qilinmaydi: statsmodels dagi
  bu variant ma’lumotni trenddan tozalaydi va darslikdagi testdan farq qiladi (daniya ma’lumotida ~10%).
  Shuningdek, statsmodels testi farq lagisiz noto‘g‘ri regressor ishlatadi, shuning uchun kamida 1 ta farq lagi
  majburiy. Ikkalasi ham avtomatik testlarda aniqlangan (`tests/unit/test_analysis_golden.py`).
- **VECM, strukturaviy VAR (SVAR), prognoz xatosi dekompozitsiyasi (FEVD), VAR ichidagi Granger testi** yo‘q.
  Ikki qator orasidagi Granger testi alohida vosita sifatida bor.
- **AI sharhi tekshiruvi.** Raqamlar barcha jadvallar bilan solishtiriladi. Xulosalardan VAR barqarorligi va
  kointegratsiya bor/yo‘qligi tekshiriladi. Bundan tashqari dastur quyidagilarni belgilaydi (va bir marta
  avtomatik qayta yozdiradi): bitta gapda bitta H0 uchun ham «rad etildi», ham «rad etilmadi» deyilishi;
  yillik ma’lumotda davrlarni «oy» yoki «chorak» deb atash (vaqt birligi vaqt ustunidan aniqlanadi va AI ga
  aytiladi); Johansen natijasida «darajada statsionar ko‘rinadi», I(2) yoki to‘liq rang ogohlantirishi bo‘la
  turib, ogohlantirishni cheklov sifatida aytmasdan «uzoq muddatli muvozanat (kointegratsiya) bor» deyish.
  Alohida VAR koeffitsientining ahamiyati yoki IRF qiymati haqidagi gaplar avtomatik tekshirilmaydi — ularni
  jadvaldan o‘zingiz solishtiring.
- AI uchun natijaning har bir jadvalidan faqat dastlabki 40 qator yuboriladi. Shuning uchun IRF da avval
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
- IRF ishonch oralig‘i uchun mustaqil e’lon qilingan qiymat topilmadi: u faqat statsmodels hisobi
  (sinalmagan — boshqa dastur bilan solishtirilmagan).

## Adabiyotlar

- Sims, C. A. (1980). Macroeconomics and reality. *Econometrica*, 48(1), 1–48.
  https://doi.org/10.2307/1912017
- Johansen, S. (1988). Statistical analysis of cointegration vectors. *Journal of Economic Dynamics and
  Control*, 12(2–3), 231–254. https://doi.org/10.1016/0165-1889(88)90041-3
- Seabold, S., & Perktold, J. (2010). Statsmodels: Econometric and statistical modeling with Python.
  *Proceedings of the 9th Python in Science Conference*, 92–96. https://doi.org/10.25080/majora-92bf1922-011
