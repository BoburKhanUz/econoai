# Overnight sprint — Team B: Economic Problem Analysis AI

Branch: `overnight/economic-ai` · worktree `/home/user/ov-economic-ai` · test DB `econoai_test_economic`.

## 1. Commitlar

- Boshlang‘ich commit: `07148cd` (`develop`).
- Yakuniy commit: shu hisobot commiti (SHA Tech Lead’ga yuborilgan xabarda; `git log` da ko‘rinadi).

| Commit | Mazmun |
|---|---|
| `d81fe9d` | inf qiymat va FE da singib ketgan regressor uchun o‘zbekcha xato; panel izohlari (klaster, kam klaster, klassik Hausman cheklovi) |
| `02387a7` | OLS diagnostikasi: Breusch–Pagan, Jarque–Bera, VIF jadvali, shart soni; o‘zgarmas y/x xatosi |
| `67aaa52` | Prognoz: naive ishonch oralig‘i tuzatildi; holdout RMSE/MAPE; yakuniy model qoldiqlarida Ljung–Box |
| `3ff045e` | Golden testlar (`tests/unit/test_analysis_diagnostics.py`, 18 ta) |
| `c429cff` | `docs/methodology/diagnostics.md`; Hausman manbasi aniqlashtirildi |
| `e5f5f7e` | OLS robust p-qiymat va ishonch oralig‘i t(n−k) taqsimotidan (QA topilmasi, golden test bilan) |

## 2. Audit

### 2.1 Vositalar (`app/analysis/tools.py:25`): describe, correlation, ols, panel, forecast, unit_root, granger

| Vosita | Hisob to‘g‘riligi (dalil) | Chekka holatlar | Topilma |
|---|---|---|---|
| `describe` (`descriptive.py:17`) | pandas mean/std(ddof=1)/kvantil; mavjud unit test | bo‘sh ustun → `None`; matnli ustunlar alohida jadval | izohda faqat sonli ustunlardagi bo‘sh qiymat aytiladi (kichik) |
| `correlation` (`descriptive.py:84`) | scipy pearsonr/spearmanr | o‘zgarmas ustun → xato; < 5 kuzatuv → xato | **inf** qiymatda r = `None` jimgina qaytardi → tuzatildi (`frame.py`) |
| `ols` (`regression.py`) | NIST Longley golden (koeff./SE 1e-7) | to‘liq kollinearlik → xato | **o‘zgarmas y** natija o‘rniga barcha `None` qaytardi; **o‘zgarmas x** va **inf** «to‘liq kollinear» degan noto‘g‘ri sabab bilan rad etildi → tuzatildi. Diagnostika: VIF faqat > 10 bo‘lsa izohda, DW summary’da; BP/JB/normallik yo‘q edi → qo‘shildi. **Robust (HC1/HC3) p-qiymat va CI normal taqsimotdan** olinardi (statsmodels sukuti), Stata/R esa t(n−k) ishlatadi → tuzatildi (QA topilmasi, mustaqil tasdiqlandi) |
| `panel` (`panel.py`) | Grunfeld Pooled/FE/RE golden (Baltagi jadval 2.1) | RE uchun obyektlar kam → RE o‘tkaziladi | **Hausman nashr etalonisiz edi** (ADR-012 da «hali qilinmagan») → endi Baltagi 2.33 bilan teng (golden). **Vaqt bo‘yicha o‘zgarmas regressor** (masalan, hudud maydoni) linearmodels `AbsorbingEffectError` → ushlanmagan 500 → tuzatildi |
| `forecast` (`forecast.py`) | ARIMA/ETS statsmodels; holdout MAE | o‘rtadagi bo‘shliq, qisqa qator, takroriy vaqt → xato | **Naive ishonch oralig‘i noto‘g‘ri**: σ = `np.std(diff)` (o‘rtacha ayirilgan) — trendli qatorda oraliq tor (testdagi qatorda 12%+). Tuzatildi, FPP3 formulasi va ARIMA(0,1,0) ML oralig‘i bilan teng. Faqat MAE bor edi → RMSE, MAPE qo‘shildi. Qoldiq diagnostikasi yo‘q edi → Ljung–Box |
| `unit_root` / `granger` (`timeseries.py`) | qo‘lda OLS/RSS bilan 1e-8 (oldingi P1 auditi) | qisqa, o‘zgarmas, panel vaqti, x == y → xato | o‘zgartirilmadi; `ssr_ftest` tuple tartibi (F, p, df_denom, df_num) to‘g‘ri o‘qilgan |

