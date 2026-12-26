"""Interpretation checks for the tools added in PR #76 (Engle–Granger, DiD, FEVD) and for p-values written
with a minus (2026-12-26, docs/audit/2026-12-26-claims-new-tools.md).

Texts marked "real model" are copied from the local model's answers: the 2026-12-25 planner check of the tools
branch (same datasets as here: statsmodels macrodata, annual means of logs, and a synthetic DiD panel with
seed 5), the 2026-12-25 VAR probe (docs/audit/logs/2026-12-25-interpret-checks/) and this branch's probes
(docs/audit/logs/2026-12-26-claims-new-tools/). Texts marked "constructed" are written for one rule each. The
panels are simulated with fixed seeds (tests only, rule 6).
"""

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from app.analysis.claims import (
    FEVD_LARGEST,
    FEVD_SIZE,
    FEVD_WRONG_PAIR,
    FEVD_WRONG_PERIOD,
    NO_COEF_TEST,
    PRE_TREND,
    check_claims,
    result_p_values,
)
from app.analysis.numbers import impossible_probabilities
from app.analysis.tools import run_tool
from app.analysis.types import AnalysisResult, Table, result_numbers


def claims_of(text: str, r: AnalysisResult) -> list[tuple[str, str]]:
    return [(c["subject"], c["claim"]) for c in check_claims(text, r).contradictions]


def macro_frame() -> pd.DataFrame:
    m = sm.datasets.macrodata.load_pandas().data
    a = m.groupby("year")[["realgdp", "realcons", "realinv"]].mean()
    return pd.DataFrame(
        {
            "yil": a.index.astype(int),
            "ln_yaim": np.log(a["realgdp"]).to_numpy(),
            "ln_istemol": np.log(a["realcons"]).to_numpy(),
            "ln_investitsiya": np.log(a["realinv"]).to_numpy(),
        }
    )


