"""Claim check (N-2, N-5): sentences about computed tests and coefficients against the computation.

The texts marked "real model" are copied from the real local model's answers (overnight probe and the N-2/N-5
baseline, docs/audit/logs/2026-12-21-n2n5-baseline.jsonl); the rest are written to cover one rule each.
"""

import pytest

from app.analysis.claims import INVERTED, check_claims
from app.analysis.diagnostics import BP_NAME, JB_NAME, LB_NAME
from app.analysis.types import AnalysisResult, Table

COEF_COLUMNS = ["term", "coef", "std_err", "t", "p_value", "ci_low", "ci_high"]
DIAG_COLUMNS = ["test", "statistic", "df", "p_value", "conclusion"]


def ols(bp_p=0.907, jb_p=0.982, lb_p=None, inv_p=1.25e-06, labour_p=0.863) -> AnalysisResult:
    diag = [
        [
            BP_NAME,
            0.195,
            2,
            bp_p,
            "H0 rad etildi: geteroskedastiklik bor"
            if bp_p < 0.05
            else "H0 rad etilmadi: geteroskedastiklik aniqlanmadi",
        ],
        [
            JB_NAME,
            0.036,
            2,
            jb_p,
            "H0 rad etildi: qoldiqlar normal taqsimlanmagan"
            if jb_p < 0.05
            else "H0 rad etilmadi: normallikdan chetlanish aniqlanmadi",
        ],
    ]
    if lb_p is not None:
        diag.append(
            [
                LB_NAME,
                12.0,
                3,
                lb_p,
                "H0 rad etildi: qoldiqlarda avtokorrelyatsiya bor"
                if lb_p < 0.05
                else "H0 rad etilmadi: avtokorrelyatsiya aniqlanmadi",
            ]
        )
    return AnalysisResult(
        tool="ols",
        tables=[
            Table(
                name="coefficients",
                columns=COEF_COLUMNS,
                rows=[
                    ["const", 2.13, 3.8, 0.56, 0.585, -6.1, 10.3],
                    ["ln_Investitsiya", 0.8564, 0.10, 8.43, inv_p, 0.64, 1.08],
                    ["Mehnat_ulushi", 0.0089, 0.05, 0.18, labour_p, -0.10, 0.12],
                ],
            ),
            Table(name="diagnostics", columns=DIAG_COLUMNS, rows=diag),
        ],
    )


def panel(hausman_p=3.5e-24, inv_fe_p=0.21) -> AnalysisResult:
    coef = [
        ["ln_Investitsiya", 0.05, 0.04, 1.25, inv_fe_p, -0.03, 0.13],
        ["Mehnat_ulushi", 0.01, 0.01, 1.0, 0.3, 0, 0],
    ]
    pooled = [[r[0], r[1], 0, 0, 1e-9, 0, 0] for r in coef]
    return AnalysisResult(
        tool="panel",
        summary={"preferred_model": "fe", "hausman_p": hausman_p},
        tables=[
            Table(name="coefficients_pooled", columns=COEF_COLUMNS, rows=pooled),
            Table(name="coefficients_fe", columns=COEF_COLUMNS, rows=coef),
            Table(name="hausman", columns=["statistic", "df", "p_value"], rows=[[120.0, 2, hausman_p]]),
        ],
    )


def found(text: str, r: AnalysisResult) -> list[tuple[str, str]]:
    return [(c["subject"], c["claim"]) for c in check_claims(text, r).contradictions]


# --- N-2: test verdicts and H0 wording -------------------------------------------------------------------


def test_real_model_inverted_bp_h0_is_flagged():
    # overnight probe, d93ae82 (BP p = 0.907, H0 not rejected)
    text = (
        "Breusch–Pagan testi bo‘yicha qoldiqlarning gomoskedastik emasligi haqidagi H0 rad etilmadi "
        "(p = 0.907)."
    )
    assert found(text, ols()) == [("Breusch–Pagan", INVERTED)]