Boshqa tekshiruvlar:
- **Bo‘sh qiymatlar:** `frame.complete_rows` listwise o‘chiradi va `dropped_rows` ni beradi; vaqt qatorlarida faqat
  bosh/oxir kesiladi. Ma’lumot jimgina o‘zgartirilmaydi — to‘g‘ri.
- **Reja qoidalari D1–D4** (`assistant.py:211` `adjust_plan`): kod va `test_assistant_plan.py` ko‘rib chiqildi,
  o‘zgartirish kerak emas.
- **Raqam tekshiruvi** (`numbers.py`): yangi diagnostika raqamlari `result_numbers` ga avtomatik kiradi (jadval va
  summary). Test: `test_new_diagnostic_numbers_pass_the_ai_number_check` (BP, JB, VIF, shart soni, Ljung–Box Q,
  RMSE, MAPE — tasdiqlandi; o‘ylab topilgan 123.45 — `unverified`).
- **Metodlar katalogi** (`app/research/methods_kb.py`, research jamoasi fayli): haqiqatga mos. `unit_root` va
  `granger_var` → hisoblanadi (Granger faqat juft F testi, matnda aytilgan); `cointegration`, DiD → `None`.
  Kichik nomuvofiqlik: `arima_ets` «kamida 10–15 kuzatuv» deydi, vosita 8 dan boshlab ishlaydi (yolg‘on da’vo emas).
- **UI** (`apps/web/src/components/analysis/RunCard.tsx`): summary, barcha jadvallar va izohlarni umumiy tarzda
  chiqaradi; nomlar `uz.ts` dagi `tableNames/columnNames/summaryNames` orqali, topilmasa xom kalit. Shuning uchun
  yangi diagnostika frontend o‘zgarishisiz ko‘rinadi, faqat yangi kalitlar xom nom bilan (5-bo‘lim).
- `research/methodology.py:316` `verdict` jadvallarni nomi bo‘yicha oladi va `coefficients_` prefiksini qidiradi;
  yangi jadvallar (`diagnostics`, `vif`) bu prefiksga ega emas, OLS ning birinchi jadvali `coefficients` bo‘lib
  qoldi (test bilan tasdiqlangan).

### 2.2 Diagnostikalar: oldin va keyin

| Diagnostika | Oldin | Keyin |
|---|---|---|
| Geteroskedastiklik | yo‘q (faqat robust SE) | OLS: Breusch–Pagan (Koenker); panel: klasterlangan SE chidamliligi izohda |
| Multikollinearlik | VIF faqat > 10 izohda | VIF jadvali + standartlashtirilgan shart soni (> 30 izoh) |
| Qoldiq normalligi | yo‘q | OLS: Jarque–Bera |
| Avtokorrelyatsiya | OLS: Durbin–Watson | + prognoz qoldiqlarida Ljung–Box (ARMA df bilan) |
| Statsionarlik | ADF (`unit_root`, `granger`) | o‘zgarmadi |
| Model sifati | R², adj R², F, AIC, BIC; panel R² | o‘zgarmadi (+ shart soni) |
| Prognoz aniqligi | holdout MAE | holdout MAE, RMSE, MAPE (%) har bir model uchun |
| Hausman | hisoblanadi, etalonsiz | Baltagi etaloni bilan golden; klassik test cheklovi izohda |

Batafsil metodologiya va DOI lar: `docs/methodology/diagnostics.md`.

Shart soni haqida qaror: avval Belsley–Kuh–Welsch (markazlashtirilmagan, konstanta bilan) varianti yozildi.
Demo SIAT ma’lumotida u VIF ≈ 1.97 bo‘lganda 102 ko‘rsatdi, chunki logarifmlarning o‘rtachasi katta. Bu VIF ga zid
va foydalanuvchini chalg‘itadi. Shuning uchun standartlashtirilgan regressorlar varianti olindi (demo: 2.38,
Longley: 110.5).

## 3. Bajarilgan ishlar

1. `frame.numeric_frame`: ±inf → o‘zbekcha xato (ilgari OLS «kollinear» degan, korrelyatsiya `None` qaytargan).
   Yuklash parseri inf ni raqam sifatida o‘qimaydi, shuning uchun bu asosan himoya chorasi.