def did_frame(seed: int = 5, effect: float = 2.0, pre_slope: float = 0.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(20):
        treated = int(i < 8)
        a = rng.normal(0, 1.5)
        for t in range(2010, 2022):
            post = int(t >= 2015)
            inv = rng.normal(10, 2)
            y = 50 + a + 0.4 * (t - 2010) + 0.3 * inv + effect * treated * post + rng.normal(scale=0.8)
            y += pre_slope * treated * min(t - 2010, 5)
            rows.append(
                {"hudud": f"Hudud_{i:02d}", "yil": t, "tajriba": treated, "keyin": post, "bandlik": y}
            )
    return pd.DataFrame(rows)


DID_PARAMS = {"y": "bandlik", "treated": "tajriba", "treatment_start": 2015, "time": "yil", "entity": "hudud"}


@pytest.fixture(scope="module")
def eg() -> AnalysisResult:
    # the plan of the real runs: ln_yaim ~ ln_istemol, constant; p = 0.1729 (reverse 0.1841): not cointegrated
    return run_tool("engle_granger", macro_frame(), {"y": "ln_yaim", "x": "ln_istemol", "time": "yil"})


@pytest.fixture(scope="module")
def did() -> AnalysisResult:  # δ = 1.537 (p = 1.74e-07); pre-trend p = 0.3256 (not rejected)
    return run_tool("did", did_frame(), DID_PARAMS)


@pytest.fixture(scope="module")
def did_pre() -> AnalysisResult:  # extra treated trend before 2015: the pre-trend test rejects
    return run_tool("did", did_frame(7, pre_slope=0.6), DID_PARAMS)


@pytest.fixture(scope="module")
def did_null() -> AnalysisResult:  # no effect: δ insignificant
    return run_tool("did", did_frame(11, effect=0.0), DID_PARAMS)


def test_fixtures_have_the_verdicts_the_tests_assume(eg, did, did_pre, did_null):
    assert eg.summary["cointegration"] == "aniqlanmadi" and round(eg.summary["p_value"], 4) == 0.1729
    assert [row[7] for row in eg.tables[0].rows] == ["H0 rad etilmadi", "H0 rad etilmadi"]
    assert did.summary["did_p_value"] < 0.05 < did.summary["pre_trend_p_value"]
    assert round(did.summary["did_coef"], 3) == 1.537
    assert did_pre.summary["pre_trend_p_value"] < 0.05
    assert did_null.summary["did_p_value"] >= 0.05


# --- Engle–Granger ------------------------------------------------------------------------------------------

EG_RUN_2 = (  # real model, 2026-12-25 run 2 (Breusch–Pagan and Jarque–Bera are not in the result)
    "Engle-Granger usuli natijalariga ko‘ra, ln_istemol va ln_yaim o‘rtasida kointegratsiya aniqlanmadi. "
    "Binanning natijasi p = 0.1729 bo‘lib, bu 0.05 darajasi bo‘yicha H0 rad etilmadi degani. Qointegratsiya "
    "regressiyasi koeffitsientlari orasidagi bog'liqlikni ko'rsatishi mumkin, ammo bu sababiyat emas. "
    "Statistik test natijalariga ko'ra, ln_yaim va ln_istemol ikkalasi ham birinchi farqda statsionar "
    "hisoblanadi. Diagnostika testlari natijasida Breusch–Pagan: H0 rad etilmadi: geteroskedastiklik "
    "aniqlanmadi. Jarque–Bera: H0 rad etilmadi: normallikdan chetlanish aniqlanmadi."
)
EG_RUN_3 = (  # real model, 2026-12-25 run 3
    "Iste'mol va YaIM o'rtasidagi uzoq muddatli munosabatni tekshirish natijalari shuni ko'rsatadiki, bu "
    "ikkala o'zgaruvchi o'rtasida kointegratsiya aniqlanmadi. Birinchi yo'nalishda, ya'ni ln_yaim ~ "
    "ln_istemol, H0 rad etilmadi (p = 0.1729), bu kointegratsiya yo'qligini tasdiqlaydi. Ikkinchi "
    "yo'nalishda, ln_istemol ~ ln_yaim, ham H0 rad etilmadi (p = 0.1841). Bu natijalar shuni ko'rsatadiki, "
    "ushbu ma'lumotlar bazasi asosida ikkala iqtisodiy ko'rsatkich uzoq muddatda birga harakatlanayotgan "
    "bog'liqlikka ega emas. Kointegratsiya regressiyasi natijasiga ko'ra, ln_istemol ning koeffitsienti "
    "0.9293, va konstanta 1.0105. Ushbu natijalarda statistik ahamiyatga ega bo'lgan koeffitsientlar yo'q."
)


def test_real_model_eg_texts_right_verdicts_pass_and_absent_tests_and_coefficient_significance_are_flagged(
    eg,
):
    assert claims_of(EG_RUN_2, eg) == [
        ("Breusch–Pagan", "natijada yo‘q test xulosasi yozilgan"),
        ("Jarque–Bera", "natijada yo‘q test xulosasi yozilgan"),
    ]
    found = check_claims(EG_RUN_3, eg).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [("Kointegratsiya regressiyasi", NO_COEF_TEST)]
    assert found[0]["sentence"] == "Ushbu natijalarda statistik ahamiyatga ega bo'lgan koeffitsientlar yo'q."
    assert "standart xatolari bu regressiyada noto‘g‘ri" in found[0]["fix"]


@pytest.mark.parametrize(
    ("text", "claim"),
    [  # constructed: the wrong verdict for the computed p = 0.1729
        ("Engle–Granger testi bo‘yicha ln_yaim va ln_istemol o‘rtasida kointegratsiya mavjud.", "bor"),
        ("Qatorlar orasida uzoq muddatli munosabat aniqlandi.", "bor"),
        ("Engle–Granger testida H0 rad etildi (p = 0.1729).", "rad etildi"),
        ("Teskari yo‘nalishda kointegratsiya topildi.", "bor"),
        ("Binanning natijasi p = 0.1841 bo‘lib, H0 rad etildi.", "rad etildi"),  # the reverse row by its p
    ],
)
def test_a_wrong_eg_verdict_is_flagged_with_the_row_and_a_fix(eg, text, claim):
    found = [c for c in check_claims(text, eg).contradictions if c["subject"].startswith("Engle–Granger")]
    assert len(found) == 1 and claim in found[0]["claim"]
    assert "H0 rad etilmadi — kointegratsiya aniqlanmadi" in found[0]["computed"]
    assert found[0]["fix"].endswith("deb yozing.") and "kointegratsiya aniqlanmadi" in found[0]["fix"]


@pytest.mark.parametrize(
    "text",
    [
        # ADF of the levels in an Engle–Granger text: its own p-value, not the test's
        "ln_yaim darajada statsionar emas: H0 rad etilmadi (p = 0.1379), shuning uchun kointegratsiya testi "
        "o‘rinli.",
        "Ikkala qator darajada H0 rad etildi deb bo‘lmaydi, kointegratsiya testi o‘tkazildi.",
        "Kointegratsiya bo‘lishi mumkin, lekin 5% darajada tasdiqlanmadi.",  # hedged
        "Agar p < 0.05 bo‘lsa, kointegratsiya mavjud deb xulosa qilinadi.",  # the rule
        "H0: kointegratsiya yo‘q (qoldiqlarda birlik ildiz bor).",  # the H0 wording
        "Kointegratsiya regressiyasi koeffitsientlarining standart xatolari bu regressiyada noto‘g‘ri, "
        "shuning uchun ularning ahamiyati ko‘rsatilmaydi.",  # the note itself
        "ln_istemol koeffitsienti 0.9293: uzoq muddatli munosabat shaklini ko‘rsatadi.",
    ],
)
def test_right_or_unjudged_eg_sentences_pass(eg, text):
    assert claims_of(text, eg) == []


def test_eg_directions_that_disagree_are_judged_only_when_the_row_is_known():
    rows = [  # constructed: main direction cointegrated, reverse not
        ["y ~ x", -3.9, 0.021, 1, -4.1, -3.46, -3.13, "H0 rad etildi"],
        ["x ~ y", -2.9, 0.15, 1, -4.1, -3.46, -3.13, "H0 rad etilmadi"],
    ]
    r = AnalysisResult(
        tool="engle_granger",
        summary={"p_value": 0.021, "cointegration": "aniqlandi"},
        tables=[
            Table(
                name="engle_granger",
                columns=[
                    "direction",
                    "statistic",
                    "p_value",
                    "lags",
                    "crit_1",
                    "crit_5",
                    "crit_10",
                    "conclusion",
                ],
                rows=rows,
            )
        ],
    )
    assert claims_of("Kointegratsiya aniqlanmadi.", r) == []  # which direction? not judged
    assert claims_of("Teskari yo‘nalishda kointegratsiya aniqlanmadi.", r) == []
    assert claims_of("y ~ x yo‘nalishida kointegratsiya aniqlanmadi.", r) == [
        ("Engle–Granger (y ~ x)", "kointegratsiya yo‘q deb yozilgan")
    ]
    assert claims_of("Teskari yo‘nalishda kointegratsiya aniqlandi (p = 0.15).", r) == [
        ("Engle–Granger (x ~ y)", "kointegratsiya bor deb yozilgan")
    ]


# --- DiD ----------------------------------------------------------------------------------------------------

DID_RUN_4 = (  # real model, 2026-12-25 run 4 (right)
    "2015 yildan boshlab tajriba hududlarida joriy etilgan islohot bandlikka 1.537 o'zgarish keltirgan. Bu "
    "natija statistik jihatdan ahamiyatli bo'lib, p = 1.742e-07. Bu koeffitsiyent siyosatdan keyin tajriba "
    "guruhidagi natijaning nazorat guruhiga nisbatan shuncha o'zgarganligini ko'rsatadi. Oldingi davrlar "
    "tahlilida (parallel trendlar tekshiruvi) H0: oldingi davrlarda trendlar bir xil rad etilmadi, ya'ni "
    "oldingi davrlarda farqli trend aniqlanmadi. Modelda faqat obyektlar bo'yicha klasterlangan standart "
    "xatolar ishlatilgan. Eslatma: Korrelyatsiya sababiyatni isbotlamaydi."
)
DID_RUN_5 = (  # real model, 2026-12-25 run 5: the pre-trend H0 stated rejected (p = 0.3256), then kept
    "Siyosatdan keyin tajriba guruhidagi hududlarda bandlik nazorat guruhiga nisbatan oshgan. Farqlar farqi "
    "koeffitsiyenti 1.537, bu qiymat 5% darajada statistik ahamiyatga ega. H0: oldingi davrlarda trendlar "
    "bir xil, rad etildi. Oldingi davrlarda farqli trendlar aniqlanmagan: H0 rad etilmadi. Model tanlangan "
    "model asosida ko'rsatilganda, natija yuqori darajada ma'lum bir bog'liqlikni ko'rsatadi. Natija uchun "
    "qo'shimcha ogohlantirishlar mavjud bo'lib, ularda bu natijani siyosatning sababiy ta'siri deb talqin "
    "qilish faqat parallel trendlar farazi bajarilganda o'rinli ekanligi aytilgan."
)


def test_real_model_did_pre_trend_verdict_is_judged_against_the_table(did):
    assert claims_of(DID_RUN_4, did) == []
    found = check_claims(DID_RUN_5, did).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [(PRE_TREND, "H0 rad etildi")]
    assert found[0]["sentence"] == "H0: oldingi davrlarda trendlar bir xil, rad etildi."
    assert found[0]["computed"] == "H0 rad etilmadi (p = 0.3256)"
    assert "farqli trend aniqlanmadi, lekin bu parallel trendlarni isbotlamaydi" in found[0]["fix"]


DID_BEFORE_1 = (  # real model, 2026-12-26 before-run on develop (did1): first draft; the rewrite kept it
    "2015-yilda islohotlar boshlanganidan keyin bandlikka ta'sirni baholash natijasi shuni ko'rsatadiki, "
    "farqlar-farqi modeldagi koeffitsient qiymati 1.53747. Bu natija 0.95 ishonch darajasida 1.13418 va "
    "1.94077 oralig'ida joylashgan. Test p-qiymati 1.742e-07 bo'lgani sababli, H0: oldingi davrlarda "
    "trendlar bir xil rad etildi. Bu natija siyosatdan keyin tajriba guruhida bandlikning nazorat guruhiga "
    "nisbatan ko'proq o'zgarishini anglatadi. Modelda parallel trendlar tekshiruvi o'tkazilgan va H0: "
    "oldingi davrlarda trendlar bir xil rad etilmadi. Eslatma sifatida, bu hisoblangan ta'sir siyosatning "
    "sababiy ta'siri deb talqin qilinishi uchun parallel trendlar farazining bajarilishi kerak, ammo bu "
    "faqatgina shu model bilan isbotlanmaydi."
)


def test_real_model_pre_trend_verdict_with_the_effect_p_value_is_named_not_the_right_sentence(did):
    # develop flagged the pair (quoting the right «… rad etilmadi» sentence) and the rewrite kept the wrong
    # one; now the table verdict names the wrong sentence and the pair finding is dropped
    found = check_claims(DID_BEFORE_1, did).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [(PRE_TREND, "H0 rad etildi")]
    assert found[0]["sentence"].startswith("Test p-qiymati 1.742e-07 bo'lgani sababli")
    assert found[0]["fix"].startswith("Oldingi davr trend testi uchun «H0 rad etilmadi (p = 0.3256)»")


@pytest.mark.parametrize(
    "text",
    [  # constructed: the pre-trend test rejects, the text says the trends were parallel
        "Parallel trendlar sharti bajarilgan.",
        "Oldingi davrlarda farqli trend aniqlanmadi, shuning uchun δ siyosat ta’sirini ko‘rsatadi.",
        "Parallel trendlar testi bo‘yicha H0 rad etilmadi.",
        "Bundan tashqari, paralel trendlar testi natijasida H0 rad etilmadi.",  # spelling of after-run did1
    ],
)
def test_parallel_trends_stated_against_a_rejecting_pre_trend_test_are_flagged(did_pre, text):
    found = [c for c in check_claims(text, did_pre).contradictions if c["subject"] == PRE_TREND]
    assert len(found) == 1
    assert "parallel trendlar farazi shubhali" in found[0]["fix"]


@pytest.mark.parametrize(
    "text",
    [
        "Parallel trendlar testi H0 ni rad etdi: oldingi davrlarda trendlar farq qiladi, shuning uchun "
        "parallel trendlar farazi shubhali.",
        "δ ni sababiy ta’sir deb talqin qilish parallel trendlar farazi bajarilganda o‘rinli.",  # the note
        "Parallel trendlar sharti bajarilgan bo‘lishi mumkin, lekin test buni rad etadi.",  # hedged
        "Parallel trendlar farazini isbotlab bo‘lmaydi.",
    ],
)
def test_limited_or_conditional_parallel_trend_sentences_pass(did_pre, text):
    assert [c for c in check_claims(text, did_pre).contradictions if c["subject"] == PRE_TREND] == []


def test_a_differential_trend_stated_against_a_non_rejecting_test_is_flagged(did):
    # constructed
    assert claims_of("Oldingi davrlarda farqli trend aniqlandi.", did) == [
        (PRE_TREND, "test xulosasi teskari ifodalangan")
    ]


@pytest.mark.parametrize(
    ("text", "claim"),
    [  # constructed: δ = 1.537 > 0, significant
        (
            "Islohotdan keyin tajriba guruhida bandlik nazorat guruhiga nisbatan kamaygan.",
            "yo‘nalishi teskari",
        ),
        ("Farqlar farqi bahosi δ manfiy: siyosat bandlikni kamaytirgan.", "yo‘nalishi teskari"),
        ("Farqlar farqi bahosi 5% darajada ahamiyatsiz.", "ahamiyatsiz"),
        ("Islohot ta’siri aniqlanmadi.", "ta’sir yo‘q"),
        ("δ ning 95% ishonch oralig‘i nolni o‘z ichiga oladi.", "nolni o‘z ichiga oladi"),
    ],
)
def test_wrong_did_effect_claims_are_flagged(did, text, claim):
    found = check_claims(text, did).contradictions
    assert len(found) == 1 and claim in found[0]["claim"], found
    assert found[0]["fix"]


@pytest.mark.parametrize(
    "text",
    [
        # real model
        "Siyosatdan keyin tajriba guruhidagi hududlarda bandlik nazorat guruhiga nisbatan oshgan.",
        "Farqlar farqi koeffitsiyenti 1.537, bu qiymat 5% darajada statistik ahamiyatga ega.",  # real model
        "δ ning 95% ishonch oralig‘i (1.134; 1.941) nolni o‘z ichiga olmaydi.",
        # a raw change of one group, not the comparison
        "Tajriba guruhida bandlik 4.202 ga, nazorat guruhida 2.665 ga oshgan.",
        "Nazorat guruhiga nisbatan kamroq oshgan bo‘lsa ham, farq ahamiyatli.",
        # the treated column is the everyday word «tajriba»: «tajriba guruhida … ahamiyatli» is not about the
        # group dummy (p = 0.573)
        "Siyosatdan keyin tajriba guruhida bandlik ahamiyatli o‘zgargan.",
        "δ ni siyosatning sababiy ta’siri deb talqin qilishga dalil yo‘q, chunki parallel trendlar "
        "isbotlanmaydi.",
        "Bu natija siyosatning sababiy ta’siri ekanligiga dalil yo‘q.",  # a caveat, not «no effect»
    ],
)
def test_right_did_effect_sentences_pass(did, text):
    assert claims_of(text, did) == []


DID_BEFORE_2 = (  # real model, 2026-12-26 before-run on develop (did2, plan with post = «keyin»): first draft
    "Tajriba guruhidagi hududlarda bandlik nazorat guruhiga nisbatan 1.537 ning o'zgarishini ko'rsatdi. Bu "
    "o'zgarishning ishonch chegarasi 1.134 dan 1.941 gacha. Test natijasiga ko'ra, H0: oldingi davrlarda "
    "trendlar bir xil rad etilmadi, ya'ni parallel trendlar farazi bu natija bilan to'liq isbotlanmadi. "
    "Qo'shimcha ma'lumot sifatida, siyosatdan keyin tajriba guruhidagi o'sish nazorat guruhiga nisbatan "
    "1.537 ga teng bo'lgan farqni ko'rsatadi va bu 5% darajada ahamiyatlidir. Modellashda 240 kuzatuv va 20 "
    "klaster ishlatilgan."
)


def test_real_model_did_effect_sentence_is_not_read_as_the_group_dummy():
    # develop read «tajriba guruhidagi o'sish … 5% darajada ahamiyatlidir» (δ, right) as the «tajriba» dummy
    # (p = 0.573); the rewrite then dropped the right sentence. The «keyin» post column is a plain word too.
    r = run_tool("did", did_frame(), {**DID_PARAMS, "treatment_start": None, "post": "keyin"})
    assert {row[0] for row in r.tables[0].rows} >= {"tajriba", "keyin", "farqlar_farqi"}
    assert claims_of(DID_BEFORE_2, r) == []


def test_treated_dummy_is_judged_when_its_coefficient_is_named(did):
    # constructed: the «tajriba» dummy coefficient is insignificant (p = 0.573)
    assert claims_of("tajriba koeffitsiyenti 5% darajada ahamiyatli.", did) == [("tajriba", "ahamiyatli")]


def test_an_insignificant_did_effect_stated_as_a_change_is_flagged(did_null):
    # constructed
    right = "oshgan" if did_null.summary["did_coef"] > 0 else "kamaygan"  # δ = -0.109, p = 0.618
    wrong = "kamaygan" if right == "oshgan" else "oshgan"
    stated = f"Islohotdan keyin tajriba guruhida bandlik nazorat guruhiga nisbatan {right}"
    found = check_claims(stated + ".", did_null).contradictions
    assert [c["claim"] for c in found] == ["ta’sir aniqlangan deb yozilgan"]
    assert "ta’sir statistik jihatdan tasdiqlanmadi" in found[0]["fix"]
    assert claims_of(stated + ", lekin farq 5% darajada ahamiyatsiz.", did_null) == []  # hedged
    # the sign of the estimate is a fact even when it is insignificant
    hedged_wrong = stated.replace(right, wrong) + ", lekin farq 5% darajada ahamiyatsiz."
    assert [c["claim"] for c in check_claims(hedged_wrong, did_null).contradictions] == [
        f"ta’sir yo‘nalishi teskari yozilgan ({wrong})"
    ]


# --- FEVD ---------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def fevd2() -> (
    AnalysisResult
):  # plan of the real run 1: [ln_investitsiya, ln_yaim], 1st differences, 10 periods
    return run_tool(
        "fevd",
        macro_frame(),
        {"columns": ["ln_investitsiya", "ln_yaim"], "time": "yil", "differences": True, "horizon": 10},
    )