def test_real_model_correct_baseline_text_has_no_finding():
    # N-2/N-5 baseline, OLS #1 (real model): every claim matches the computation
    text = (
        "Regressiya modelining umumiy mosligi yuqori, R-kvadrat qiymati 0.9916. "
        "Koeffitsiyentlar jadvali bo'yicha, \"ln_Investitsiya\" ning koeffitsiyenti 0.8564 bo'lib, "
        "bu koeffitsiyent statistik jihatdan juda ahamiyatli (p-qiymati 1.25e-06). "
        'Biroq, "Mehnat_ulushi" koeffitsiyenti 0.0089 bo\'lib, bu koeffitsiyent statistik '
        "jihatdan ahamiyatli emas (p-qiymati 0.8630). Diagnostika testlari shuni ko'rsatadiki, "
        "gomoskedastiklik va normallikning H0 gipotezikalari rad etilmadi. "
        "Shuningdek, Durbin-Watson qiymati 1.15 bo'lganligi sababli, "
        "qoldiqlar avtokorrelyatsiya qilishi mumkin."
    )
    report = check_claims(text, ols())
    assert report.contradictions == []
    assert report.checked >= 3


@pytest.mark.parametrize(
    "text",
    [
        "Breusch–Pagan testi: H0 rad etildi, ya’ni geteroskedastiklik bor.",
        "BP testida H0 rad etiladi (p = 0.907).",
        "Jarque–Bera testi natijasida nol gipoteza rad etildi.",
    ],
)
def test_verdict_against_computation_when_h0_kept(text):
    assert len(found(text, ols())) == 1


def test_verdict_when_h0_rejected():
    r = ols(bp_p=0.001)
    assert found("Breusch–Pagan testi bo‘yicha H0 rad etilmadi.", r) == [("Breusch–Pagan", "H0 rad etilmadi")]
    assert found("Breusch–Pagan testi bo‘yicha H0 rad etildi: geteroskedastiklik bor.", r) == []


@pytest.mark.parametrize(
    "text",
    [
        "Breusch–Pagan (H0: qoldiqlar dispersiyasi o‘zgarmas — gomoskedastiklik) testida H0 rad etilmadi.",
        "Breusch-Pagan testi bo'yicha H0 rad etilmadi: geteroskedastiklik aniqlanmadi.",
        "Jarque–Bera testi (H0: qoldiqlar normal taqsimlangan) bo‘yicha H0 rad etilmadi.",
        "Geteroskedastiklik yo‘qligi haqidagi H0 (Breusch–Pagan) rad etilmadi.",
    ],
)
def test_correct_h0_wording_is_not_flagged(text):
    assert found(text, ols()) == []


@pytest.mark.parametrize(
    ("text", "subject"),
    [
        ("Jarque–Bera testida H0 (qoldiqlar normal taqsimlanmagan) rad etilmadi.", "Jarque–Bera"),
        ("Ljung–Box testi: H0 — qoldiqlarda avtokorrelyatsiya bor; H0 rad etilmadi.", "Ljung–Box"),
    ],
)
def test_inverted_h0_other_tests(text, subject):
    assert found(text, ols(lb_p=0.4)) == [(subject, INVERTED)]


def test_two_tests_in_one_sentence_are_judged_separately():
    r = ols(bp_p=0.001)
    text = "Breusch–Pagan testida H0 rad etildi, Jarque–Bera testida esa H0 rad etilmadi."
    assert found(text, r) == []
    text = "Breusch–Pagan testida H0 rad etilmadi, Jarque–Bera testida esa H0 rad etildi."
    assert sorted(found(text, r)) == [("Breusch–Pagan", "H0 rad etilmadi"), ("Jarque–Bera", "H0 rad etildi")]


def test_hausman_verdict():
    assert found("Hausman testi bo‘yicha H0 rad etildi, shuning uchun FE tanlandi.", panel()) == []
    assert found("Hausman testida H0 rad etilmadi.", panel()) == [("Hausman", "H0 rad etilmadi")]


def test_sentence_without_verdict_words_is_left_alone():
    assert found("Breusch–Pagan testi qoldiqlar dispersiyasini tekshiradi.", ols()) == []
    assert found("Matnda hech qanday test tilga olinmagan.", ols()) == []


# --- N-5: coefficient significance ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "ln_Investitsiya ning YHMga ijobiy ta’siri kuzatiladi [R].",
        "Investitsiyalar YHMni oshiradi [R].",
        "ln_Investitsiya koeffitsiyenti statistik jihatdan ahamiyatli [R].",
    ],
)
def test_insignificant_coefficient_stated_as_effect(text):
    # FE coefficient p = 0.21 (the preferred model), pooled p is tiny and must not be used
    assert [s for s, _ in found(text, panel())] == ["ln_Investitsiya"]