2. `ols`: o‘zgarmas y va o‘zgarmas x uchun aniq xato; `diagnostics` jadvali (BP, JB), `vif` jadvali,
   `summary.condition_number`; izohlar H0 orqali, robust/oddiy SE ga qarab turlicha tavsiya.
3. `panel`: `AbsorbingEffectError` → o‘zbekcha xato; izohlar: klasterlangan SE nimaga chidamli, obyektlar < 20 bo‘lsa
   ogohlantirish (Cameron & Miller 2015), Hausman klassik shaklda ekani. Raqamlar o‘zgarmadi.
4. `forecast`: naive σ tuzatildi (raqam o‘zgaradi — eski natija noto‘g‘ri ekani test bilan ko‘rsatilgan:
   `test_naive_interval_equals_random_walk_ml_interval`); `holdout` jadvaliga `rmse`, `mape_pct`;
   `diagnostics` jadvalida Ljung–Box; holdoutda 0 bo‘lsa MAPE `null` va izoh.
   `auto` rejimidagi prognoz raqamlari va model tanlovi o‘zgarmadi (naive faqat `method=naive` da ishlatiladi).
5. `ols` robust variantida `use_t=True`: p-qiymat va 95% oraliq t(n−k) dan (Stata `regress, vce(robust)`,
   R `coeftest`). Golden test qo‘lda sandwich formula (HC1: n/(n−k); HC3: 1/(1−h)²) va t kvantillari bilan
   (`test_robust_inference_uses_t_distribution_like_stata`). Koeffitsient, SE va robust F o‘zgarmaydi.
   Demo respublika OLS (`ln_YHM ~ ln_Investitsiya + Mehnat_ulushi`, n = 16, HC1), eski → yangi:
   p(const) 0.575015 → 0.584549; p(Mehnat_ulushi) 0.860309 → 0.863021; p(ln_Investitsiya) < 1e-6 → 1e-6;
   95% oraliq ln_Investitsiya [0.65738, 1.05546] → [0.63703, 1.07581]. Gipoteza testining OLS varianti endi
   shu p-qiymatlardan foydalanadi (panel varianti o‘zgarmagan). AI raqam tekshiruvi jadvaldan oladi —
   mos holda qoladi.
6. Yangi modul `app/analysis/diagnostics.py`; hujjat `docs/methodology/diagnostics.md`.
7. AI sharhi uchun prompt hajmi: demo OLS natijasi 1052 → 1549 belgi, prognoz 1238 → 1486 (`result_for_prompt`).

Yangi dependency, migratsiya, frontend yoki boshqa jamoa fayllariga o‘zgarish yo‘q.

## 4. Bajarilgan testlar (aniq buyruqlar)

Barcha buyruqlar `services/api` ichida, `nice -n 19` bilan.

| Buyruq | Natija | Turi |
|---|---|---|
| `uv run pytest -q tests/unit/test_analysis_golden.py tests/unit/test_analysis_tools.py tests/unit/test_analysis_timeseries.py tests/unit/test_analysis_numbers.py tests/unit/test_analysis_structure.py tests/unit/test_assistant_plan.py tests/unit/test_analysis_charts.py` (o‘zgarishdan oldin) | 101 passed | unit; etalon ma’lumotlar (statsmodels bilan keladigan Longley, Grunfeld) |
| `uv run pytest -q tests/unit/test_analysis_golden.py tests/unit/test_analysis_tools.py tests/unit/test_analysis_timeseries.py tests/unit/test_analysis_numbers.py tests/unit/test_assistant_plan.py tests/unit/test_analysis_charts.py tests/unit/test_research_methodology.py tests/unit/test_docx_builder.py` (o‘zgarishdan keyin) | 111 passed, 2 deselected | unit |
| `uv run pytest -q tests/unit/test_analysis_diagnostics.py` | 18 passed | unit, golden (qo‘lda formula + nashr qiymati) |
| `TEST_DATABASE_URL=…/econoai_test_economic uv run pytest -q tests/integration/test_analysis_api.py tests/integration/test_analysis_assistant.py tests/integration/test_research_methodology.py tests/integration/test_reports_api.py` | 30 passed | integratsiya, haqiqiy Postgres+pgvector; LLM — `tests/fakes.py` dagi soxta provayder |
| `uv run pytest -q` (to‘liq to‘plam, bir marta, oxirida) | quyida 4.1 | |
| `uv run pytest -q tests/unit/test_analysis_diagnostics.py tests/unit/test_analysis_golden.py tests/unit/test_analysis_tools.py` (`e5f5f7e` dan keyin) | 40 passed | unit, golden |
| `TEST_DATABASE_URL=… uv run pytest -q tests/integration/test_analysis_api.py tests/integration/test_analysis_assistant.py tests/integration/test_research_methodology.py tests/integration/test_research_recommendations.py tests/integration/test_reports_api.py tests/unit/test_research_methodology.py tests/unit/test_analysis_charts.py tests/unit/test_assistant_plan.py tests/unit/test_analysis_numbers.py` (`e5f5f7e` dan keyin) | 97 passed | integratsiya (Postgres) + unit |
| `uv run ruff check . && uv run ruff format --check .` | All checks passed; hammasi formatlangan | lint |