@pytest.fixture(scope="module")
def fevd3() -> AnalysisResult:  # plan of the real run 0: three series, VAR(1)
    params = {"columns": ["ln_yaim", "ln_investitsiya", "ln_istemol"], "time": "yil", "lags": 1}
    return run_tool("fevd", macro_frame(), {**params, "differences": True, "horizon": 10})


@pytest.fixture(scope="module")
def fevd3_aic() -> AnalysisResult:  # plan of this branch's real fevd1 runs: three series, lag by AIC
    params = {"columns": ["ln_yaim", "ln_investitsiya", "ln_istemol"], "time": "yil", "lags": None}
    return run_tool("fevd", macro_frame(), {**params, "criterion": "aic", "differences": True, "horizon": 10})


FEVD_RUN_1 = (  # real model, 2026-12-25 run 1
    'Investitsiya zarbasi YaIM o\'zgarishining taxminan 16.74 foizini tushuntiradi. Bu, "ln_investitsiya" '
    "dan \"ln_yaim\" ga yo'naltirilgan zarba ta'sirining birinchi yillik (horizon 10) prognoz xatosi "
    "dispersiyasi "
    'ulushidir. "ln_yaim" zarbasi esa "ln_investitsiya" o\'zgarishining taxminan 14.81 foizini tushuntiradi. '
    "Statistik tahlil shuni ko'rsatadiki, \"ln_investitsiya\" ning zarbasining ta'sirining 10-yil davomidagi "
    "prognoz xatosi dispersiyasining qismi (0.1674) ma'lum bir miqdorga ega."
)
FEVD_RUN_0 = (  # real model, 2026-12-25 run 0 (right)
    "FEVD tahliliga ko‘ra, prognoz xatosi dispersiyasining birinchi davrda (t immediately) birinchi zarbaga "
    "(ln_yaim) 1.00 ulushi, investitsiya zarbasiga 0.00 ulushi va iste'mol zarbasiga 0.00 ulushi to‘g‘ri "
    "keladi. Ikkinchi davrda (horizon = 2) prognoz xatosi dispersiyasining ln_yaim zarbasi bilan 0.78 "
    "ulushi, ln_investitsiya zarbasi bilan 0.04 ulushi va ln_istemol zarbasi bilan 0.18 ulushi to‘g‘ri "
    "keladi. Uch davrda (horizon = 3) esa ln_yaim zarbasi 0.74 ulushi, ln_investitsiya zarbasi 0.03 ulushi "
    "va ln_istemol zarbasi 0.23 ulushi ulushga ega. Barcha davrlarda prognozning asosiy qismi o‘z zarbasi "
    "bilan bog‘liq bo‘ladi."
)


