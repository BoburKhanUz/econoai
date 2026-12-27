"""Interpretation checks added after the 2026-12-24 real-model probe
(docs/audit/logs/2026-12-24-regress-911c445):

1. one H0 with two opposite verdicts in one sentence (VAR text), and LaTeX leftovers such as «$t-1$»;
2. the time unit: annual data described in months or quarters (IRF texts);
3. a Johansen conclusion stated without the warning that undermines it (stationary levels);
4. a concrete correction («fix») in every finding, sent back in the one automatic rewrite (demo panel text).

Texts marked "real model" are copied from the logs of that probe and of the demo run; the data are simulated
with fixed seeds (tests only, rule 6).
"""

import numpy as np
import pandas as pd
import pytest

from app.analysis.assistant import guidance_for_prompt, interpret_messages
from app.analysis.claims import (
    SAME_H0_TWICE,
    SELF_CONTRADICTION,
    WARNING_IGNORED,
    check_claims,
    undermining_notes,
    warning_notes,
)
from app.analysis.numbers import check_numbers
from app.analysis.periods import Period, analysed_columns, detect_period
from app.analysis.tools import run_tool
from app.analysis.types import AnalysisResult, Table, result_numbers
from app.research.rewrite import problems

VAR = AnalysisResult(tool="var", summary={"stability": "barqaror", "max_modulus": 0.618})
IRF = AnalysisResult(tool="irf", summary={"stability": "barqaror", "max_modulus": 0.618})
ANNUAL = Period(unit="yil", column="year", first="1992", last="2025")


def claims_of(text: str, r: AnalysisResult, **kw) -> list[tuple[str, str]]:
    return [(c["subject"], c["claim"]) for c in check_claims(text, r, **kw).contradictions]


def h0_claims(text: str) -> list[tuple[str, str]]:
    """Self-contradiction findings only (the bare result here has no tables, so a named test such as
    Breusch–Pagan is also reported as absent from the result — section 5)."""
    return [x for x in claims_of(text, VAR) if x[0] == "H0 xulosasi"]


# --- 1. one H0, two verdicts --------------------------------------------------------------------------------

VAR_3B = (  # real model, VAR interpretation, probe 3b (develop 911c445)
    "Natija, YaIM real o‘sishi (imf_NGDP_RPCH) ning 1-farq uchun ADF p-qiymati 0.666148 bo‘lib, H0: birlik "
    "ildiz rad etilmadi, bu natija H0 rad etilmadi degan xulosani beradi. Inflyatsiya (imf_PCPIPCH) ning "
    "1-farq uchun ADF p-qiymati 8.8025e-05 bo‘lib, H0: birlik ildiz rad etilmadi, bu natija H0 rad etildi "
    "degan xulosani beradi."
)


def test_real_model_two_verdicts_for_one_h0_are_flagged_with_the_right_one():
    found = [c for c in check_claims(VAR_3B, VAR).contradictions if c["subject"] == "H0 xulosasi"]
    assert [(c["subject"], c["claim"]) for c in found] == [("H0 xulosasi", SELF_CONTRADICTION)]
    assert found[0]["sentence"].startswith("Inflyatsiya (imf_PCPIPCH)")
    assert found[0]["computed"] == "matndagi p = 8.8025e-05 < 0.05: H0 rad etiladi"
    assert "gipotezaning o‘zini yozing" in found[0]["fix"]


@pytest.mark.parametrize(
    "text",
    [
        # different ranks, tests, series or forms in one sentence: not one H0
        "Trace testi bo‘yicha r ≤ 0 uchun H0 rad etildi, r ≤ 1 uchun esa H0 rad etilmadi.",
        "YaIM darajada H0 rad etilmadi, inflyatsiyada H0 rad etildi.",
        "Breusch–Pagan: H0 rad etilmadi; Ljung–Box: H0 rad etildi.",
        "Ikkala test ham H0 ni rad etdi, lekin KPSS testi rad etmadi.",
        "imf_NGDP_RPCH uchun H0 rad etilmadi, imf_PCPIPCH uchun rad etildi.",
        "ADF testi darajada H0 ni rad etmadi, 1-farqda esa rad etdi.",
        # the rule itself (conditional)
        "p < 0.05 bo‘lsa H0 rad etiladi, aks holda H0 rad etilmaydi.",
        # real model, Johansen probe 3a: two sentences, one verdict each
        "Trace testi bo'yicha H0 rad etildi, chunki statistik qiymat 229.313, 5% kritik qiymati 15.4943 dan "
        "yuqori. Max-eigenvalue testi ham H0 ni rad etdi.",
        # the correct form of the flagged sentence
        "ADF: H0 (birlik ildiz bor) rad etildi (p = 8.80e-05): qator statsionar.",
    ],
)
def test_verdicts_about_different_h0s_or_one_verdict_are_not_flagged(text):
    assert h0_claims(text) == []