@pytest.mark.parametrize(
    "text",
    [
        "ln_Investitsiya koeffitsiyenti ijobiy, lekin 5% darajada ahamiyatsiz (p = 0.21) [R].",
        "Investitsiyalarning ijobiy ta’siri statistik jihatdan tasdiqlanmadi [R].",
        "Investitsiyalar YHMni oshirishi mumkin, ammo natija ishonchli emas [R].",
        # N-2/N-5 baseline, OLS #2 (real model), about Mehnat_ulushi (p = 0.863)
        "\"Mehnat_ulushi\" ning koeffitsienti 0.0089 bo'lsa-da, p-qiymati 0.8630 bo'lganligi sababli H0 rad "
        "etilmadi, ya'ni bu o'zgaruvchi sezilarli ta'sir ko'rsatmaydi.",
        "ln_Investitsiya koeffitsiyentining ahamiyatliligi tasdiqlanmadi [R].",
    ],
)
def test_hedged_statement_about_insignificant_coefficient_is_not_flagged(text):
    assert found(text, panel()) == []


def test_significant_coefficient_called_insignificant():
    assert found("ln_Investitsiya koeffitsiyenti ahamiyatsiz.", ols()) == [("ln_Investitsiya", "ahamiyatsiz")]
    assert found("Mehnat_ulushi koeffitsiyenti ahamiyatsiz (p = 0.863).", ols()) == []
    assert found("Mehnat ulushi YHMga ijobiy ta’sir ko‘rsatadi.", ols()) == [
        ("Mehnat_ulushi", "ta’sir aniqlangan deb yozilgan")
    ]


def test_no_tables_no_findings():
    assert check_claims("H0 rad etildi.", AnalysisResult(tool="describe")).as_dict() == {
        "checked": 0,
        "contradictions": [],
    }


# --- N-2: the conclusion drawn from the verdict -----------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "subjects"),
    [
        # N-2/N-5 baseline, OLS #4 (real model): both tests kept H0, the conclusion inverts both
        (
            "Breusch-Pagan va Jarque-Bera testlarida H0 rad etilmadi, ya'ni gomoskedastiklik va normallik "
            "aniqlanmadi.",
            ["Breusch–Pagan", "Jarque–Bera"],
        ),
        # baseline OLS #6 (real model): the BP half is right, the JB half inverted
        (
            "Diagnostika natijalarida, Breusch–Pagan va Jarque–Bera testlari H0 rad etilmadi, ya'ni "
            "geteroskedastiklik va normallikni aniqlamaydi.",
            ["Jarque–Bera"],
        ),
        ("Breusch–Pagan testi bo‘yicha geteroskedastiklik mavjud.", ["Breusch–Pagan"]),
    ],
)
def test_inverted_conclusion_when_h0_kept(text, subjects):
    assert found(text, ols()) == [(s, "test xulosasi teskari ifodalangan") for s in subjects]


@pytest.mark.parametrize(
    "text",
    [
        "Breusch–Pagan testida H0 rad etilmadi: geteroskedastiklik aniqlanmadi.",
        "Jarque–Bera testida H0 rad etilmadi: normallikdan chetlanish aniqlanmadi.",
        "Breusch–Pagan va Jarque–Bera testlarida H0 rad etilmadi, ya'ni geteroskedastiklik va normallikdan "
        "chetlanish aniqlanmadi.",
        "Breusch–Pagan testi bo‘yicha geteroskedastiklik bor deb aytib bo‘lmaydi.",
    ],
)
def test_correct_conclusion_when_h0_kept(text):
    assert found(text, ols()) == []


def test_conclusions_when_h0_rejected():
    r = ols(bp_p=0.001, lb_p=0.01)
    assert found("Breusch–Pagan testida H0 rad etildi: geteroskedastiklik bor.", r) == []
    assert found("Breusch–Pagan testi bo‘yicha geteroskedastiklik aniqlanmadi.", r) == [
        ("Breusch–Pagan", "test xulosasi teskari ifodalangan")
    ]
    # quoting H0 itself is not a conclusion
    assert found("Ljung–Box testida (H0: qoldiqlarda avtokorrelyatsiya yo‘q) H0 rad etildi.", r) == []


