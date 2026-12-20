# Ekonometrik vositalar: nima hisoblanadi va qanday diagnostika ko‘rsatiladi

Bu hujjat `services/api/app/analysis/` dagi vositalar **haqiqatda** nimani hisoblashini sanab beradi.
Bu yerda yozilmagan metod EconoAI da hisoblanmaydi. Barcha raqamlar statsmodels, linearmodels, scipy yoki
numpy hisobidan olinadi (CLAUDE.md, 10-qoida). AI faqat vositani tanlaydi va natijani sharhlaydi; sharhdagi
har bir raqam `app/analysis/numbers.py` bilan natijaga solishtiriladi.

Holat: 2026-12-20, `overnight/economic-ai` branch.

## 1. Vositalar va diagnostikalar jadvali

| Diagnostika | Vosita | Natijada qayerda | Usul |
|---|---|---|---|
| Model sifati: R², tuzatilgan R², F, AIC, BIC | `ols` | `summary` | statsmodels OLS |
| Geteroskedastiklik — Breusch–Pagan (Koenker, studentlashtirilgan) | `ols` | `diagnostics` jadvali; p < 0.05 bo‘lsa izoh | `het_breuschpagan(robust=True)` |
| Qoldiqlar normalligi — Jarque–Bera | `ols` | `diagnostics` jadvali; p < 0.05 bo‘lsa izoh | `jarque_bera` |
| Multikollinearlik — VIF | `ols` (regressor ≥ 2) | `vif` jadvali; VIF > 10 bo‘lsa izoh | `variance_inflation_factor` (model matritsasida) |
| Multikollinearlik — shart soni | `ols` (regressor ≥ 2) | `summary.condition_number`; > 30 bo‘lsa izoh | standartlashtirilgan regressorlar, `np.linalg.cond` |
| Avtokorrelyatsiya — Durbin–Watson | `ols` | `summary.durbin_watson`; 1.5–2.5 dan tashqarida izoh | statsmodels |
| Robust standart xatolar (HC1, HC3); p-qiymat va oraliq t(n−k) dan | `ols` | `cov_type`; izoh | statsmodels (`use_t=True`) |
| Klasterlangan standart xatolar (obyekt bo‘yicha) | `panel` | `cov_type`; izoh; obyektlar < 20 bo‘lsa ogohlantirish | linearmodels |
| FE va RE tanlovi — Hausman (klassik) | `panel` | `hausman` jadvali, `preferred_model`; cheklov izohi | `panel.hausman` |
| Obyekt effektlari — F (poolability) | `panel` (FE) | `f_pooled_stat`, `f_pooled_p` | linearmodels |
| Statsionarlik — ADF (daraja va 1-farq) | `unit_root`, `granger` | `adf` / `stationarity` jadvali | `adfuller` |
| Granger sababiyat (juft F testi) | `granger` | `granger`, `granger_reverse` | `grangercausalitytests` |
| Prognoz aniqligi — holdout MAE, RMSE, MAPE (%) | `forecast` | `holdout` jadvali (naive, ARIMA, ETS) | numpy |
| Prognoz qoldiqlari avtokorrelyatsiyasi — Ljung–Box | `forecast` | `diagnostics` jadvali; p < 0.05 bo‘lsa izoh | `acorr_ljungbox` |
| Ishonch oralig‘i | `forecast` | `forecast` jadvali (`lower`, `upper`) | statsmodels; naive uchun formula (3.3) |

`diagnostics` jadvalining ustunlari: `test`, `statistic`, `df`, `p_value`, `conclusion`. Test nomida H0 yozilgan,
xulosa esa «H0 rad etildi: …» yoki «H0 rad etilmadi: …» shaklida (α = 0.05). Shu sababli AI sharhi H0 ni natijadan
oladi (sharh qoidasi 9).

## 2. Hisoblanmaydi (katalogda «hozircha yo‘q» yoki umuman yo‘q)

- To‘liq VAR modeli, impuls-javob funksiyalari (IRF), dispersiya dekompozitsiyasi.
- Kointegratsiya (Engle–Granger, Johansen) va xatoni tuzatish modeli (ECM).
- KPSS, Phillips–Perron testlari.
- Farqlar farqi (DiD).
- White testi (to‘liq kvadratik shakl), Breusch–Godfrey testi, RESET testi.
- Panel uchun: Wooldridge avtokorrelyatsiya testi, Pesaran CD (kesimlararo bog‘liqlik), robust (Mundlak)
  Hausman, overall/between R².
- Prognoz uchun rolling-origin (kesishuvli) tekshiruv; mavsumiy modellar.

Bular backlogda (`docs/audit/overnight/economic-ai.md`, 7-bo‘lim).