@pytest.mark.parametrize(
    "text",
    ["H0 rad etilmadi, ya’ni H0 rad etildi.", "Granger testi bo‘yicha H0 rad etildi va rad etilmadi."],
)
def test_two_verdicts_tied_to_one_h0_are_flagged(text):
    assert h0_claims(text) == [("H0 xulosasi", SELF_CONTRADICTION)]


def test_self_contradiction_is_found_without_any_computed_fact():
    # describe has no tests or coefficients; the sentence still contradicts itself
    r = AnalysisResult(tool="describe")
    report = check_claims("H0 rad etilmadi, demak H0 rad etildi.", r)
    assert report.checked == 1 and len(report.contradictions) == 1
    assert check_claims("H0 rad etildi.", r).as_dict() == {"checked": 0, "contradictions": []}


def test_latex_lag_leftovers_are_read_as_plain_text():
    # real model, VAR probe 3b: «$t-1$» must neither hide a claim nor become an unverified number
    text = (
        "Koeffitsiyentlar tahlilida, YaIM real o‘sishi (imf_NGDP_RPCH) uchun $t-1$ bosqichdagi o‘z qiymati "
        "(-0.6848) va Inflyatsiya (imf_PCPIPCH) ning $t-2$ qiymati (-0.0042) 5% darajada ahamiyatli."
    )
    check = check_numbers(text, [-0.684812, -0.00423])
    assert check.unverified == [] and "-0.6848" not in check.unverified
    latex_verdicts = "ADF p = $8.8025e-05$: $H_0$ rad etilmadi, $\\text{bu natija}$ H0 rad etildi."
    assert h0_claims(latex_verdicts) == [("H0 xulosasi", SELF_CONTRADICTION)]


# --- 2. time unit -------------------------------------------------------------------------------------------

IRF_3B = (  # real model, IRF interpretation on annual IMF data, probe 3b
    "Inflyatsiyadagi kutilmagan zarba (All Items (imf_PCPIPCH)) YaIM real o'sishiga (imf_NGDP_RPCH) 3 "
    "yilgacha ta'sir qiladi. Birinchi oyda (qadam 0) javob -0.205774 ga teng bo'ladi, bu esa zarba ta'siri "
    "boshlanishini bildiradi. Ikkinchi oyda ta'sir 0.106087 ga ko'tariladi. Uchinchi oyda ta'sir -0.0477434 "
    "ga tushib, keyingi "
    "davrlarda (3-10 oy) ta'sir miqdori kichik va o'zgaruvchan bo'ladi."
)
IRF_3A = (  # real model, probe 3a
    "Birinchi chorakda ta’sir -0.205774 ga yetib, bu darajadagi o‘zgarish boshqa davrlarda sezilarli "
    "darajada o‘zgarib turadi. Keyingi choraklarda ta’sir asta-sekin kamayib, 10 chorakgacha -0.000448783 "
    "gacha tushadi."
)
QUESTION = "Inflyatsiyadagi kutilmagan zarba YaIM real o‘sishiga necha yil va qanday ta’sir qiladi?"


def test_real_model_months_and_quarters_on_annual_data_are_flagged_once_per_unit():
    found = check_claims(IRF_3B, IRF, period=ANNUAL, contexts=[QUESTION]).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("Davr birligi", "davr «oyda» deb atalgan (3 ta gapda)")
    ]
    assert found[0]["computed"] == "ma’lumot yillik (vaqt ustuni «year»: 1992–2025)"
    assert found[0]["sentence"].startswith("Birinchi oyda") and "«yil»" in found[0]["fix"]
    assert claims_of(IRF_3A, IRF, period=ANNUAL) == [
        ("Davr birligi", "davr «chorakda» deb atalgan (2 ta gapda)")
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Zarbadan keyin 1-yilda javob manfiy (-0.205774), 2 yildan keyin so‘nadi.",
        "Chorak asr davomida o‘sish barqaror bo‘lgan.",  # «chorak asr» is a quarter century
        "Oydin xulosa: oyna va oyoq so‘zlari davr emas.",
    ],
)
def test_annual_wording_and_lookalike_words_pass(text):
    assert claims_of(text, IRF, period=ANNUAL) == []