Qo‘lda tekshiruv: demo SIAT fayllari (`demo/data/*.xlsx`, `app.datasets.parsing.parse_table` orqali) bilan panel,
prognoz va OLS ishga tushirildi; natijalar 2.2 dagi raqamlar. Haqiqiy LLM chaqirilmadi (sprint qoidasi).

### 4.1 To‘liq backend to‘plami

`TEST_DATABASE_URL=postgresql+psycopg://econoai:econoai@localhost:5432/econoai_test_economic NO_PROXY=127.0.0.1,localhost uv run pytest -q -p no:cacheprovider`
(commit `c429cff` holatida, `e5f5f7e` dan **oldin**): **492 passed, 16 deselected** (live/docling/docx_render
markerlari sukut bo‘yicha o‘chirilgan), 11 min 54 s. `e5f5f7e` dan keyin to‘liq to‘plam qayta ishga tushirilmadi
(brief: to‘liq to‘plam bir marta); o‘rniga ta’sirlangan unit va integratsiya testlari (40 + 97) o‘tdi.

## 5. Boshqa jamoalar uchun topilmalar

**Frontend (`apps/web/src/i18n/uz.ts`)** — yangi kalitlar hozir xom nom bilan chiqadi. Taklif:
- `tableNames` (≈ :470): `diagnostics: "Model diagnostikasi"`, `vif: "Multikollinearlik (VIF)"`.
- `columnNames` (≈ :488): `test: "Test"`, `vif: "VIF"`, `rmse: "RMSE"`, `mape_pct: "MAPE, %"`.
- `summaryNames` (≈ :532): `condition_number: "Shart soni (standartlashtirilgan)"`.

**Research (`services/api/app/reports/labels.py`)** — DOCX hisobot ham xom kalit chiqaradi:
- `TABLES` (:11): yuqoridagi ikki jadval; bundan tashqari **oldindan bor bo‘shliq**: `adf`, `integration_order`,
  `granger`, `granger_reverse`, `stationarity` yo‘q (`uz.ts` dagi matnlarni ko‘chirish kerak).
- `TOOLS` (:3): `unit_root: "Birlik ildiz testi (ADF)"`, `granger: "Granger sababiyat testi"` yo‘q.
- `COLUMNS` (:25) va `SUMMARY` (:57): yuqoridagi kalitlar va `uz.ts` dagi ADF/Granger ustun/summary nomlari.
- `methods_kb.py` `arima_ets`: «kamida 10–15 kuzatuv» — vosita minimumi 8 (ixtiyoriy aniqlashtirish).

**Tech Lead (hujjatlar):**
- `docs/user-guide/README.md:203–206` eskirgan: birlik ildiz testi va Granger «hozircha yo‘q» ro‘yxatida, aslida
  katalogda hisoblanadi. Taklif: «EconoAI da hisoblanadi» ro‘yxatiga «birlik ildiz testi (ADF), Granger F testi
  (juft, ikki yo‘nalishda)» qo‘shilsin; «hozircha yo‘q» da «kointegratsiya (Engle–Granger, Johansen), to‘liq VAR va
  impuls-javob, farqlar farqi (DiD)» qolsin.
- `docs/user-guide/README.md` §4 «reja tuzatildi» ro‘yxatida D4 yo‘q. Taklif: «Granger testi darajada so‘ralsa va
  ADF qatorni nostatsionar topsa, test birinchi farqlarda hisoblanadi (ADF p-qiymati bilan yoziladi)».
- §4 ga qo‘shimcha gap taklifi: «OLS natijasida model diagnostikasi (Breusch–Pagan, Jarque–Bera, VIF, shart soni),
  prognozda holdout MAE/RMSE/MAPE va qoldiqlarning Ljung–Box testi ko‘rsatiladi
  (`docs/methodology/diagnostics.md`).»
