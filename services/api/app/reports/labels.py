"""Uzbek text of DOCX reports. Mirrors the analysis labels of apps/web/src/i18n/uz.ts (keep in sync)."""

TOOLS = {
    "describe": "Tavsifiy statistika",
    "dynamics": "Ko‘rsatkich dinamikasi",
    "correlation": "Korrelyatsiya",
    "ols": "OLS regressiya",
    "panel": "Panel regressiya (FE/RE)",
    "forecast": "Prognoz (ARIMA/ETS)",
    "unit_root": "Statsionarlik testi (ADF)",
    "granger": "Granger sababiyat testi",
    # VAR / IRF / Johansen
    "var": "VAR modeli",
    "irf": "Impuls javob funksiyalari (IRF)",
    "cointegration": "Johansen kointegratsiya testi",
    # FEVD / Engle–Granger / farqlar farqi
    "fevd": "Prognoz xatosi dispersiyasi dekompozitsiyasi (FEVD)",
    "engle_granger": "Engle–Granger kointegratsiya testi",
    "did": "Farqlar farqi (difference-in-differences)",
    # foyda va rentabellik (ADR-025)
    "profitability": "Foyda va rentabellik tahlili",
}

TABLES = {
    "numeric": "Sonli ustunlar",
    "period_values": "So‘ralgan davr qiymati",
    "dynamics": "Butun davrdagi o‘zgarish",
    "categorical": "Matnli ustunlar",
    "correlation": "Korrelyatsiya koeffitsientlari",
    "p_values": "p-qiymatlar",
    "coefficients": "Koeffitsientlar",
    "coefficients_pooled": "Koeffitsientlar — Pooled OLS",
    "coefficients_fe": "Koeffitsientlar — Fixed effects",
    "coefficients_re": "Koeffitsientlar — Random effects",
    "hausman": "Hausman testi",
    "forecast": "Prognoz",
    "holdout": "Tarixiy tekshiruv (holdout)",
    "d_selection": "ARIMA farqlash tartibi (d): ADF va KPSS testlari",
    "adf": "ADF testi (daraja va 1-farq)",
    "integration_order": "Integratsiya tartibi",
    "granger": "Granger testi: x → y",
    "granger_reverse": "Teskari yo‘nalish: y → x",
    "stationarity": "Qatorlarning statsionarligi (ADF)",
    "diagnostics": "Model diagnostikasi",
    "vif": "Multikollinearlik (VIF)",
    # VAR / IRF / Johansen
    "lag_selection": "Lag tanlash: axborot mezonlari",
    "var_coefficients": "VAR koeffitsientlari (tenglamalar bo‘yicha)",
    "var_stability": "VAR barqarorligi: xarakteristik ildizlar",
    "irf_summary": "Impuls javoblari: qisqacha",
    "irf": "Impuls javoblari (ortogonallashtirilgan, 95% oraliq)",
    "johansen_trace": "Johansen testi: trace",
    "johansen_maxeig": "Johansen testi: maksimal xos qiymat",
    "cointegrating_vectors": "Kointegratsiya vektorlari (normallashtirilgan)",
    # FEVD / Engle–Granger / farqlar farqi
    "fevd_summary": "Dispersiya dekompozitsiyasi: birinchi va oxirgi davr ulushlari",
    "fevd": "Prognoz xatosi dispersiyasi ulushlari (davrlar bo‘yicha)",
    "engle_granger": "Engle–Granger testi (ikkala yo‘nalishda)",
    "cointegrating_regression": "Kointegratsiya regressiyasi (1-bosqich)",
    "did_means": "Guruhlar o‘rtachasi: siyosatdan oldin va keyin (2×2)",
    "group_means": "Guruhlar o‘rtachasi davrlar bo‘yicha (parallel trendlar)",
    "pre_trend": "Parallel trendlar tekshiruvi (siyosatdan oldingi davrlar)",
    # foyda va rentabellik
    "profitability_by_group": "Foyda va rentabellik mahsulotlar (bo‘limlar) bo‘yicha",
    "profitability_by_period": "Foyda va rentabellik davrlar bo‘yicha",
    "profitability_by_group_period": "Foyda va rentabellik: mahsulot va davr bo‘yicha",
    "cost_structure": "Xarajatlar tarkibi",
    "cost_structure_by_group": "Xarajatlar tarkibi mahsulotlar (bo‘limlar) bo‘yicha",
    "break_even": "Zararsizlik nuqtasi",
}