def test_unit_check_is_skipped_without_a_period_or_when_the_question_uses_the_word():
    assert claims_of(IRF_3B, IRF) == []
    assert claims_of(IRF_3B, IRF, period=ANNUAL, contexts=["Oylik ta’sir qanday?"]) == []
    quarterly = Period(unit="chorak", column="davr", first="2015Q1", last="2024Q4")
    assert claims_of(IRF_3A, IRF, period=quarterly) == []
    assert claims_of(IRF_3B, IRF, period=quarterly)[0][0] == "Davr birligi"


def test_detect_period_reads_years_quarters_and_months():
    years = pd.DataFrame({"year": range(1992, 2026), "a": range(34), "b": [None] * 4 + list(range(30))})
    assert detect_period(years, "year") == ANNUAL
    assert detect_period(years, "year", ["a", "b"]) == Period("yil", "year", "1996", "2025")
    gaps = pd.DataFrame({"yil": [2000, 2001, 2003, 2004, 2005]})
    assert detect_period(gaps, "yil").unit == "yil"
    q = pd.DataFrame({"sana": pd.date_range("2015-01-01", periods=12, freq="QS")})
    assert detect_period(q, "sana") == Period("chorak", "sana", "2015Q1", "2017Q4")
    m = pd.DataFrame({"sana": pd.date_range("2020-01-31", periods=8, freq="ME")})
    assert detect_period(m, "sana") == Period("oy", "sana", "2020-01", "2020-08")
    labels = pd.DataFrame({"davr": ["2020Q1", "2020Q2", "2020Q3", "2020Q4"]})
    assert detect_period(labels, "davr").unit == "chorak"
    assert detect_period(pd.DataFrame({"t": [1, 2, 3, 4]}), "t") is None  # row numbers, not years
    assert detect_period(pd.DataFrame({"t": [2000, 2000, 2001]}), "t") is None  # too few periods
    assert detect_period(years, None) is None and detect_period(years, "yoq") is None
    assert analysed_columns({"y": "y", "x": "x"}) == ["y", "x"]
    assert analysed_columns({"columns": ["a", "b"], "time": "year"}) == ["a", "b"]


def test_prompt_names_the_time_unit_and_the_warnings():
    user = interpret_messages(QUESTION, "irf", {"columns": ["a", "b"]}, IRF, period=ANNUAL)[1].content
    assert "Vaqt birligi: ma’lumot yillik (vaqt ustuni «year»: 1992–2025)" in user
    assert "«oy», «chorak», «hafta» demang" in user and "0-qadam" in user
    assert guidance_for_prompt(AnalysisResult(tool="describe")) == ""
    assert "Vaqt birligi" not in interpret_messages("?", "irf", {}, IRF)[1].content


# --- 3. warnings that undermine the Johansen conclusion -----------------------------------------------------


@pytest.fixture(scope="module")
def stationary_level() -> AnalysisResult:
    """A random walk and a stationary series: the tool warns that a stationary level inflates the rank."""
    rng = np.random.default_rng(5)
    n = 34
    df = pd.DataFrame(
        {"year": range(1992, 1992 + n), "g": np.cumsum(rng.normal(size=n)), "p": rng.normal(size=n)}
    )
    r = run_tool("cointegration", df, {"columns": ["g", "p"], "time": "year"})
    assert undermining_notes(r), r.notes  # the tool's own note (vector_ar.py) is recognised
    return r