def test_insignificant_coefficient_with_positive_association_stated_as_existing():
    # N-2/N-5 baseline, recommendations #4 (real model), FE p = 0.0739: missed before «bog‘lanish» was added
    text = (
        "FE model koeffitsiyentiga ko‘ra, investitsiyalar va YHM o‘rtasidagi ijobiy bog‘lanish mavjud "
        "bo‘lsa-da, ushbu ta’sirning statistik ahamiyati (p = 0.0738517) chegara chegarada bo‘lgani sababli, "
        "qo‘shimcha tadqiqotlar tavsiya etiladi [R]."
    )
    assert [s for s, _ in found(text, panel(inv_fe_p=0.0738517))] == ["ln_Investitsiya"]
    hedged = (
        "FE modelida investitsiyalar va YHM o‘rtasida ijobiy bog‘lanish borligini ko‘rsatadi, ammo bu ta'sir "
        "statistik ahamiyatga ega emas (p = 0.0738517) [R]."
    )
    assert found(hedged, panel(inv_fe_p=0.0738517)) == []


def test_latex_wrapped_variable_names_are_still_checked():
    # N-2/N-5 after-run, OLS #3 (real model): names written as $\text{ln\_Investitsiya}$ were not recognised
    correct = (
        "Ammo, $\\text{Mehnat\\_ulushi}$ ning koeffitsienti $0.0089$ bo'lib, p-qiymati $0.8630$ ga teng "
        "bo'lgani uchun 5% darajada ahamiyatsiz."
    )
    assert check_claims(correct, ols()).checked == 1
    assert found(correct, ols()) == []
    wrong = "$\\text{ln\\_Investitsiya}$ koeffitsienti $0.8564$ ni tashkil qiladi, lekin ahamiyatsiz."
    assert found(wrong, ols()) == [("ln_Investitsiya", "ahamiyatsiz")]


@pytest.mark.parametrize(
    "text",
    [
        # N-2/N-5 after-run, recommendations #4 final text (real model): flagged before the fix
        "Bu holatda, investitsiyalar va YHM o‘rtasida pozitiv yo'nalishdagi munosabat mavjud, ammo bu "
        "munosabat 5% darajada ahamiyatli hisoblanmaydi [R].",
        # after-run, recommendations #4 first draft
        "Bu natija shuni ko‘rsatadiki, hududlardagi investitsiyalar hajmi YHM ni oshirishga qaratilgan "
        "tendensiya mavjud, lekin ushbu tahlil natijalari bo‘yicha qat'iy ahamiyatga ega dalil keltirish "
        "qiyin .",
    ],
)
def test_significance_word_negated_after_it_is_not_a_claim(text):
    assert found(text, panel(inv_fe_p=0.0738517)) == []


def test_negation_several_words_after_the_significance_word_is_not_a_claim():
    # RTX 3060 laptop demo 2026-12-23 (real model, panel run): flagged as «Mehnat_ulushi: ahamiyatli» before
    # the fix; «emas» is the 6th word after «ahamiyatli» and «5%» stopped the old word pattern
    text = (
        "Bu tadqiqot Investitsiyalar va Mehnat ulushining YHMga aniq ahamiyatli ta'sirini 5% dalilida "
        "ko'rsatishga yetarli emas."
    )
    assert found(text, panel(inv_fe_p=0.0738517)) == []
    with_p = "Mehnat ulushi koeffitsienti ahamiyatli (p = 0,42) emas."
    assert found(with_p, panel(inv_fe_p=0.0738517)) == []


@pytest.mark.parametrize(
    "text",
    [
        # the negation belongs to another clause: the significance claim stands
        "Mehnat ulushi koeffitsienti 5% darajada ahamiyatli, ammo uning ta'siri katta emas.",
        "Mehnat ulushi koeffitsienti ahamiyatli bo'lib, ta'siri esa katta emas.",
        "Mehnat ulushi koeffitsienti ahamiyatli va bu tasodif emas.",
    ],
)
def test_negation_in_the_next_clause_does_not_cancel_the_claim(text):
    assert found(text, panel(inv_fe_p=0.0738517)) == [("Mehnat_ulushi", "ahamiyatli")]