COLUMNS = {
    "column": "Ustun",
    "count": "Soni",
    "missing": "Bo‘sh",
    "mean": "O‘rtacha",
    "std": "Std. og‘ish",
    "min": "Min",
    "p25": "25%",
    "median": "Mediana",
    "p75": "75%",
    "max": "Maks",
    "unique": "Noyob",
    "top": "Eng ko‘p",
    "top_count": "Eng ko‘p (soni)",
    "term": "O‘zgaruvchi",
    "coef": "Koeffitsient",
    "std_err": "Std. xato",
    "t": "t",
    "z": "z",
    "p_value": "p",
    "ci_low": "95% quyi",
    "ci_high": "95% yuqori",
    "statistic": "Statistika",
    "df": "Erkinlik darajasi",
    "period": "Davr",
    "period_value": "Qiymat",
    "previous_period": "Oldingi davr",
    "previous": "Oldingi qiymat",
    "change_pct": "O‘zgarish, %",
    "first_period": "Boshi",
    "first_value": "Boshidagi qiymat",
    "last_period": "Oxiri",
    "last_value": "Oxirgi qiymat",
    "min_period": "Eng past davr",
    "max_period": "Eng yuqori davr",
    "forecast": "Prognoz",
    "lower": "Quyi chegara",
    "upper": "Yuqori chegara",
    "model": "Model",
    "mae": "MAE",
    "series": "Qator",
    "lags": "Lag",
    "n_obs": "Kuzatuvlar",
    "crit_1": "Kritik 1%",
    "crit_5": "Kritik 5%",
    "crit_10": "Kritik 10%",
    "conclusion": "Xulosa",
    "order": "Tartib",
    "lag": "Lag",
    "f_statistic": "F",
    "df_num": "df (surat)",
    "df_denom": "df (maxraj)",
    "adf_p_value": "ADF p",
    "test": "Test",
    "vif": "VIF",
    "rmse": "RMSE",
    "mape_pct": "MAPE, %",
    # VAR / IRF / Johansen
    "aic": "AIC",
    "bic": "BIC",
    "hqic": "HQIC",
    "chosen_by": "Tanlagan mezon",
    "equation": "Tenglama",
    "root": "№",
    "real": "Haqiqiy qism",
    "imag": "Mavhum qism",
    "modulus": "Modul",
    "impulse": "Zarba (impuls)",
    "response": "Javob",
    "impact": "Darhol javob",
    "peak": "Eng katta javob",
    "peak_step": "Eng katta javob davri",
    "significant_steps": "Ahamiyatli davrlar",
    "step": "Davr",
    "value": "Javob",
    "h0": "H0",
    "eigenvalue": "Xos qiymat",
    "vector": "Vektor",
    "coefficient": "Koeffitsient",
    # FEVD / Engle–Granger / farqlar farqi
    "share_first": "Ulush: 1-davr",
    "share_last": "Ulush: oxirgi davr",
    "horizon": "Gorizont",
    "share": "Ulush (0–1)",
    "direction": "Yo‘nalish (bog‘liq ~ mustaqil)",
    "group": "Guruh",
    "pre_mean": "Oldin (o‘rtacha)",
    "post_mean": "Keyin (o‘rtacha)",
    "change": "O‘zgarish",
    "phase": "Bosqich",
    "treated_mean": "Tajriba guruhi",
    "control_mean": "Nazorat guruhi",
    "difference": "Farq",
    "periods": "Davrlar soni",
    # foyda va rentabellik
    "item": "Mahsulot / bo‘lim",
    "revenue": "Daromad (tushum)",
    "costs": "Jami xarajat",
    "profit": "Foyda (zarar)",
    "cost_profitability_pct": "Xarajat rentabelligi, %",
    "sales_profitability_pct": "Sotish rentabelligi, %",
    "area": "Maydon, ga",
    "revenue_per_ha": "Daromad 1 ga hisobiga",
    "costs_per_ha": "Xarajat 1 ga hisobiga",
    "profit_per_ha": "Foyda 1 ga hisobiga",
    "output": "Ishlab chiqarish hajmi",
    "unit_cost": "Tannarx (1 birlik)",
    "price": "O‘rtacha narx (1 birlik)",
    "profit_per_unit": "Foyda 1 birlik hisobiga",
    "profit_change": "Foyda o‘zgarishi",
    "revenue_growth_pct": "Daromad o‘sishi, %",
    "costs_growth_pct": "Xarajat o‘sishi, %",
    "cost": "Xarajat moddasi",
    "amount": "Summa",
    "share_pct": "Ulush, %",
    "level": "Mahsulot / jami",
    "fixed_costs": "Doimiy xarajatlar",
    "variable_cost_per_unit": "O‘zgaruvchan xarajat (1 birlik)",
    "contribution_margin_per_unit": "Marjinal daromad (1 birlik)",
    "break_even_output": "Zararsizlik hajmi",
    "actual_output": "Haqiqiy hajm",
    "safety_margin_pct": "Moliyaviy mustahkamlik zaxirasi, %",
}