JOHANSEN_3B = (  # real model, Johansen interpretation, probe 3b (warning not stated as a limit)
    "Johansen testi natijalari bo'yicha, Gross domestic product (GDP) (g) va Consumer price index (CPI) (p) "
    "o'rtasida 1 ta kointegratsion munosabat borligi aniqlandi. Statistik jihatdan, Consumer price index "
    "(CPI) "
    "(p) statsionar bo'lib ko'rsatiladi (ADF p = 2.32e-09). Ushbu natija, bu ikki iqtisodiy ko'rsatkichlar "
    "o'rtasida uzoq muddatli muvozanat mavjudligini ko'rsatadi. Shuningdek, Johansen testi I(1) qatorlarni "
    "nazarda tutadi."
)
JOHANSEN_3A = (  # real model, probe 3a
    "Johansen testiga ko'ra, GDP va CPI o'rtasida birta uzoq muddatli muvozanat (kointegratsiya) mavjudligi "
    "aniqlandi. Diagnostika tahlilida, CPI statsionar ekanligi tasdiqlangan. Ushbu tahlil kichik kuzatuvlar "
    "soni (31) bilan amalga oshirilgan bo'lib, natijani ehtiyotkorlik bilan talqin qilish lozim."
)


def warned(text: str, r: AnalysisResult) -> list[dict]:
    return [c for c in check_claims(text, r).contradictions if c["claim"] == WARNING_IGNORED]


def test_real_model_equilibrium_without_the_stationarity_warning_is_flagged(stationary_level):
    for text in (JOHANSEN_3B, JOHANSEN_3A):
        found = warned(text, stationary_level)
        assert len(found) == 1, text
        assert found[0]["subject"] == "Kointegratsiya (Johansen)"
        assert "darajada statsionar ko‘rinadi" in found[0]["computed"]
        assert "ishonchsiz" in found[0]["fix"]


@pytest.mark.parametrize(
    "text",
    [
        # the warning stated as a limit of the conclusion
        "Trace testi bo‘yicha rang 1. Ammo CPI darajada statsionar ko‘rinadi: statsionar qator rangni sun’iy "
        "oshiradi, shuning uchun uzoq muddatli muvozanat mavjud deb ishonch bilan aytib bo‘lmaydi.",
        "Kointegratsiya aniqlandi. Biroq CPI darajada statsionar, bu Johansen testining I(1) talabi "
        "bajarilmasligini bildiradi va xulosa ishonchsiz.",
        # a hedged or conditional equilibrium sentence is not a claim
        "Uzoq muddatli muvozanat bo‘lishi mumkin, lekin CPI statsionar.",
        "Agar qatorlar I(1) bo‘lsa, kointegratsiya mavjud deyish mumkin edi.",
        # no equilibrium claim at all
        "Trace testi bo‘yicha H0 rad etildi (r ≤ 0).",
    ],
)
def test_equilibrium_with_the_warning_or_without_a_claim_passes(stationary_level, text):
    assert warned(text, stationary_level) == []


def test_without_the_warning_the_same_text_is_not_flagged():
    r = AnalysisResult(
        tool="cointegration", summary={"rank_trace": 1}, notes=["Kritik qiymatlar — MacKinnon."]
    )
    assert undermining_notes(r) == [] and warned(JOHANSEN_3B, r) == []


def test_full_rank_and_i2_notes_also_undermine(stationary_level):
    full = AnalysisResult(
        tool="cointegration",
        notes=[
            "Rang qatorlar soniga teng (2): bu kointegratsiyani emas, qatorlar darajada statsionar ekanini"
        ],
    )
    i2 = AnalysisResult(
        tool="cointegration", notes=["1-farqda ham statsionar bo‘lmasligi mumkin (I(2)?): «g»."]
    )
    assert len(warned("Qatorlar kointegratsiyalangan.", full)) == 1
    assert len(warned("Qatorlar kointegratsiyalangan.", i2)) == 1


def test_warnings_are_given_to_the_model_apart_from_the_result(stationary_level):
    assert all(n in warning_notes(stationary_level) for n in undermining_notes(stationary_level))
    user = interpret_messages("Kointegratsiya bormi?", "cointegration", {}, stationary_level)[1].content
    block = user.split("OGOHLANTIRISHLAR", 1)[1]
    assert "darajada statsionar ko‘rinadi" in block and "qat’iy xulosa qilmang" in block
    # method notes stay in the result only
    assert "MacKinnon" not in block


# --- 4. a concrete correction in every finding --------------------------------------------------------------

COEF_COLUMNS = ["term", "coef", "std_err", "t", "p_value", "ci_low", "ci_high"]