def test_real_model_fevd_shares_quoted_for_the_wrong_pair_are_flagged(fevd2):
    found = [c for c in check_claims(FEVD_RUN_1, fevd2).contradictions if c["subject"].startswith("FEVD")]
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("FEVD (ln_investitsiya → ln_yaim)", f"{FEVD_WRONG_PAIR} («16.74»)"),
        ("FEVD (ln_yaim → ln_investitsiya)", f"{FEVD_WRONG_PAIR} («14.81»)"),
    ]
    assert found[0]["computed"].startswith("16.74 — ln_yaim zarbasining ln_investitsiya prognoz xatosi")
    assert (
        "10-davrda ln_yaim zarbasi ln_investitsiya prognoz xatosi dispersiyasining 0.1674" in found[0]["fix"]
    )


# Real model, 2026-12-26 fraction-percent probe (frac-b fevd2, docs/audit/logs/2026-12-26-fraction-percent/):
# two shocks, one series in each sentence; 7.38%, 16.59% and 16.74% are the YaIM shock's shares in investment.
FEVD_TWO_SHOCKS = (
    "2-yilda investitsiya zarbasi YaIM prognoz xatosi dispersiyasining 7.38% ulushini tashkil etadi, "
    "YaIM zarbasi esa 20.89% ulushini tashkil etadi. 5-yilda investitsiya zarbasi YaIM prognoz xatosi "
    "dispersiyasining 16.59% ulushini tashkil etadi, YaIM zarbasi esa 23.00% ulushini tashkil etadi. "
    "10-yilda investitsiya zarbasi YaIM prognoz xatosi dispersiyasining 16.74% ulushini tashkil etadi, "
    "YaIM zarbasi esa 23.13% ulushini tashkil etadi."
)