SUMMARY = {
    "dependent": "Bog‘liq o‘zgaruvchi",
    "f_p_value": "F p-qiymati",
    "method": "Usul",
    "r_squared": "R²",
    "adj_r_squared": "Tuzatilgan R²",
    "f_statistic": "F-statistika",
    "aic": "AIC",
    "bic": "BIC",
    "durbin_watson": "Durbin-Watson",
    "strongest_pair": "Eng kuchli bog‘liqlik",
    "strongest_r": "r",
    "strongest_p": "p",
    "entities": "Obyektlar",
    "periods": "Davrlar",
    "n_obs": "Kuzatuvlar",
    "cov_type": "Kovariatsiya",
    "r2_pooled": "R² (pooled)",
    "r2_fe": "R² (FE)",
    "r2_within_fe": "R² within (FE)",
    "r2_re": "R² (RE)",
    "f_pooled_stat": "F (pooled effektlar)",
    "f_pooled_p": "F p-qiymati",
    "hausman_stat": "Hausman statistikasi",
    "hausman_df": "Hausman erkinlik darajasi",
    "hausman_p": "Hausman p-qiymati",
    "preferred_model": "Asosiy model (Hausman bo‘yicha: fe — fixed, re — random effects)",
    "model": "Model",
    "horizon": "Gorizont",
    "holdout": "Tekshiruv davrlari",
    "mae_model": "MAE (model)",
    "mae_naive": "MAE (naive)",
    "better_than_naive": "Naive’dan yaxshiroq",
    "arima_d": "ARIMA farqlash tartibi (d)",
    "d_rule": "d tanlash asosi",
    "confidence": "Ishonch darajasi",
    "rows": "Qatorlar",
    "tests": "Testlar soni",
    "trend": "Test modeli",
    "lag_selection": "Lag tanlash",
    "alpha": "Ahamiyatlilik darajasi",
    "cause": "Sabab (x)",
    "effect": "Natija (y)",
    "max_lag": "Eng ko‘p lag",
    "series": "Qator ko‘rinishi",
    "significant_lags": "Ahamiyatli laglar (x → y)",
    "significant_lags_reverse": "Ahamiyatli laglar (y → x)",
    "condition_number": "Shart soni (standartlashtirilgan)",
    # VAR / IRF / Johansen
    "lags": "Lag soni",
    "max_lag_tested": "Sinalgan eng ko‘p lag",
    "equations": "Tenglamalar soni",
    "stability": "Barqarorlik",
    "max_modulus": "Eng katta ildiz moduli",
    "ordering": "Cholesky tartibi",
    "rank_trace": "Kointegratsiya rangi (trace)",
    "rank_maxeig": "Kointegratsiya rangi (max-eigenvalue)",
    "deterministic": "Deterministik qism",
    "lag_diff": "VECM farq laglari",
    # FEVD / Engle–Granger / farqlar farqi
    "statistic": "Statistika",
    "p_value": "p-qiymat",
    "crit_5": "Kritik qiymat (5%)",
    "cointegration": "Kointegratsiya",
    "did_term": "Farqlar farqi o‘zgaruvchisi",
    "did_coef": "Farqlar farqi bahosi (δ)",
    "did_std_err": "δ standart xatosi",
    "did_p_value": "δ p-qiymati",
    "did_ci_low": "δ 95% quyi",
    "did_ci_high": "δ 95% yuqori",
    "fixed_effects": "Fixed effects",
    "clusters": "Klasterlar soni",
    "treated_entities": "Tajriba guruhidagi obyektlar",
    "control_entities": "Nazorat guruhidagi obyektlar",
    "pre_periods": "Siyosatdan oldingi davrlar",
    "pre_trend_p_value": "Parallel trendlar tekshiruvi p-qiymati",
    # foyda va rentabellik
    "revenue_total": "Jami daromad",
    "costs_total": "Jami xarajat",
    "profit_total": "Jami foyda (zarar)",
    "cost_profitability_pct": "Xarajat rentabelligi, %",
    "sales_profitability_pct": "Sotish rentabelligi, %",
    "area_total": "Jami maydon, ga",
    "profit_per_ha": "Foyda 1 ga hisobiga",
    "unit_cost": "Tannarx (1 birlik)",
    "price": "O‘rtacha narx (1 birlik)",
    "groups": "Mahsulotlar (bo‘limlar) soni",
    "loss_groups": "Zarar ko‘rgan mahsulotlar",
    "loss_periods": "Zarar bilan yakunlangan davrlar",
    "revenue_change_pct": "Daromad o‘zgarishi (birinchi davrdan oxirgisigacha), %",
    "costs_change_pct": "Xarajat o‘zgarishi (birinchi davrdan oxirgisigacha), %",
}