def demo_panel() -> AnalysisResult:
    """The demo panel's chosen FE model: ln_Investitsiya 0.1158 with p = 0.0738517 (2026-12-24 demo run)."""
    fe = [
        ["ln_Investitsiya", 0.1158, 0.064, 1.8, 0.0738517, -0.01, 0.24],
        ["Mehnat_ulushi", 0.4, 0.1, 4, 1e-4, 0, 1],
    ]
    return AnalysisResult(
        tool="panel",
        summary={"preferred_model": "fe", "hausman_p": 1e-6},
        tables=[
            Table(name="coefficients_fe", columns=COEF_COLUMNS, rows=fe),
            Table(name="hausman", columns=["statistic", "df", "p_value"], rows=[[40.0, 2, 1e-6]]),
        ],
    )


def test_real_model_demo_sentence_gets_a_correction_that_itself_passes():
    r = demo_panel()
    text = (
        "Xulosa qilib aytganda, tanlangan model asosida, Investitsiyalar YHMga ijobiy "
        "bog'liqlikni ko'rsatadi."
    )
    found = check_claims(text, r).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("ln_Investitsiya", "ta’sir aniqlangan deb yozilgan")
    ]
    fix = found[0]["fix"]
    assert "yakuniy xulosa gapida ham" in fix and "musbat" in fix and "p = 0.07385" in fix
    example = fix.split("Masalan: «", 1)[1].rsplit("»", 1)[0]
    assert check_claims(example, r).contradictions == []
    assert check_numbers(example, result_numbers(r)).unverified == []
    sent = problems({"claims": {"contradictions": found}}, 0)
    assert sent == [
        f"Bu gap hisob natijasiga zid: «{text}». Unda «ln_Investitsiya» haqida «ta’sir aniqlangan deb "
        "yozilgan» deyilgan, hisob natijasida esa: p = 0.07385 ≥ 0.05: 5% darajada ahamiyatsiz. Gapni hisob "
        "natijasiga mos "
        f"qilib tuzating. {fix}"
    ]


def test_every_finding_carries_a_fix():
    r = demo_panel()
    texts = [
        "ln_Investitsiya koeffitsiyenti 5% darajada ahamiyatli.",
        "Mehnat_ulushi koeffitsiyenti ahamiyatsiz.",
        "Hausman testi bo‘yicha H0 rad etilmadi.",
    ]
    for t in texts:
        found = check_claims(t, r).contradictions
        assert found and all(c.get("fix") for c in found), t


def test_unverified_number_gets_the_nearest_result_value_as_a_hint():
    # real model, VAR probes 3a and 2026-12-25 (before): «p = 2.80e-119» for p = 2.805983720808937e-119 —
    # truncated, not rounded (2.81e-119), so the check is right; the rewrite request names the value to write
    from app.analysis.assistant import _number_hints
    from app.analysis.numbers import nearest

    p = 2.805983720808937e-119
    assert check_numbers("p = 2.80e-119", [p]).unverified == ["2.80e-119"]
    assert check_numbers("p = 2.81e-119", [p]).unverified == []
    assert nearest("2.80e-119", [0.5, p, 3.84e-15]) == p
    assert nearest("42.7", [1.0, 0.0738517]) is None
    r = AnalysisResult(
        tool="var",
        tables=[Table(name="var_coefficients", columns=["term", "p_value"], rows=[["x(t-1)", p]])],
    )
    hints = _number_hints({"unverified": ["2.80e-119", "777"]}, r)
    assert hints == [
        "«2.80e-119» natijada yo‘q; natijadagi eng yaqin qiymat 2.80598e-119 — shu qiymatni yozing "
        "(yaxlitlasangiz, qoidaga ko‘ra yaxlitlang) yoki p-qiymat bo‘lsa «p < 0.001» deb yozing."
    ]


# --- 5. a test the result does not contain ------------------------------------------------------------------

IRF_AFTER_1 = (  # real model, IRF interpretation, 2026-12-25 run on this branch (before the prompt fix)
    "Testlar natijalariga ko'ra:\nADF: H0 (birlik ildiz bor) rad etildi (p = 8.80e-05): qator statsionar.\n"
    "Breusch–Pagan: H0 rad etilmadi: geteroskedastiklik aniqlanmadi.\n"
    "Jarque–Bera: H0 rad etilmadi: normallikdan chetlanish aniqlanmadi."
)