@pytest.fixture(scope="module")
def fevd2_aic() -> AnalysisResult:  # plan of the real frac-b fevd2 run
    params = {"columns": ["ln_investitsiya", "ln_yaim"], "time": "yil", "lags": None, "criterion": "aic"}
    return run_tool("fevd", macro_frame(), {**params, "differences": True, "horizon": 10})


def test_real_model_two_shock_sentences_wrong_pair_is_flagged(fevd2_aic):
    found = check_claims(FEVD_TWO_SHOCKS, fevd2_aic).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("FEVD (ln_investitsiya → ln_yaim)", f"{FEVD_WRONG_PAIR} («{t}»)") for t in ("7.38", "16.59", "16.74")
    ]
    assert found[0]["computed"].startswith("7.38 — ln_yaim zarbasining ln_investitsiya prognoz xatosi")


@pytest.mark.parametrize(
    "text",
    [
        # right shares for both shocks
        "2-yilda investitsiya zarbasi YaIM prognoz xatosi dispersiyasining 79.11% ulushini tashkil etadi, "
        "YaIM zarbasi esa 20.89% ulushini tashkil etadi.",
        # shares written before their shocks: whose share is which is not read
        "2-yilda YaIM prognoz xatosi dispersiyasining 7.38% qismini investitsiya zarbasi, 20.89% qismini "
        "YaIM zarbasi tushuntiradi.",
    ],
)
def test_two_shock_sentences_right_or_unread_pass(fevd2_aic, text):
    assert claims_of(text, fevd2_aic) == []


def test_two_shock_sentence_second_clause_is_judged(fevd2_aic):
    text = (
        "2-yilda investitsiya zarbasi YaIM prognoz xatosi dispersiyasining 79.11% ulushini tashkil etadi; "
        "YaIM zarbasi esa 7.38% ulushini tashkil etadi."
    )
    assert claims_of(text, fevd2_aic) == [("FEVD (ln_yaim → ln_yaim)", f"{FEVD_WRONG_PAIR} («7.38»)")]


def test_real_model_coordinated_shocks_are_not_given_one_shock(fevd3_aic):
    # real model, 2026-12-26 two-shock probe (t2 fevd1, first text): 0.05 is the investment shock's share;
    # with only «iste’mol» read as the shock it was flagged as another pair's share
    text = (
        "Beshinchi yildan boshlab (5-yildan keyin) YaIM prognoz xatosi dispersiyasiga investitsiya va "
        "iste'mol zarbalarining ulushlari taxminan 0.05% va 0.19% atrofida saqlanadi."
    )
    assert not [c for c in check_claims(text, fevd3_aic).contradictions if c["subject"].startswith("FEVD")]


def test_real_model_fevd_text_with_right_shares_passes(fevd3):
    assert claims_of(FEVD_RUN_0, fevd3) == []


@pytest.mark.parametrize(
    "text",
    [  # constructed: at the 10th period ln_yaim's own shock has the largest share (0.7225)
        "10-davrda ln_yaim prognoz xatosi dispersiyasining eng katta ulushini ln_istemol zarbasi "
        "tushuntiradi.",
        "Investitsiya zarbasi 10-yilda YaIM o‘zgarishining eng katta qismini tushuntiradi.",
    ],
)
def test_a_wrong_largest_share_is_flagged(fevd3, text):
    found = check_claims(text, fevd3).contradictions
    assert [c["subject"] for c in found] == ["FEVD (ln_yaim, 10-davr)"]
    assert found[0]["claim"].startswith(FEVD_LARGEST)
    assert found[0]["fix"] == (
        "«10-davrda ln_yaim prognoz xatosi dispersiyasining eng katta ulushi (0.7225) ln_yaim zarbasiga "
        "to‘g‘ri keladi» deb yozing."
    )