def test_although_not_significant_is_not_a_significance_claim():
    # demo regression 2026-12-27 (real model, recommendations): a true sentence was flagged as «ahamiyatli»
    text = (
        "Garchi ln_Investitsiya koeffitsienti statistika jihatdan ahamiyatli bo'lmasa-da (p = 0.0738517), "
        "ushbu o'zgaruvchi YHMga ijobiy yo'nalishda bog'langan ."
    )
    assert found(text, panel(inv_fe_p=0.0738517)) == []
    assert found(text.replace("bo'lmasa-da", "bo‘lmasa ham"), panel(inv_fe_p=0.0738517)) == []
    # «although significant» stays a claim, and «although not significant» is one when the result is
    assert found(text.replace("bo'lmasa-da", "bo'lsa-da"), panel(inv_fe_p=0.0738517)) == [
        ("ln_Investitsiya", "ahamiyatli")
    ]
    assert found(text.replace("0.0738517", "0.001"), panel(inv_fe_p=0.001)) == [
        ("ln_Investitsiya", "ahamiyatsiz")
    ]


def test_significance_claims_still_found_next_to_unrelated_words():
    # baseline recommendations #6 (real model): a true contradiction that must stay flagged
    text = (
        "Ushbu modelda, $\\text{ln\\_Investitsiya}$ o‘zgaruvchisining koeffitsiyenti 0.115764 bo‘lib, "
        "statistik jihatdan sezilarli darajada ahamiyatli (p = 0.0738517) bo‘lganligi, investitsiyalarning "
        "YHMga ijobiy ta'sirini ko‘rsatishi mumkin [R]."
    )
    assert found(text, panel(inv_fe_p=0.0738517)) == [("ln_Investitsiya", "ahamiyatli")]


def test_sentence_about_another_panel_model_is_not_judged_against_the_chosen_one():
    # after-run, recommendations #2 first draft: the pooled coefficient is significant, the chosen FE one
    # is not
    pooled = (
        "Biroq, pooled modelda investitsiya koeffitsiyenti 0.540076 bo‘lib, juda yuqori statistik "
        "ahamiyatga ega (p = 3.41092e-07) ."
    )
    assert found(pooled, panel(inv_fe_p=0.0738517)) == []
    fe = "FE modelda investitsiya koeffitsiyenti statistik ahamiyatga ega."
    assert found(fe, panel(inv_fe_p=0.0738517)) == [("ln_Investitsiya", "ahamiyatli")]


def test_importance_is_not_statistical_significance():
    # N-2/N-5 confirmation run, recommendations #3 first draft (real model)
    text = (
        "Shunga qaramay, ijtimoiy-iqtisodiy rivojlanish uchun investitsiyalarning oshirilishi muhim "
        "ahamiyatga ega."
    )
    assert found(text, panel(inv_fe_p=0.0738517)) == []
    assert found("Investitsiya koeffitsienti statistik ahamiyatga ega.", panel(inv_fe_p=0.0738517)) == [
        ("ln_Investitsiya", "ahamiyatli")
    ]


def test_significance_not_confirmed_and_practical_importance_are_not_a_claim():
    """RTX 3060 run at 08b7da5 (recommendations, 3rd repetition): the coefficient is correctly called not
    significant («ahamiyati tasdiqlanmagan»); «amaliy ahamiyatga ega» later in the sentence means
    "is important"."""
    r = panel(inv_fe_p=0.0738517)
    text = (
        "Investitsiyalar koeffitsiyenti musbat, ammo 5% darajada ahamiyati tasdiqlanmagan "
        "(p = 0.0738517) [R], shuning uchun investitsiya muhitini yaxshilashga qaratilgan siyosat "
        "chora-tadbirlari nazariy va amaliy ahamiyatga ega bo‘lishi kerak."
    )
    assert found(text, r) == []
    # each half on its own
    assert found("Investitsiyalar koeffitsiyenti 5% darajada ahamiyati tasdiqlanmagan.", r) == []
    assert found("Investitsiyalar koeffitsiyenti amaliy jihatdan emas, nazariy ahamiyatga ega.", r) == []


def test_significance_claim_after_practical_wording_is_still_caught():
    text = "Investitsiyalar koeffitsiyenti 5% darajada statistik ahamiyatli va amaliy ahamiyatga ega."
    assert found(text, panel(inv_fe_p=0.0738517)) == [("ln_Investitsiya", "ahamiyatli")]


def test_not_confirmed_for_a_significant_coefficient_is_a_contradiction():
    text = "Investitsiyalar koeffitsiyentining ahamiyati tasdiqlanmagan."
    assert found(text, panel(inv_fe_p=0.001)) == [("ln_Investitsiya", "ahamiyatsiz")]