@pytest.fixture(scope="module")
def irf_result() -> AnalysisResult:
    rng = np.random.default_rng(7)
    n = 60
    a, b = np.zeros(n), np.zeros(n)
    for t in range(1, n):
        a[t] = 0.5 * a[t - 1] + rng.normal()
        b[t] = 0.4 * a[t - 1] + 0.3 * b[t - 1] + rng.normal()
    df = pd.DataFrame({"yil": range(1960, 1960 + n), "a": a, "b": b})
    return run_tool("irf", df, {"columns": ["a", "b"], "time": "yil", "impulse": "a", "response": "b"})


def test_real_model_diagnostics_absent_from_the_result_are_flagged(irf_result):
    found = [(c["subject"], c["claim"]) for c in check_claims(IRF_AFTER_1, irf_result).contradictions]
    # the IRF result has an ADF table (stationarity), but no Breusch–Pagan or Jarque–Bera
    assert found == [
        ("Breusch–Pagan", "natijada yo‘q test xulosasi yozilgan"),
        ("Jarque–Bera", "natijada yo‘q test xulosasi yozilgan"),
    ]
    # IRF 3b (develop): «Jarque-Bera testi natijasi bo'yicha normallikdan chetlanish aniqlanmadi.»
    text = (
        "Jarque-Bera testi natijasi bo'yicha normallikdan chetlanish aniqlanmadi. Yangi boshqa "
        "ogohlantirishlar yo'q."
    )
    assert [c["subject"] for c in check_claims(text, irf_result).contradictions] == ["Jarque–Bera"]


def test_named_tests_present_in_the_result_or_given_as_advice_pass(irf_result):
    advice = "Qoldiqlarni Breusch–Pagan va Jarque–Bera testlari bilan tekshirish tavsiya etiladi."
    assert check_claims(advice, irf_result).contradictions == []
    from tests.unit.test_analysis_claims import ols

    text = "Breusch–Pagan: H0 rad etilmadi: geteroskedastiklik aniqlanmadi (p = 0.907)."
    assert check_claims(text, ols()).contradictions == []


JOHANSEN_AFTER_DRAFT = (  # real model, 2026-12-25 run on this branch: first draft (rewritten after a finding)
    "Kointegratsiya vektori mavjud bo'lib, u GDP (g) ga nisbatan CPI (p) ning 0.543535 koeffitsienti bilan "
    "bog'liqligini ko'rsatadi. ADF testlarida, CPI (p) darajadagi ma'lumotlar statsionar (p = 2.323e-09) deb "
    "aniqlandi, ammo GDP (g) darajasi statistik jihatdan statsionar emas (p = 0.355142). Ushbu tahlil kichik "
    "namunaga (31 kuzatuv) asoslangan va ogohlantirilgan deb qayd etilgan. Shu sababli, kointegratsiya "
    "mavjudligi haqida qat'iy xulosa chiqarish imkoniyati cheklangan."
)


def test_vector_report_and_a_limited_conclusion_pass(stationary_level):
    # «Kointegratsiya vektori mavjud» reports the table; the conclusion is limited after the stationarity
    assert warned(JOHANSEN_AFTER_DRAFT, stationary_level) == []
    assert warned("Kointegratsiya vektori mavjud: β1 = (1, 0.5435).", stationary_level) == []
    # a limit without the stationarity is not the warning (probe 3a stays flagged, see above)
    no_stationarity = "Kointegratsiya mavjud. Tanlanma kichik, kointegratsiya xulosasi cheklangan."
    assert len(warned(no_stationarity, stationary_level)) == 1


def test_rules_and_examples_are_sent_only_with_a_result_they_fit(irf_result):
    # 2026-12-25: the model copied rule 10's Breusch–Pagan/Jarque–Bera example into IRF and VAR texts
    from app.analysis.assistant import INTERPRET_PROMPT, interpret_system
    from tests.unit.test_analysis_claims import ols, panel

    irf_system = interpret_system(irf_result, ANNUAL)
    assert "Breusch" not in irf_system and "Jarque" not in irf_system and "preferred_model" not in irf_system
    assert (
        "significant_steps" in irf_system and "Vaqt birligi" in irf_system and "ADF testida H0" in irf_system
    )
    assert "Vaqt birligi" not in interpret_system(irf_result)  # no unit known: no unit rule
    ols_system = interpret_system(ols())
    assert "Breusch–Pagan: H0 rad etilmadi" in ols_system and "5% darajada\n   ahamiyatsiz" in ols_system
    assert "significant_steps" not in ols_system and "ADF" not in ols_system
    assert "preferred_model" in interpret_system(panel())
    for rule in ("preferred_model", "Breusch–Pagan", "significant_steps", "OGOHLANTIRISHLAR", "Vaqt birligi"):
        assert rule in INTERPRET_PROMPT  # the reference prompt keeps every rule
    assert all(len(line) <= 110 for line in INTERPRET_PROMPT.splitlines())