## 3. Metodologik izohlar

### 3.1 OLS

- **Breusch–Pagan.** Qoldiq kvadratlari regressorlarga (konstanta bilan) regressiya qilinadi, LM = n·R²,
  χ²(k). Koenker varianti qoldiqlar normal bo‘lmaganda ham to‘g‘ri o‘lchamga ega. Test kovariatsiya turiga
  bog‘liq emas. Standart xatolar robust (HC1/HC3) bo‘lsa, izohda p-qiymatlar geteroskedastiklikka chidamli ekani
  aytiladi. Oddiy xatolarda esa robust variant tavsiya qilinadi.
- **Jarque–Bera.** JB = n/6·(S² + (K−3)²/4), χ²(2). Asimptotik test: kichik tanlamada kuchi past. Katta tanlamada
  normallikdan chetlanish OLS baholarini noto‘g‘ri qilmaydi.
- **VIF.** VIF_j = 1/(1−R²_j). 10 dan katta qiymat odatiy ogohlantirish chegarasi. Konstantali modelda bu
  regressorlar korrelyatsiya matritsasi teskarisining diagonali bilan teng (golden test).
- **Shart soni.** Regressorlar markazlashtiriladi va standartlashtiriladi (konstantasiz), so‘ng
  √(λmax/λmin). 30 dan katta qiymat kuchli multikollinearlik belgisi. Belsley–Kuh–Welsch ning markazlashtirilmagan
  varianti konstanta bilan bog‘liqlikni ham hisoblaydi: o‘rtachasi katta har qanday o‘zgaruvchini (masalan,
  logarifmlarni) «kollinear» deb ko‘rsatadi va VIF ga zid chiqadi. Demo ma’lumotda VIF ≈ 1.97 bo‘lganda u 102
  ko‘rsatdi. Shu sababli standartlashtirilgan variant tanlandi.
- **Robust xatolar** (HC1/HC3) bilan p-qiymat va 95% oraliq t(n−k) taqsimotidan olinadi (Stata
  `regress, vce(robust)` va R `coeftest` kabi). statsmodels sukuti normal taqsimot — qisqa qatorda p-qiymatni
  kichraytiradi.
- **Durbin–Watson** qatorlar fayldagi tartibda hisoblanadi. Faqat vaqt bo‘yicha tartiblangan ma’lumotda ma’noli.

### 3.2 Panel

- Standart xatolar sukut bo‘yicha obyektlar bo‘yicha klasterlanadi. Ular geteroskedastiklik va obyekt ichidagi
  avtokorrelyatsiyaga chidamli. linearmodels sukuti ishlatiladi: G/(G−1) kichik klaster tuzatishisiz va normal
  taqsimot bilan (Stata t(G−1) va tuzatish ishlatadi — farq ~3–5% SE; backlog B-14). Shuning uchun panelda alohida geteroskedastiklik testi qo‘shilmadi.
- Obyektlar 20 tadan kam bo‘lsa, klasterlangan xatolar taxminiy (Cameron & Miller, 2015). Natijada bu haqda
  izoh chiqadi. SIAT demo ma’lumotida 14 hudud bor.
- **Hausman** klassik shaklda, oddiy kovariatsiyalar bilan hisoblanadi. Grunfeld ma’lumotida (10 firma)
  dastur χ²(2) = 2.330, p = 0.3119 beradi. Bu Baltagi kitobidagi qiymat bilan bir xil (5-nashr, 2013,
  4.3.1-bo‘lim, 1-misol: m1 = 2.33; R `plm::phtest` ham shu qiymatni beradi). p = 0.3119 — χ²(2) taqsimotida
  2.33 dan katta qiymat ehtimoli (golden test).
  Geteroskedastiklik yoki obyekt ichidagi avtokorrelyatsiya bo‘lsa, klassik test xulosasi taxminiy. Natijada bu
  ochiq yoziladi.
- Obyekt ichida vaqt bo‘yicha o‘zgarmaydigan regressor (masalan, hudud maydoni) FE modelida baholanmaydi.
  Dastur o‘zbekcha xato qaytaradi (ilgari ichki 500 xato edi).

### 3.3 Prognoz

- Modellar oxirgi `min(horizon, n/5)` kuzatuvda (holdout) naive bilan solishtiriladi. Har biri uchun MAE, RMSE va
  MAPE (%) hisoblanadi. Holdoutda 0 qiymat bo‘lsa, MAPE aniqlanmaydi (`null`) va izoh chiqadi. `auto` rejimida
  ARIMA va ETS orasidan MAE bo‘yicha eng yaxshisi tanlanadi.
