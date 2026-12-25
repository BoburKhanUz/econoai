"""Curated knowledge base of econometric methods for the methodology assistant (A5).

Each method has an Uzbek description, the data it needs and at least one methodological reference whose DOI
was verified on Crossref (2026-12-19). `tool` names the EconoAI analysis tool that computes it, or None when
the method is not implemented here yet (the UI then says so instead of pretending to run it, rule 5).
The LLM may only *choose* methods by id; descriptions and references come from this table, never from it.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class MethodRef:
    citation: str
    doi: str

    @property
    def url(self) -> str:
        return f"https://doi.org/{self.doi}"


@dataclass(frozen=True)
class Method:
    id: str
    name_uz: str
    when_uz: str
    data_uz: str
    tool: str | None
    refs: tuple[MethodRef, ...]

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name_uz,
            "when": self.when_uz,
            "data": self.data_uz,
            "tool": self.tool,
            "available": self.tool is not None,
            "refs": [{"citation": r.citation, "doi": r.doi, "url": r.url} for r in self.refs],
        }


WHITE_1980 = MethodRef(
    "White, H. (1980). A heteroskedasticity-consistent covariance matrix estimator and a direct test for "
    "heteroskedasticity. Econometrica, 48(4), 817–838.",
    "10.2307/1912934",
)
HAUSMAN_1978 = MethodRef(
    "Hausman, J. A. (1978). Specification tests in econometrics. Econometrica, 46(6), 1251–1271.",
    "10.2307/1913827",
)
MUNDLAK_1978 = MethodRef(
    "Mundlak, Y. (1978). On the pooling of time series and cross section data. Econometrica, 46(1), 69–85.",
    "10.2307/1913646",
)
BALTAGI_2021 = MethodRef(
    "Baltagi, B. H. (2021). Econometric analysis of panel data (6th ed.). Springer.",
    "10.1007/978-3-030-53953-5",
)

METHODS: dict[str, Method] = {
    m.id: m
    for m in [
        Method(
            "descriptive_correlation",
            "Tavsifiy statistika va korrelyatsiya tahlili",
            "Tadqiqotning birinchi bosqichi: o‘zgaruvchilarning taqsimoti va juft bog‘liqligini ko‘rish. "
            "Korrelyatsiya sababiyatni isbotlamaydi.",
            "Har qanday sonli ustunlar (kesim, vaqt qatori yoki panel).",
            "correlation",
            (
                MethodRef(
                    "Pearson, K. (1895). Note on regression and inheritance in the case of two parents. "
                    "Proceedings of the Royal Society of London, 58, 240–242.",
                    "10.1098/rspl.1895.0041",
                ),
                MethodRef(
                    "Spearman, C. (1904). The proof and measurement of association between two things. "
                    "The American Journal of Psychology, 15(1), 72–101.",
                    "10.2307/1412159",
                ),
            ),
        ),
        Method(
            "ols_robust",
            "Ko‘p omilli chiziqli regressiya (OLS, robust standart xatolar)",
            "Bitta natija o‘zgaruvchisiga bir nechta omilning ta’sirini baholash; heteroskedastiklikka "
            "chidamli (HC) standart xatolar bilan.",
            "Kesim yoki vaqt qatori; kuzatuvlar soni regressorlardan ancha ko‘p bo‘lishi kerak.",
            "ols",
            (WHITE_1980,),
        ),
        Method(
            "panel_fe_re",
            "Panel regressiya: fixed effects, random effects va Hausman testi",
            "Bir nechta hudud/firma/mamlakatni bir necha yil davomida kuzatganda: kuzatilmaydigan obyekt "
            "xususiyatlarini nazorat qilish; FE va RE orasidan Hausman testi bilan tanlash.",
            "Panel: obyekt (hudud, firma) va vaqt (yil) ustunlari bilan uzun formatdagi jadval.",
            "panel",
            (HAUSMAN_1978, MUNDLAK_1978, BALTAGI_2021),
        ),
        Method(
            "arima_ets",
            "Vaqt qatorini prognozlash (ARIMA / eksponensial tekislash)",
            "Ko‘rsatkichning kelgusi qiymatlarini ishonch oralig‘i bilan prognozlash.",
            "Bitta ko‘rsatkichning muntazam vaqt qatori (kamida 10–15 kuzatuv).",
            "forecast",
            (
                MethodRef(
                    "Hyndman, R. J., & Khandakar, Y. (2008). Automatic time series forecasting: the forecast "
                    "package for R. Journal of Statistical Software, 27(3).",
                    "10.18637/jss.v027.i03",
                ),
                MethodRef(
                    "Hyndman, R. J., Koehler, A. B., Snyder, R. D., & Grose, S. (2002). A state space "
                    "framework for automatic forecasting using exponential smoothing methods. "
                    "International Journal of Forecasting, 18(3), 439–454.",
                    "10.1016/S0169-2070(01)00110-8",
                ),
                MethodRef(  # ARIMA d is chosen with ADF and KPSS (B-04)
                    "Kwiatkowski, D., Phillips, P. C. B., Schmidt, P., & Shin, Y. (1992). Testing the null "
                    "hypothesis of stationarity against the alternative of a unit root. Journal of "
                    "Econometrics, 54(1–3), 159–178.",
                    "10.1016/0304-4076(92)90104-Y",
                ),
            ),
        ),
        Method(
            "unit_root",
            "Birlik ildiz (statsionarlik) testi — Dickey–Fuller",
            "Vaqt qatori regressiyasidan oldin: qator statsionarmi yoki farqlash kerakmi — soxta regressiya "
            "xavfini kamaytirish.",
            "Har bir ko‘rsatkichning vaqt qatori (kamida 10 kuzatuv).",
            "unit_root",
            (
                MethodRef(
                    "Dickey, D. A., & Fuller, W. A. (1979). Distribution of the estimators for "
                    "autoregressive time series with a unit root. Journal of the American "
                    "Statistical Association, 74(366a), 427–431.",
                    "10.1080/01621459.1979.10482531",
                ),
            ),
        ),
        Method(
            "cointegration",
            "Kointegratsiya va xatoni tuzatish modeli (Engle–Granger, Johansen)",
            "Nostatsionar ko‘rsatkichlar orasida uzoq muddatli muvozanat bog‘liqligini tekshirish. EconoAI "
            "Johansen testini (trace va max-eigenvalue, kritik qiymatlar, rang; vosita cointegration) va "
            "ikki qator uchun Engle–Granger ikki bosqichli testini (vosita engle_granger) hisoblaydi; xatoni "
            "tuzatish modeli (ECM/VECM) hozircha yo‘q.",
            "Bir xil tartibda integrallashgan (odatda I(1)) bir nechta vaqt qatori.",
            "cointegration",
            (
                MethodRef(
                    "Engle, R. F., & Granger, C. W. J. (1987). Co-integration and error correction: "
                    "representation, estimation, and testing. Econometrica, 55(2), 251–276.",
                    "10.2307/1913236",
                ),
                MethodRef(
                    "Johansen, S. (1988). Statistical analysis of cointegration vectors. Journal of Economic "
                    "Dynamics and Control, 12(2–3), 231–254.",
                    "10.1016/0165-1889(88)90041-3",
                ),
            ),
        ),
        Method(
            "granger_var",
            "VAR modeli va Granger sababiyat testi",
            "Bir nechta makro ko‘rsatkichning o‘zaro dinamik ta’sirini va qaysi biri boshqasini "
            "oldindan bashorat qilishini o‘rganish. EconoAI ikki qator orasidagi Granger F testini "
            "(ikkala yo‘nalishda), 2–6 qatorli VAR modelini (lag tanlash, barqarorlik), "
            "ortogonallashtirilgan impuls javoblarini (IRF) va prognoz xatosi dispersiyasi "
            "dekompozitsiyasini (FEVD) hisoblaydi.",
            "Statsionar (yoki farqlangan) ikki vaqt qatori, yetarlicha uzun.",
            "granger",
            (
                MethodRef(
                    "Granger, C. W. J. (1969). Investigating causal relations by econometric models and "
                    "cross-spectral methods. Econometrica, 37(3), 424–438.",
                    "10.2307/1912791",
                ),
                MethodRef(
                    "Sims, C. A. (1980). Macroeconomics and reality. Econometrica, 48(1), 1–48.",
                    "10.2307/1912017",
                ),
            ),
        ),
        Method(
            "difference_in_differences",
            "Farqlar farqi (difference-in-differences) — siyosat ta’sirini baholash",
            "Islohot yoki dastur ta’sirini uni qo‘llagan va qo‘llamagan guruhlarni oldin/keyin solishtirib "
            "baholash. EconoAI klassik 2×2 va ikki yo‘nalishli fixed effects ko‘rinishini (obyekt bo‘yicha "
            "klasterlangan standart xatolar, guruh o‘rtachalari, parallel trendlar tekshiruvi) hisoblaydi; "
            "bosqichma-bosqich joriy etish uchun Callaway–Sant’Anna usuli hozircha yo‘q.",
            "Panel: obyekt, vaqt, tajriba guruhi belgisi (0/1) va siyosatdan keyingi davr belgisi yoki "
            "siyosat boshlangan yil.",
            "did",
            (
                MethodRef(
                    "Bertrand, M., Duflo, E., & Mullainathan, S. (2004). How much should we trust "
                    "differences-in-differences estimates? The Quarterly Journal of Economics, 119(1), "
                    "249–275.",
                    "10.1162/003355304772839588",
                ),
                MethodRef(
                    "Goodman-Bacon, A. (2021). Difference-in-differences with variation in treatment timing. "
                    "Journal of Econometrics, 225(2), 254–277.",
                    "10.1016/j.jeconom.2021.03.014",
                ),
                MethodRef(
                    "Callaway, B., & Sant’Anna, P. H. C. (2021). Difference-in-differences with multiple "
                    "time periods. Journal of Econometrics, 225(2), 200–230.",
                    "10.1016/j.jeconom.2020.12.001",
                ),
            ),
        ),
    ]
}


def catalog_for_prompt() -> str:
    lines = []
    for m in METHODS.values():
        tool = f"EconoAI vositasi: {m.tool}" if m.tool else "EconoAI da hozircha yo‘q"
        lines.append(f"- {m.id}: {m.name_uz}. Qachon: {m.when_uz} Ma’lumot: {m.data_uz} ({tool})")
    return "\n".join(lines)