# --- 6. the same H0 with opposite verdicts in two sentences of one paragraph --------------------------------
# DiD interpretation (real model, another branch's run, 2026-12-25): «H0: oldingi davrlarda trendlar bir xil,
# rad etildi» and later «H0 rad etilmadi» for the same pre-trend test. Only those two fragments are quoted;
# the sentences around them are written for the test.

DID = (
    "Parallel trendlar tekshirildi. H0: oldingi davrlarda trendlar bir xil, rad etildi (p = 0.03). "
    "Bu siyosat ta’sirini baholashni qiyinlashtiradi. Shuning uchun H0 rad etilmadi."
)


def same_h0(text: str) -> list[dict]:
    return [c for c in check_claims(text, VAR).contradictions if c["claim"] == SAME_H0_TWICE]


def test_same_h0_stated_both_ways_in_one_paragraph_is_flagged():
    found = same_h0(DID)
    assert len(found) == 1 and found[0]["sentence"] == "Shuning uchun H0 rad etilmadi."
    assert "oldingi davrlarda trendlar bir xil" in found[0]["computed"]
    same_wording = (
        "H0: qoldiqlar normal taqsimlangan, rad etilmadi. Xulosa: H0: qoldiqlar normal taqsimlangan, "
        "rad etildi."
    )
    assert len(same_h0(same_wording)) == 1


@pytest.mark.parametrize(
    "text",
    [
        # different tests, directions, series, ranks or paragraphs
        "ADF testida H0: qatorda birlik ildiz bor, rad etildi (p = 0.001). Granger testida H0 rad etilmadi.",
        "H0: x y ning Granger sababi emas, rad etildi. Teskari yo‘nalishda H0 rad etilmadi.",
        "imf_NGDP_RPCH uchun H0: qatorda birlik ildiz bor, rad etilmadi. imf_PCPIPCH uchun H0: qatorda "
        "birlik "
        "ildiz bor, rad etildi.",
        "Trace testi: H0: kointegratsiya rangi r ≤ 0, rad etildi. H0: kointegratsiya rangi r ≤ 1, "
        "rad etilmadi.",
        "H0: x y ning Granger sababi emas, rad etildi. H0: y x ning Granger sababi emas, rad etilmadi. "
        "Demak H0 rad etilmadi.",
        "H0: oldingi davrlarda trendlar bir xil, rad etildi.\n\nKeyingi tahlilda H0 rad etilmadi.",
        "H0: oldingi davrlarda trendlar bir xil, rad etildi. Breusch–Pagan bo‘yicha H0 rad etilmadi.",
        VAR_3B,  # one sentence with both verdicts: reported once, by the one-sentence check
    ],
)
def test_opposite_verdicts_about_different_h0s_are_not_tied(text):
    assert same_h0(text) == []