- **Naive ishonch oralig‘i:** ŷ_{T+h} = y_T, σ̂ = √(Σe_t²/(T−1)), bunda e_t = y_t − y_{t−1}. Oraliq
  y_T ± z·σ̂·√h (FPP3, 5.5-bo‘lim). Bu tasodifiy yurish (ARIMA(0,1,0), driftsiz) ning ML oralig‘i bilan aynan teng
  (golden test). Avval σ̂ o‘rtachasi ayirilgan farqlardan (`np.std`) olinardi. Trendli qatorda bu oraliqni
  toraytirardi: testdagi qatorda σ̂ 12% dan ko‘proq kichik chiqardi.
- **Ljung–Box** yakuniy model qoldiqlarida hisoblanadi: lag = min(10, n/5), kamida ARMA parametrlari + 1;
  df = lag − (p + q). ARIMA qoldiqlarining diffuz boshlang‘ich qismi (`loglikelihood_burn`) tashlanadi.
  p < 0.05 bo‘lsa, model dinamikani to‘liq qamramagani va ishonch oralig‘i ishonchsiz bo‘lishi mumkinligi yoziladi.
- Cheklov: ARIMA tartibi AIC bo‘yicha tanlanadi, d ∈ {0, 1} ham shu AIC bilan. Turli d dagi AIC ni solishtirish
  metodik jihatdan zaif (Hyndman & Khandakar d ni birlik ildiz testi bilan tanlaydi). Holdout solishtiruvi buni
  qisman yumshatadi. Backlogga yozildi.

### 3.4 Ma’lumot sifati (barcha vositalar)

- Bo‘sh qiymatli qatorlar to‘liq tashlanadi (listwise) va soni `dropped_rows` da ko‘rsatiladi. Vaqt qatori
  vositalarida faqat bosh va oxiridagi bo‘shliqlar tashlanadi, o‘rtadagi bo‘shliq xato beradi.
- Raqamli bo‘lmagan ustun, cheksiz qiymat (inf), o‘zgarmas y yoki o‘zgarmas x (konstanta bilan), to‘liq
  kollinearlik va kuzatuvlar yetishmasligi uchun o‘zbekcha xato qaytariladi. Ma’lumot jimgina o‘zgartirilmaydi.

## 4. Adabiyot (DOI lar Crossref’da tekshirilgan, 2026-12-20)

- Breusch, T. S., & Pagan, A. R. (1979). A simple test for heteroscedasticity and random coefficient variation.
  *Econometrica*, 47(5), 1287–1294. https://doi.org/10.2307/1911963
- Koenker, R. (1981). A note on studentizing a test for heteroscedasticity. *Journal of Econometrics*, 17(1),
  107–112. https://doi.org/10.1016/0304-4076(81)90062-2
- Jarque, C. M., & Bera, A. K. (1980). Efficient tests for normality, homoscedasticity and serial independence of
  regression residuals. *Economics Letters*, 6(3), 255–259. https://doi.org/10.1016/0165-1765(80)90024-5
- Belsley, D. A., Kuh, E., & Welsch, R. E. (1980). *Regression diagnostics*. Wiley.
  https://doi.org/10.1002/0471725153
- Durbin, J., & Watson, G. S. (1950). Testing for serial correlation in least squares regression. I.
  *Biometrika*, 37(3–4), 409–428. https://doi.org/10.1093/biomet/37.3-4.409
- Ljung, G. M., & Box, G. E. P. (1978). On a measure of lack of fit in time series models. *Biometrika*, 65(2),
  297–303. https://doi.org/10.1093/biomet/65.2.297
- Hausman, J. A. (1978). Specification tests in econometrics. *Econometrica*, 46(6), 1251–1271.
  https://doi.org/10.2307/1913827
- Cameron, A. C., & Miller, D. L. (2015). A practitioner’s guide to cluster-robust inference. *Journal of Human
  Resources*, 50(2), 317–372. https://doi.org/10.3368/jhr.50.2.317
- Hyndman, R. J., & Athanasopoulos, G. (2021). *Forecasting: principles and practice* (3rd ed.). OTexts.
  https://otexts.com/fpp3/
- Baltagi, B. H. (2021). *Econometric analysis of panel data* (6th ed.). Springer.
  https://doi.org/10.1007/978-3-030-53953-5

## 5. Testlar

`services/api/tests/unit/test_analysis_diagnostics.py` — har bir statistika darslik formulasi bo‘yicha numpy/scipy
bilan qayta hisoblanadi (statsmodels yordamchilaridan mustaqil). Hausman esa nashr qilingan Grunfeld qiymati bilan
solishtiriladi. Avvalgi golden testlar: `test_analysis_golden.py` (NIST Longley, Grunfeld Baltagi jadval 2.1),
`test_analysis_timeseries.py` (ADF, Granger).