- `docs/decisions/ADR-012-analysis-engine.md` 3-band: «Hausman uchun nashr qilingan etalon bilan solishtirish hali
  qilinmagan» — endi bajarildi (`test_hausman_matches_published_grunfeld_value`). ADR ga izoh qo‘shish taklif
  qilinadi (men ADR ni o‘zgartirmadim).
- `CLAUDE.md` «Tahlil» qatoriga ixtiyoriy: «diagnostika — `app/analysis/diagnostics.py`, `docs/methodology/diagnostics.md`».

## 6. Bajarilmagan / ochiq muammolar

- VAR, IRF, kointegratsiya **amalga oshirilmadi** (topshiriq bo‘yicha; baholash 7-bo‘limda).
- OLS da Breusch–Godfrey qo‘shilmadi: vositada vaqt ustuni parametri yo‘q, fayl tartibi vaqt tartibi ekanini
  bilmaymiz. Durbin–Watson ham shu sabab bilan faqat «vaqt qatorlarida muhim» izohi bilan ko‘rsatiladi.
- White testi qo‘shilmadi (kichik tanlamada yordamchi regressorlar soni kuzatuvlardan oshadi; BP yetarli).
- Panel diagnostikasi (Wooldridge avtokorrelyatsiya, Pesaran CD, robust/Mundlak Hausman) qo‘shilmadi; o‘rniga
  klasterlangan SE va klassik Hausman cheklovlari ochiq yozildi.
- ARIMA da d (0/1) AIC bilan tanlanadi — turli d dagi AIC ni solishtirish metodik jihatdan zaif; holdout qisman
  yumshatadi. O‘zgartirilmadi (model tanlovini o‘zgartirish real LLM/demo regressiyasini talab qiladi).
  **Bajarildi (B-04, 2026-12-22):** d endi ADF/KPSS bilan tanlanadi, AIC faqat bir d ichida; demo holdouti
  o‘zgarmadi.
- Panel `r2_fe` va `r2_re` linearmodels’ning transformatsiyalangan model R² lari (overall emas); vaqt effektlari
  bilan `r2_fe` ≠ `r2_within_fe`. Nomlash chalg‘itishi mumkin — faqat hujjatlashtirildi.
- Yangi kalitlar UI va DOCX da xom nom bilan chiqadi, toki 5-bo‘limdagi matnlar qo‘shilmaguncha.
- Haqiqiy LLM bilan sharh sinalmagan (sprint qoidasi).

## 7. Ertangi backlog