PARAMS = {
    "columns": "ustunlar",
    "periods": "so‘ralgan yillar",
    "method": "usul",
    "y": "bog‘liq o‘zgaruvchi",
    "x": "mustaqil o‘zgaruvchilar",
    "robust": "standart xatolar",
    "log_y": "log(y)",
    "entity": "obyekt",
    "time": "vaqt",
    "model": "model",
    "time_effects": "vaqt effektlari",
    "value": "prognoz qilinadigan ustun",
    "horizon": "gorizont",
    "confidence": "ishonch darajasi",
    "cov": "kovariatsiya",
    "constant": "konstanta",
    "trend": "test modeli",
    "max_lag": "eng ko‘p lag",
    "differences": "birinchi farqlar",
    # VAR / IRF / Johansen
    "lags": "lag soni",
    "criterion": "axborot mezoni",
    "impulse": "zarba qatori",
    "response": "javob qatori",
    "det_order": "deterministik qism",
    # FEVD / Engle–Granger / farqlar farqi
    "treated": "tajriba guruhi belgisi",
    "post": "keyingi davr belgisi",
    "treatment_start": "siyosat boshlangan davr",
    "controls": "nazorat o‘zgaruvchilari",
    "fixed_effects": "fixed effects",
}

MONTHS = [
    "yanvar",
    "fevral",
    "mart",
    "aprel",
    "may",
    "iyun",
    "iyul",
    "avgust",
    "sentabr",
    "oktabr",
    "noyabr",
    "dekabr",
]