# --- 7. Johansen rank tests: the verdict for one rank ------------------------------------------------------
# The tables are the computed result of the 2026-12-25 probe (IMF GDP growth and CPI, 1992–2025); the text is
# the real model's interpretation of that result.
JOHANSEN_ROWS = AnalysisResult(
    tool="cointegration",
    summary={"rank_trace": 1, "rank_maxeig": 1, "n_obs": 31},
    tables=[
        Table(
            name="johansen_trace",
            columns=["h0", "eigenvalue", "statistic", "crit_10", "crit_5", "crit_1", "conclusion"],
            rows=[
                ["r ≤ 0", 0.99932, 229.3128, 13.4294, 15.4943, 19.9349, "H0 rad etildi"],
                ["r ≤ 1", 0.10426, 3.41309, 2.7055, 3.8415, 6.6349, "H0 rad etilmadi"],
            ],
        ),
        Table(
            name="johansen_maxeig",
            columns=["h0", "eigenvalue", "statistic", "crit_10", "crit_5", "crit_1", "conclusion"],
            rows=[
                ["r = 0", 0.99932, 225.8997, 12.2971, 14.2639, 18.52, "H0 rad etildi"],
                ["r = 1", 0.10426, 3.41309, 2.7055, 3.8415, 6.6349, "H0 rad etilmadi"],
            ],
        ),
    ],
)
# real model, 2026-12-25 probe on this branch (coint #2, final text, first two paragraphs)
JOHANSEN_PROBE_2 = (
    "Johansen trace testi bo'yicha, H0: kointegratsiya rangi r dan oshmaydi (r <= 0) hipotezasi, p < 0.05 "
    "bo'lganligi sababli rad etildi. Biroq, max-eigenvalue testi bo'yicha H0: kointegratsiya rangi r = 0 "
    "hipotezasi rad etildi, shu jumladan r=1 uchun H0 rad etilmadi.\n\n"
    "Statistik ahamiyat bo'yicha, johansen trace testi uchun H0: kointegratsiya rangi r dan oshmaydi "
    "(r <= 0) ga p < 0.05 bo'lganligi tufayli H0 rad etildi. Ammo, Johansen max-eigenvalue testi uchun H0: "
    "kointegratsiya rangi r = 0 ga p > 0.05 bo'lganligi sababli H0 rad etilmadi."
)


def johansen(text: str) -> list[dict]:
    return [
        c for c in check_claims(text, JOHANSEN_ROWS).contradictions if c["subject"].startswith("Johansen ")
    ]


def test_a_wrong_johansen_rank_verdict_is_flagged():
    found = johansen(JOHANSEN_PROBE_2)
    assert [(c["subject"], c["claim"]) for c in found] == [
        ("Johansen max-eigenvalue (r = 0)", "H0 rad etilmadi deb yozilgan")
    ]
    assert found[0]["computed"] == "statistika 225.9 > 5% kritik qiymat 14.26: H0 rad etildi"
    assert found[0]["fix"] == "max-eigenvalue testi uchun «H0: r = 0» bo‘yicha «H0 rad etildi» deb yozing."
    assert len(johansen("Trace testida H0: r ≤ 1 rad etildi.")) == 1


@pytest.mark.parametrize(
    "text",
    [
        "Trace testi bo'yicha, H0: r <= 0 rad etildi, chunki statistik qiymat 229.313, bu 5% kritik qiymat "
        "13.4294 dan katta.",  # real model (coint #1)
        "Max-eigenvalue testi ham shu xulosani tasdiqladi, chunki H0: r = 0 rad etildi.",  # real model
        "Trace va max-eigenvalue testlarida H0: r = 0 rad etilmadi.",  # two tests named: not judged
        "Agar H0: r ≤ 1 rad etilsa, trace testi ikki vektorni ko‘rsatadi.",
        "Trace testida H0: r ≤ 2 rad etilmadi.",  # no such row
    ],
)
def test_correct_or_unjudged_johansen_verdicts_pass(text):
    assert johansen(text) == []


def test_a_negated_conclusion_is_not_a_significance_claim():
    # real model, 2026-12-25 panel rewrite (old feedback, run 2): the sentence says «NOT significant»
    fe = [
        ["ln_Investitsiya", 0.1158, 0.064, 1.8, 0.0738517, -0.01, 0.24],
        ["Mehnat_ulushi", 0.034, 0.04, 0.8, 0.4204, -0.05, 0.12],
    ]
    r = AnalysisResult(
        tool="panel",
        summary={"preferred_model": "fe"},
        tables=[Table(name="coefficients_fe", columns=COEF_COLUMNS, rows=fe)],
    )
    text = (
        "Xulosa qilib aytganda, tanlangan model asosida, Investitsiyalar va Mehnat ulushi YHMga ahamiyatli "
        "ta'sir ko'rsatmasligi aniqlandi."
    )
    assert check_claims(text, r).contradictions == []
    assert claims_of("Mehnat ulushi YHMga ahamiyatli ta'sir ko'rsatadi.", r) == [
        ("Mehnat_ulushi", "ahamiyatli")
    ]


def test_not_causal_rule_goes_with_regressions_and_correlations_only():
    from app.analysis.assistant import interpret_rules

    def has(tool):
        return any("olib keladi" in r for r in interpret_rules(AnalysisResult(tool=tool)))

    assert has("ols") and has("panel") and has("correlation")
    assert not has("irf") and not has("forecast")