@pytest.mark.parametrize(
    "text",
    [
        "10-davrda ln_yaim prognoz xatosi dispersiyasining eng katta ulushi o‘z zarbasiga to‘g‘ri keladi.",
        "10-davrda ln_istemol prognoz xatosining asosiy qismini ln_yaim zarbasi tushuntiradi.",  # 0.5307
        # hedged, no period
        "Iste’mol zarbasi ln_yaim o‘zgarishining eng katta qismini tushuntirishi mumkin.",
        "10-davrda iste’mol zarbasi eng katta ulushga ega.",  # which series? not judged
        "Ikkinchi davrda ln_istemol zarbasi ln_yaim prognoz xatosining 0.18 ulushini tushuntiradi.",
    ],
)
def test_right_or_unjudged_fevd_sentences_pass(fevd3, text):
    assert claims_of(text, fevd3) == []


FEVD_BEFORE_1 = (  # real model, 2026-12-26 before-run on develop (fevd1, same plan as run 0)
    "Prognoz xatosi dispersiyasining dekompozitsiyasi natijasi shuni ko‘rsatadiki, investitsiya va iste'mol "
    "zarbalari bilan bog‘liq ulushlar har xil davrlarda farq qiladi. Birinchi yilda (zarba davri) prognoz "
    "xatosi dispersiyasining 3.82% qismi investitsiya va 23.93% qismi iste'mol zarbasi bilan tushuntiriladi. "
    "Ikkinchi yildan keyin, investitsiya zarbasining prognoz xatosi dispersiyasiga ta'siri 3.51% atrofida "
    "bo'ladi. Uchinchi yil va keyingi davrlarda prognoz xatosi dispersiyasi aksariyat hollarda o'zining o'z "
    "zarbasi bilan bog'liq bo'ladi (masalan, 73.56% - 72.26% oralig'ida). Natijalarda statistik ahamiyat "
    "haqida p-qiymatlar keltirilmagan."
)


def test_real_model_fevd_share_of_the_10th_period_quoted_for_the_1st_is_flagged(fevd3):
    found = check_claims(FEVD_BEFORE_1, fevd3).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [("FEVD (1-davr)", f"{FEVD_WRONG_PERIOD} («3.82»)")]
    assert (
        found[0]["computed"]
        == "3.82 — 10-davrdagi ulush (ln_investitsiya zarbasi → ln_yaim); 1-davrda bunday ulush yo‘q"
    )
    # «both investment and consumption shocks»: no series is taken for the response (a wrong-pair finding here
    # was a false positive of an earlier draft)
    assert not [c for c in found if c["claim"].startswith(FEVD_WRONG_PAIR)]


@pytest.mark.parametrize(
    "text",
    [
        "Ikkinchi davrda ln_yaim zarbasi 0.78 ulushga ega.",  # right period (real run 0 wording)
        "Ikkinchi yildan keyin investitsiya zarbasining ulushi 3.51% atrofida.",  # a span: not judged
        "10-davrda ulushlar 72.25% va 23.93%.",
        "1-davrda VAR modulining eng katta qiymati 0.55.",  # not a share
    ],
)
def test_fevd_shares_in_their_period_or_spans_pass(fevd3, text):
    assert [
        c for c in check_claims(text, fevd3).contradictions if c["claim"].startswith(FEVD_WRONG_PERIOD)
    ] == []


FEVD_AFTER_1_REWRITE = (  # real model, 2026-12-26 after-run (fevd1): the kept rewrite, middle sentences
    "1-yilda YaIM zarbasining prognoz xatosiga ta'siri 1.00 ni tashkil etadi. Investitsiya zarbasi 1-yilda "
    "YaIM prognoz xatosini 0.8155 ni tashkil etadi. Iste'mol zarbasi 1-yilda YaIM prognoz xatosini 0.7745 ni "
    "tashkil etadi."
)


def test_real_model_fevd_bare_fractions_of_another_pair_are_flagged(fevd3_aic):
    # the first draft quoted 10th-period shares for period 1; the rewrite took period-1 shares of the other
    # series (0.8155 and 0.7745 are the YaIM shock's shares in investment and consumption)
    found = check_claims(FEVD_AFTER_1_REWRITE, fevd3_aic).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("FEVD (ln_investitsiya → ln_yaim)", f"{FEVD_WRONG_PAIR} («0.8155»)"),
        ("FEVD (ln_istemol → ln_yaim)", f"{FEVD_WRONG_PAIR} («0.7745»)"),
    ]
    assert found[0]["fix"] == (
        "Ulushni to‘g‘ri juftlikka yozing: «1-davrda ln_yaim zarbasi ln_investitsiya prognoz xatosi "
        "dispersiyasining 0.8155 qismini tushuntiradi»."
    )


def test_fevd_period_fix_names_the_same_pair_in_the_named_period(fevd3_aic):
    # real model, 2026-12-26 after-run (fevd1): first draft; 5.51% is the 10th period's share, 0 in period 1
    text = (
        "Investitsiya zarbasi birinchi yildagi (1-yilda) prognoz xatosini 0.06 ni tashkil etadi, ya'ni 5.51% "
        "ulushiga ega."
    )
    found = check_claims(text, fevd3_aic).contradictions
    assert [c["claim"] for c in found] == [f"{FEVD_WRONG_PERIOD} («5.51»)"]
    assert found[0]["fix"].endswith(
        "1-davrda esa ln_investitsiya zarbasi ln_yaim prognoz xatosi dispersiyasining 0 qismini tushuntiradi."
    )


@pytest.mark.parametrize(
    "text",
    [
        "Investitsiya zarbasi 10-yilda YaIM prognoz xatosining 0.0551 qismini tushuntiradi.",  # right pair
        "1-yilda YaIM zarbasining YaIM prognoz xatosiga ta'siri 1.00 ni tashkil etadi.",  # right, own shock
        "Investitsiya zarbasi YaIM o‘zgarishiga ta’sir qiladi, ADF p-qiymati 0.98.",  # one decimal place pair
    ],
)
def test_fevd_bare_fractions_of_the_right_pair_pass(fevd3_aic, text):
    assert [
        c for c in check_claims(text, fevd3_aic).contradictions if c["claim"].startswith(FEVD_WRONG_PAIR)
    ] == []