YES, NO = "ha", "yo‘q"
GENERATED_BY = "EconoAI — Iqtisodiy tahlil va ilmiy tadqiqot platformasi"
# Said only when the report has a computed result (statsmodels/linearmodels do the regressions and forecasts).
METHOD_NOTE = (
    "Tahlil jadvallari va grafiklaridagi raqamlar dastur hisob-kitobidan olingan (regressiya va prognozlar — "
    "statsmodels/linearmodels). Ularga yozilgan AI sharhlaridagi raqamlar hisob natijasi bilan avtomatik "
    "solishtirilgan; tasdiqlanmaganlari sariq rang bilan belgilangan."
)
# Said when a part is written from papers or documents: its numbers are the sources' own, not computed here.
SOURCES_NOTE = (
    "Manbalar asosida AI yozgan qismlardagi raqamlarni dastur hisoblamagan: ular keltirilgan "
    "manbalardan olingan va asl manbadan tekshirilishi kerak."
)
SOURCE = "Ma’lumot manbai"
PARAMETERS = "Parametrlar"
SUMMARY_TITLE = "Asosiy ko‘rsatkichlar"
INDICATOR, VALUE = "Ko‘rsatkich", "Qiymat"
NOTES = "Izohlar"
OBS = "Kuzatuvlar soni"
DROPPED = "bo‘sh qiymat sababli chiqarilgan qatorlar"
AI_TITLE = "AI sharhi (avtomatik yaratilgan)"
PROGRAM_TITLE = "Natija matni"
PROGRAM_NOTE = "Bu matnni til modeli emas, dastur hisoblangan qiymatlardan tuzdi."
AI_DISCLAIMER = "AI sharhi xato bo‘lishi mumkin; raqamlarni yuqoridagi jadvallardan tekshiring."
AI_VERIFIED = "Sharhdagi {n} ta raqamning barchasi hisob natijasi bilan tasdiqlandi."
AI_UNVERIFIED = (
    "Diqqat: sharhdagi quyidagi raqamlar hisob natijasida yo‘q — ularga ishonmang (sariq rang bilan "
    "belgilangan): {nums}"
)
AI_UNCHECKED = "Bu sharhdagi raqamlar tekshirilmagan."
AI_NO_NUMBERS = "Sharhda tekshiriladigan raqam yo‘q."
REFERENCES = "Foydalanilgan adabiyotlar"
SAMPLE = "NAMUNA MA’LUMOT — haqiqiy kuzatuv emas"
UPLOAD = "Foydalanuvchi yuklagan fayl: {filename}"
WORLDBANK = "World Bank, World Development Indicators ({license})"
SIAT = "{publisher}, {title} ({url}); litsenziya: {license} ({license_url})"
SIAT_DECLARED = "Manba yuklangan fayldagi «{sheet}» varag‘ida ko‘rsatilgan (fayl: {filename})"
SIAT_PAGES = "Ko‘rsatkich sahifalari"
SIAT_API = "Ma’lumot SIAT portali e’lon qilgan ochiq JSON fayllardan EconoAI orqali olingan"
CHANGES = (
    "O‘zgartirishlar: EconoAI faylni o‘qib tozalagan (zarur bo‘lsa sarlavha va izoh qatorlarini olib "
    "tashlagan, son formatlari va ustun turlarini aniqlagan) va CSV ko‘rinishida saqlagan"
)
CHANGES_LONG = "; yillar ustunlardan uzun formatga (obyekt × yil) o‘tkazilgan"
CHANGES_API = (
    "O‘zgartirishlar: EconoAI SIAT JSON faylidan tanlangan qatorlar (respublika, viloyatlar yoki "
    "tasniflagich bandlari) va davrni ajratib, jadvalni uzun formatga (obyekt × davr) o‘tkazgan va CSV "
    "ko‘rinishida saqlagan; qiymatlar o‘zgartirilmagan"
)
PREPARED_NOTE = "Fayl tayyorlovchisi izohi: «{note}»"
# IMF WEO (ADR-021). The IMF terms ask for "Source: International Monetary Fund, Database Name, <link>".
IMF = "{publisher}, {title}, {url}; foydalanish shartlari: {license_url}"
IMF_API = "Ma’lumot IMF ning ochiq SDMX API sidan (api.imf.org) EconoAI orqali olingan"
IMF_PROJECTIONS = "IMF xodimlari prognozi (haqiqiy ma’lumot emas) kiritilgan yillar"
IMF_NO_PROJECTIONS = "IMF prognozlari kiritilmagan (faqat oxirgi haqiqiy yilgacha bo‘lgan ma’lumot)"
IMF_CHANGES = (
    "O‘zgartirishlar: EconoAI tanlangan mamlakatlar, yillar va ko‘rsatkichlarni ajratib, jadvalni "
    "mamlakat × yil ko‘rinishiga keltirgan va CSV ko‘rinishida saqlagan; qiymatlar va ularning masshtabi "
    "o‘zgartirilmagan"
)
INDICATORS = "Ko‘rsatkichlar"
COUNTRIES = "Mamlakatlar"
YEARS = "Yillar"
RETRIEVED = "Olingan sana"
ROWS = "{rows} qator"
TABLE_CAPTION = "{n}-jadval. {name}"
FIGURE_CAPTION = "{n}-rasm. {name}"
CHART_NAMES = {
    "dynamics": "Ko‘rsatkich dinamikasi",
    "forecast": "Prognoz va ishonch oralig‘i",
    "correlation": "Korrelyatsiya matritsasi",
    "ols_scatter": "Kuzatuvlar va OLS chizig‘i",
    "coefficients": "Koeffitsientlar va 95% ishonch oralig‘i",
    "irf": "Impuls javoblari va 95% ishonch oralig‘i",
    "fevd": "Prognoz xatosi dispersiyasi ulushlari",
    "did": "Guruhlar o‘rtachasi davrlar bo‘yicha",
    # foyda va rentabellik
    "profitability_group": "Foyda (zarar) mahsulotlar bo‘yicha",
    "profitability_period": "Foyda (zarar) davrlar bo‘yicha",
    "profitability_costs": "Xarajatlar tarkibi",
}
PAGE = "Sahifa"
REVIEW_LABEL = "AI yaratgan adabiyotlar sharhi (tanlangan manbalar sarlavha va annotatsiyalari asosida)"
REVIEW_OK = (
    "Iqtiboslar tekshirildi: barcha [n] belgilari ro‘yxatdagi manbalarga mos, har bir xatboshida manba bor."
)
REVIEW_NO_CITATIONS = (
    "Diqqat: sharhda birorta ham manbaga ishora yo‘q — da’volarni manbalarga bog‘lab bo‘lmaydi."
)
REVIEW_INVALID = "Diqqat: ro‘yxatda yo‘q manbaga ishora (sariq rang bilan belgilangan): {items}"
REVIEW_UNCITED = "Diqqat: {n} ta xatboshida manbaga ishora yo‘q — bu da’volarni manba bilan tekshiring."
REVIEW_NUMBERS = (
    "Diqqat: quyidagi raqamlar manbalar annotatsiyasida yo‘q (sariq rang bilan belgilangan): {nums}"
)
REVIEW_UNUSED = "Sharhda ishlatilmagan manbalar soni: {n}."
REVIEW_DISCLAIMER = "AI sharhi xato bo‘lishi mumkin; da’volarni asl manbalardan tekshiring."
RESEARCH_LABEL = (
    "AI yaratgan chuqur tadqiqot (ilmiy bazalarda topilgan manbalarning sarlavha va annotatsiyalari asosida)"
)
RESEARCH_OK = (
    "Dastur tekshirdi: havolalar ro‘yxatdagi manbalarga tegishli, raqamlar manbalar annotatsiyasida bor. "
    "Gap manbadagi fikrga mosligi tekshirilmagan."
)
FIGURES_HEADING = "Hududning rasmiy ko‘rsatkichlari"
FIGURES_SOURCE = (
    "Manba: {publisher}, SIAT ({license}, {license_url}), olingan sana: {date}. "
    "Jadvalni AI emas, dastur tuzgan. {urls}"
)
RESEARCH_NOT_OK = (
    "Diqqat: ba’zi qismlar tekshiruvdan o‘tmadi (quyida ko‘rsatilgan) — ularni asl manbalar bilan tekshiring."
)
RESEARCH_INVALID = "Diqqat: ro‘yxatda yo‘q yoki bu qismga berilmagan manbaga ishora (sariq rangda): {items}"
RESEARCH_DISCLAIMER = "AI matni xato bo‘lishi mumkin; da’volarni asl manbalardan tekshiring."

# suhbat hisoboti (ADR-031)
CONVERSATION_TITLE = "AI suhbat"
ANSWER_LABELS = {
    "search": "AI javobi: ilmiy bazalardan topilgan ishlar (annotatsiya va ochiq matn parchalari) asosida",
    "documents": "AI javobi: foydalanuvchi hujjatlari asosida",
    "data": "AI sharhi: hisoblangan natija o‘chirilgan, faqat matn saqlangan",
    "market": "Dastur hisobi: talab va taklif formulalari savoldan olingan, AI ishlatilmagan",
    "practice": "O‘quv masalalari: raqamlar shartli, yechimlarni dastur hisoblagan",
    "chat": "AI javobi: manbasiz, raqam va faktlar tekshirilmagan",
}
ANSWER_EXCERPTS = "Hujjat parchalari:"
ANSWER_DELETED_DOC = "hujjat o‘chirilgan"
ANSWER_OK = "Tekshiruv: havolalar berilgan manbalarga mos, raqamlar manbalarda bor."