| ID | Vazifa | Ustuvorlik | Vaqt (soat) | Qabul mezoni |
|---|---|---|---|---|
| B-01 | `uz.ts` va `reports/labels.py` ga yangi kalitlar (+ DOCX dagi ADF/Granger bo‘shlig‘i) | P1 | 1 | UI va DOCX da xom kalit qolmaydi; `test_docx_builder` + e2e `03-analysis` yashil |
| B-02 | Real LLM: OLS/prognoz sharhi yangi diagnostika bilan (3 takror, `--expect-llm`) | P0 | 2 | `unverified: []`, H0 iborasi to‘g‘ri, javob vaqti oldingidan sezilarli oshmagan |
| B-03 | User guide va ADR-012 yangilash (5-bo‘lim matni) | P1 | 0.5 | katalog, qo‘llanma va kod bir xil narsani aytadi |
| B-04 | ARIMA da d ni ADF/KPSS bilan tanlash, AIC faqat bir d ichida | P1 | 3 | golden: ma’lum AR(1)/random walk da kutilgan d; demo prognoz holdouti yomonlashmagan |
| B-05 | OLS ga ixtiyoriy `time` parametri → Breusch–Godfrey (statsmodels) va DW faqat vaqt tartibida | P2 | 3 | qo‘lda yordamchi regressiya LM bilan 1e-8; vaqtsiz OLS natijasi o‘zgarmaydi |
| B-06 | Engle–Granger kointegratsiya (`statsmodels coint`) vositasi + katalogni yoqish | P2 | 4 | qo‘lda ADF-on-residuals + MacKinnon kritik qiymatlari bilan golden; I(1) talabi tekshiriladi; o‘zbekcha izoh |
| B-07 | Johansen testi (`coint_johansen`) | P2 | 6 | nashr qilingan misol (masalan, Lütkepohl ma’lumoti) bilan trace/max-eig mosligi |
| B-08 | VAR + IRF (+ grafik, DOCX), lag AIC bilan, barqarorlik tekshiruvi | P2 | 10 | statsmodels VAR koeffitsientlari qo‘lda OLS bilan teng; IRF ishonch oralig‘i; 16 yillik qatorda kuch past degan ogohlantirish; frontend formasi (frontend jamoasi) |
| B-09 | Panel: Wooldridge (2002) avtokorrelyatsiya testi va Pesaran CD | P2 | 5 | Stata `xtserial` / R `plm::pbgtest/pcdtest` nashr qiymatlari bilan golden |
| B-10 | Robust (Mundlak) Hausman klasterlangan SE bilan | P2 | 3 | Grunfeld da Mundlak Wald testi qo‘lda hisob bilan teng; klassik test bilan yonma-yon |
| B-11 | Prognoz: rolling-origin tekshiruv (bir nechta holdout) | P2 | 4 | MAE/RMSE bir nechta kelib chiqish bo‘yicha o‘rtacha; mavjud summary kalitlari saqlanadi |
| B-12 | Panel R² nomlari (within/overall/between) aniqlashtirish | P2 | 1 | summary’da `rsquared_overall`, `rsquared_between`; UI nomlari |
| B-14 | Panel klasterlangan SE: kichik klaster tuzatishi G/(G−1) (`group_debias=True`) va p-qiymat t(G−1) dan (Stata `xtreg, vce(cluster)`). QA topilmasi; nashr etalon qiymati yo‘qligi uchun bu kecha o‘zgartirilmadi. O‘lchov (demo panel, FE + vaqt effektlari): SE ln_Investitsiya 0.064410 → 0.066692, p 0.0739 → 0.0842 (normal taqsimot bilan; t(13) bilan yana kattaroq) | P1 | 3 | Stata/R (`plm` + `vcovCL`) nashr qilingan yoki qayta ishlab chiqarilgan qiymat bilan golden; gipoteza demo verdikti qayta tekshirilgan |
| B-13 | Korrelyatsiyada ko‘p taqqoslash izohi (k ≥ 4 ustun) | P2 | 0.5 | izoh chiqadi; raqamlar o‘zgarmaydi |

VAR/IRF/kointegratsiya bo‘yicha baho: texnik jihatdan statsmodels’da tayyor (yangi dependency kerak emas), lekin
demo ma’lumot 16 yillik — 2 o‘zgaruvchili VAR(2) da har tenglamada 14 kuzatuv va 5 parametr, ya’ni 9 erkinlik darajasi qoladi va testlar kuchi juda past.
Frontend formasi, IRF grafigi, DOCX va real LLM rejalashtirish sinovi bilan birga ~20 soat. Namoyishdan oldin
barqaror funksiyalarni xavf ostiga qo‘ymaslik uchun P2.

## 8. Tech Lead tekshirishi kerak

1. **Real LLM** (B-02): `/api/analysis/ask` da OLS savoli (demo respublika fayli, masalan «ln_YHM ga
   ln_Investitsiya va Mehnat_ulushi qanday ta’sir qiladi?») va prognoz savoli — sharhda yangi raqamlar
   (BP p, VIF, RMSE, Ljung–Box) `unverified` bo‘lmasligi, H0 to‘g‘ri ifodalanishi, javob vaqti.
   `scripts/demo_scenarios.py --repeat 3 --expect-llm` dagi panel va prognoz senariylari (panel natijasiga ikki
   yangi izoh qo‘shildi: kam klaster va klassik Hausman; raqamlar o‘zgarmagan).
2. **Brauzer:** «Ma’lumot tahlili» sahifasida OLS (2 regressor) va prognoz natija kartasi — `diagnostics`, `vif`
   jadvallari va `rmse`/`mape_pct` ustunlari ko‘rinadi (B-01 gacha xom nomlar bilan).
3. **DOCX:** OLS va prognoz natijasi bilan hisobot — yangi jadvallar chiqadi, buzilmaydi
   (`test_reports_api` integratsiya testi o‘tdi, lekin LibreOffice render (`-m docx_render`) ishga tushirilmadi).
4. Gipoteza testi (panel) natijasi o‘zgarmaganini (verdict faqat `coefficients_*` jadvallarini o‘qiydi) stekda
   ko‘rish.