FEVD_BEFORE_2 = (  # real model, 2026-12-26 before-run on develop (fevd2, same plan as run 1): first sentences
    "Investitsiya zarbalari YaIM o‘zgarishining faqat qisman ta’sirini tushuntiradi. Berilgan natijalarga "
    "ko‘ra, barcha davrlar uchun, YaIM o‘zgarishiga tegishli zarbaning umumiy ta’sirining aksariyati "
    "investitsiya zarbasi bilan bog‘liq bo‘lmagan qismlarda sodir bo‘ladi. Masalan, 1-yilda YaIM zarbasining "
    "faqat 14.81% qismi o‘z zarbasiga tegishli."
)


def test_real_model_fevd_share_called_small_is_flagged(fevd2):
    found = check_claims(FEVD_BEFORE_2, fevd2).contradictions
    # the second sentence (a negation) and the third (right: 0.1481 is YaIM's own share in period 1) pass
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("FEVD (ln_investitsiya → ln_yaim)", f"{FEVD_SIZE} (kichik qism deb yozilgan)")
    ]
    assert found[0]["computed"] == (
        "ln_investitsiya zarbasi ln_yaim prognoz xatosi dispersiyasining barcha davrlarda 0.7687–0.8519 "
        "qismini tushuntiradi"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Investitsiya zarbasi YaIM o‘zgarishining katta qismini tushuntiradi.",
        "YaIM zarbasi investitsiya o‘zgarishining faqat kichik qismini tushuntiradi.",  # 0–0.17
        "Investitsiya zarbasi YaIM o‘zgarishining kichik qismini tushuntirmaydi.",  # negation: not judged
    ],
)
def test_fevd_share_sizes_that_agree_pass(fevd2, text):
    assert claims_of(text, fevd2) == []


# --- p-value written with a minus ---------------------------------------------------------------------------

# real model, 2026-12-25 VAR run (after-var-1): the p-values 0.00953993 and 0.019285 written with a minus
VAR_MINUS = (
    "Shu bilan birga, Consumer price index (CPI) (imf_PCPIPCH) (1-farq) ning o'tgan 1 yilgi qiymati ham "
    "-0.00953993 darajasida ahamiyatli bog'liqlikni ko'rsatadi. CPI (imf_PCPIPCH) tenglamasida, CPI "
    "(imf_PCPIPCH) (1-farq) ning o'tgan 1 yilgi qiymati 2.80598e-119 darajasida juda ahamiyatli. Shuningdek, "
    "CPI (imf_PCPIPCH) (1-farq) ning o'tgan 2 yilgi qiymati -0.019285 darajasida ahamiyatli bo'ladi."
)


def var_result() -> AnalysisResult:
    # constructed table around the p-values of that run (the run kept only the summary): coefficients are
    # placeholders of other magnitudes, one of them negative
    rows = [
        ["imf_NGDP_RPCH", "imf_NGDP_RPCH(t-1)", 0.52, 0.14, 3.6, 0.00109224],
        ["imf_NGDP_RPCH", "imf_PCPIPCH(t-1)", -0.31, 0.11, -2.6, 0.00953993],
        ["imf_PCPIPCH", "imf_PCPIPCH(t-1)", 0.91, 0.02, 23.1, 2.80598e-119],
        ["imf_PCPIPCH", "imf_PCPIPCH(t-2)", 0.27, 0.11, 2.3, 0.019285],
    ]
    return AnalysisResult(
        tool="var",
        summary={"stability": "barqaror", "max_modulus": 0.618},
        tables=[
            Table(
                name="var_coefficients",
                columns=["equation", "term", "coef", "std_err", "t", "p_value"],
                rows=rows,
            )
        ],
    )


def test_real_model_p_values_written_with_a_minus_are_flagged():
    found = check_claims(VAR_MINUS, var_result()).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("p-qiymat", "p-qiymat manfiy yozilgan"),
        ("p-qiymat", "p-qiymat manfiy yozilgan"),
    ]
    assert (
        found[0]["fix"] == "«-0.00953993» o‘rniga «0.00953993» deb yozing: p-qiymat minus bilan yozilmaydi."
    )
    assert found[1]["sentence"].startswith("Shuningdek, CPI")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("p = -0.0095 bo‘lgani uchun H0 rad etildi.", ["-0.0095"]),  # constructed: written as a p-value
        ("p-qiymati −0.0193.", ["−0.0193"]),
        ("p = 1.37, shuning uchun H0 rad etilmadi.", ["1.37"]),  # above 1
        ("imf_PCPIPCH(t-1) koeffitsienti -0.31 (p = 0.00954).", []),  # a negative coefficient of the result
        ("1992-2025 yillar; x(t-1) va x(t-2).", []),
        ("Breusch–Pagan testi – 0.0095 ga teng.", []),  # a dash, not a minus
        ("p = 1, p < 0.05, p = 5% darajada.", []),
        ("Farq -0.01 ga teng.", []),  # one significant digit: may be a rounded difference
    ],
)
def test_impossible_probabilities(text, expected):
    r = var_result()
    found = impossible_probabilities(text, result_p_values(r), result_numbers(r))
    assert [f.token for f in found] == expected


def test_result_p_values_reads_tables_and_summary(did):
    ps = result_p_values(did)
    assert did.summary["did_p_value"] in ps and did.summary["pre_trend_p_value"] in ps
    assert all(0 <= p <= 1 for p in ps)


# --- VAR: one lag coefficient -------------------------------------------------------------------------------

# real model, 2026-12-25 VAR run (after-v2-var-1): four coefficient sentences, all right in that run
VAR_V2 = [
    "Koeffitsiyentlarga e’tibor bersak, GDP (imf_NGDP_RPCH) uchun CPI (imf_PCPIPCH) ning 1 yil oldingi "
    "qiymati (t-1) 5% darajada ahamiyatsiz.",
    "CPI (imf_PCPIPCH) uchun GDP (imf_NGDP_RPCH) ning 1 yil oldingi qiymati (t-1) 5% darajada ahamiyatsiz.",
    "GDP (imf_NGDP_RPCH) ning o‘ziga xos oldingi qiymati (t-1) 5% darajada ahamiyatli.",
    "CPI (imf_PCPIPCH) ning o‘ziga xos oldingi qiymati (t-1) 5% darajada juda ahamiyatli.",
]


def var_v2_result(flip: bool = False) -> AnalysisResult:
    # constructed: the run kept only the summary; p-values with the verdicts the run's text states (or the
    # opposite verdicts, `flip`)
    ps = [0.31, 0.42, 0.003, 1e-50]
    if flip:
        ps = [0.004, 0.01, 0.2, 0.6]
    rows = [
        ["imf_NGDP_RPCH", "imf_PCPIPCH(t-1)", 0.1, 0.1, 1.0, ps[0]],
        ["imf_PCPIPCH", "imf_NGDP_RPCH(t-1)", 0.1, 0.1, 1.0, ps[1]],
        ["imf_NGDP_RPCH", "imf_NGDP_RPCH(t-1)", 0.5, 0.1, 5.0, ps[2]],
        ["imf_PCPIPCH", "imf_PCPIPCH(t-1)", 0.9, 0.01, 90.0, ps[3]],
    ]
    return AnalysisResult(
        tool="var",
        summary={"stability": "barqaror", "max_modulus": 0.6},
        tables=[
            Table(
                name="var_coefficients",
                columns=["equation", "term", "coef", "std_err", "t", "p_value"],
                rows=rows,
            )
        ],
    )


def test_real_model_var_coefficient_sentences_are_judged_by_equation_and_lag():
    assert claims_of(" ".join(VAR_V2), var_v2_result()) == []
    found = check_claims(" ".join(VAR_V2), var_v2_result(flip=True)).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("VAR: imf_NGDP_RPCH tenglamasida imf_PCPIPCH(t-1)", "ahamiyatsiz"),
        ("VAR: imf_PCPIPCH tenglamasida imf_NGDP_RPCH(t-1)", "ahamiyatsiz"),
        ("VAR: imf_NGDP_RPCH tenglamasida imf_NGDP_RPCH(t-1)", "ahamiyatli"),
        ("VAR: imf_PCPIPCH tenglamasida imf_PCPIPCH(t-1)", "ahamiyatli"),
    ]
    assert found[0]["fix"] == (
        "imf_NGDP_RPCH tenglamasidagi imf_PCPIPCH(t-1) koeffitsiyentini «5% darajada ahamiyatli (p = 0.004)» "
        "deb yozing."
    )


@pytest.mark.parametrize(
    "text",
    [
        # real model (after-var-1): the equation named, the same column again as the regressor; right
        "CPI (imf_PCPIPCH) tenglamasida, CPI (imf_PCPIPCH) (1-farq) ning o'tgan 1 yilgi qiymati 2.80598e-119 "
        "darajasida juda ahamiyatli.",
        # real model (after-var-2): which column is the equation? not judged
        "YaIM real o'sishi (imf_NGDP_RPCH) ning Inflyatsiya (imf_PCPIPCH) ning oldingi qiymatiga ta'siri "
        "(t-1) 5% darajada ahamiyatsiz (p = 0.0095).",
        "imf_PCPIPCH(t-1) va imf_PCPIPCH(t-2) koeffitsientlari 5% darajada ahamiyatli.",  # two lags
        "Agar imf_PCPIPCH uchun (t-2) koeffitsienti ahamiyatsiz bo‘lsa, lagni kamaytirish mumkin.",
    ],
)
def test_unjudged_or_right_var_sentences_pass(text):
    assert [
        c for c in check_claims(text, var_result()).contradictions if c["subject"].startswith("VAR")
    ] == []


def test_a_wrong_own_lag_verdict_is_flagged():
    # constructed from the after-var-1 sentence with the verdict turned: p(t-2) = 0.019285 is significant
    text = (
        "CPI (imf_PCPIPCH) tenglamasida, CPI (imf_PCPIPCH) (1-farq) ning o'tgan 2 yilgi qiymati 5% darajada "
        "ahamiyatsiz."
    )
    assert claims_of(text, var_result()) == [
        ("VAR: imf_PCPIPCH tenglamasida imf_PCPIPCH(t-2)", "ahamiyatsiz")
    ]


# --- prompt rules -------------------------------------------------------------------------------------------


def test_tool_rules_are_sent_only_with_their_tool(eg, did, fevd3):
    from app.analysis.assistant import INTERPRET_PROMPT, interpret_system

    systems = {"eg": interpret_system(eg), "did": interpret_system(did), "fevd": interpret_system(fevd3)}
    assert "cointegrating_regression" in systems["eg"] and "pre_trend" not in systems["eg"]
    assert "pre_trend" in systems["did"] and "`impulse`" not in systems["did"]
    assert "`impulse`" in systems["fevd"] and "cointegrating_regression" not in systems["fevd"]
    for rule in ("cointegrating_regression", "pre_trend", "`impulse`"):
        assert rule in INTERPRET_PROMPT
    assert all(len(line) <= 110 for line in INTERPRET_PROMPT.splitlines())


# --- «mavjud emasligi»: a negated «bor» ---------------------------------------------------------------------


def test_cointegration_stated_absent_with_emasligi_is_a_no(eg):
    # real model, 2026-12-26 before-run on develop (eg1): first sentence; flagged as «bor» by an earlier draft
    text = "ln_istemol va ln_yaim o‘rtasida Engle-Granger usulida kointegratsiya mavjud emasligi aniqlandi."
    assert claims_of(text, eg) == []
    cointegrated = AnalysisResult(
        tool="engle_granger",
        tables=[
            Table(
                name="engle_granger",
                columns=[
                    "direction",
                    "statistic",
                    "p_value",
                    "lags",
                    "crit_1",
                    "crit_5",
                    "crit_10",
                    "conclusion",
                ],
                rows=[["y ~ x", -4.0, 0.01, 0, -4.1, -3.46, -3.13, "H0 rad etildi"]],
            )
        ],
    )
    assert claims_of(text, cointegrated) == [("Engle–Granger (y ~ x)", "kointegratsiya yo‘q deb yozilgan")]
    # the Johansen warning rule reads «mavjud emasligi» as a negation too (constructed)
    johansen = AnalysisResult(
        tool="cointegration",
        notes=["Johansen testi I(1) qatorlar uchun; darajada statsionar ko‘rinadi: a."],
    )
    assert claims_of("Qatorlar orasida uzoq muddatli muvozanat mavjud emasligi aniqlandi.", johansen) == []
    assert len(claims_of("Qatorlar orasida uzoq muddatli muvozanat mavjud.", johansen)) == 1
