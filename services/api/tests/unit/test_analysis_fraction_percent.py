"""A fraction (FEVD share, R²) written with a percent sign: «0.006917%» for the share 0.006917 (= 0.69%).

Real model, 2026-12-26 after-run, fevd2 (docs/audit/logs/2026-12-26-claims-new-tools/after-fevd2.json); the
other texts are constructed for one rule each. The FEVD result is computed on statsmodels macrodata with the
plan of that run (tests only, rule 6).
"""

import pytest

from app.analysis.claims import FRACTION_AS_PERCENT, check_claims, result_fractions
from app.analysis.numbers import fractions_as_percent
from app.analysis.tools import run_tool
from app.analysis.types import AnalysisResult, Table
from tests.unit.test_analysis_claims_new_tools import macro_frame


def slips(text: str, r: AnalysisResult, contexts: tuple[str, ...] = ()) -> list[dict[str, str]]:
    return [
        c
        for c in check_claims(text, r, contexts=contexts).contradictions
        if c["claim"] == FRACTION_AS_PERCENT
    ]


@pytest.fixture(scope="module")
def fevd() -> AnalysisResult:  # plan of the real after-run fevd2: [ln_yaim, ln_investitsiya], VAR(1), Δ, 10
    params = {"columns": ["ln_yaim", "ln_investitsiya"], "time": "yil", "lags": 1, "criterion": "aic"}
    return run_tool("fevd", macro_frame(), {**params, "differences": True, "horizon": 10})


def _share(r: AnalysisResult, response: str, horizon: int, impulse: str) -> float:
    table = next(t for t in r.tables if t.name == "fevd")
    return next(row[3] for row in table.rows if row[:3] == [response, horizon, impulse])


def test_fixture_has_the_shares_of_the_real_run(fevd):
    assert _share(fevd, "ln_yaim", 10, "ln_investitsiya") == pytest.approx(0.006917, abs=5e-7)
    assert _share(fevd, "ln_yaim", 1, "ln_investitsiya") == 0
    assert _share(fevd, "ln_investitsiya", 1, "ln_yaim") == pytest.approx(0.835, abs=5e-4)


REAL_FEVD2 = (  # real model, 2026-12-26 after-run fevd2 (first and final text)
    "YaIM ning prognoz xatosi orasida investitsiya zarbasining ulushi (share) quyidagi qiymatlar bilan "
    "aniqlangan: 1-yilda 0.0 va 10-yilda 0.006917. Bu degani, 1-yilda YaIM prognoz xatosining 0.0% "
    "ulushi investitsiya zarbasidan, 10-yilda esa 0.006917% ulushi investitsiya zarbasidan tushuntiriladi. "
    "Xuddi shu tarzda, investitsiya (ln_investitsiya) ning prognoz xatosiga YaIM ning zarbasi 0.834999 "
    "ulushi bilan ta'sir qiladi."
)


def test_real_model_fraction_with_a_percent_sign_is_flagged_with_the_right_sentence_and_fix(fevd):
    found = slips(REAL_FEVD2, fevd)
    assert len(found) == 1
    f = found[0]
    assert f["subject"] == "ulush"
    assert "0.006917% ulushi" in f["sentence"] and f["sentence"].startswith("Bu degani")
    assert "0.6917%" in f["computed"] and "0.6917%" in f["fix"] and "«0.006917%»" in f["fix"]


@pytest.mark.parametrize(
    "text",
    [
        "10-yilda investitsiya zarbasi YaIM prognoz xatosining 0.69% ini tushuntiradi.",  # right percentage
        "10-yilda investitsiya zarbasining ulushi 0.006917 ni tashkil qiladi.",  # the fraction itself
        "YaIM zarbasi investitsiya prognoz xatosining 83.5% ini tushuntiradi.",  # right %, other pair
        "1-yilda ulush 0.0% ga teng.",  # zero is zero in both units
        "Natijalar 5% va 1% darajada tekshirildi; 0.1% darajada ham.",  # conventional levels
        "Koeffitsiyent 1.0% darajada ahamiyatli.",  # 1.0 is also the own-shock share at period 1
    ],
)
def test_right_or_unjudged_percentages_pass(fevd, text):
    assert slips(text, fevd) == []


def test_the_word_foiz_counts_like_the_sign(fevd):
    found = slips("10-yilda investitsiya zarbasi YaIM o‘zgarishining 0.006917 foizini tushuntiradi.", fevd)
    assert [f["claim"] for f in found] == [FRACTION_AS_PERCENT]


def test_a_rounded_fraction_with_a_percent_sign_is_flagged(fevd):
    assert len(slips("YaIM zarbasi investitsiya prognoz xatosining 0.83% ini tushuntiradi.", fevd)) == 1


def test_one_significant_digit_is_not_judged(fevd):
    assert slips("Investitsiya zarbasining ulushi taxminan 0.8% atrofida.", fevd) == []


# --- R² and ambiguity -------------------------------------------------------------------------------------


def ols_like(r2: float, coef: float) -> AnalysisResult:
    return AnalysisResult(
        tool="ols",
        summary={"r_squared": r2, "adj_r_squared": r2 - 0.0123},
        tables=[
            Table(
                name="coefficients",
                columns=["term", "coef", "std_err", "t", "p_value", "ci_low", "ci_high"],
                rows=[["x", coef, 0.21, 6.52, 0.0004, coef - 0.43, coef + 0.43]],
            )
        ],
        n_obs=30,
    )


def test_r_squared_written_as_a_percent_is_flagged_and_its_percentage_passes():
    r = ols_like(0.8512, 1.37)
    assert [f["subject"] for f in slips("Model o‘zgaruvchanlikning 0.8512% ini tushuntiradi.", r)] == ["R²"]
    assert slips("Model o‘zgaruvchanlikning 85.12% ini tushuntiradi (R² = 0.8512).", r) == []


def test_digits_that_are_also_another_number_of_the_result_are_not_judged():
    """A coefficient of a variable measured in percent can equal R² digits: ambiguous, left alone."""
    r = ols_like(0.42312, 0.42308)  # both show as «0.4231»
    assert slips("x bir birlikka oshsa, inflyatsiya 0.4231% ga oshadi.", r) == []


def test_digits_written_in_the_question_are_not_judged():
    r = ols_like(0.4231, 1.37)
    text = "Model 0.4231% o‘zgarishni tushuntiradi."
    assert len(slips(text, r)) == 1
    assert slips(text, r, contexts=("Stavka 0.4231% ga o‘zgarsa nima bo‘ladi?",)) == []


def test_result_fractions_are_shares_and_r_squared_only(fevd):
    r = ols_like(0.8512, 0.5)
    assert sorted(result_fractions(r)) == pytest.approx([0.8389, 0.8512])
    shares = result_fractions(fevd)
    assert shares and all(0 < v <= 1 for v in shares)
    assert not any(v == 0.0004 for v in result_fractions(r))  # p-values are not fractions here


def test_panel_r2_keys_are_fractions():
    r = AnalysisResult(tool="panel", summary={"r2_fe": 0.31, "r2_within_fe": 0.2875, "r2_re": 0.5})
    assert sorted(result_fractions(r)) == pytest.approx([0.2875, 0.31, 0.5])


def test_fractions_as_percent_needs_a_fraction():
    assert fractions_as_percent("0.42% o‘sish", [], [0.42]) == []
    r = AnalysisResult(tool="describe", summary={"mean": 0.4231})
    assert slips("O‘rtacha 0.4231% ga teng.", r) == []


def test_a_conventional_level_is_not_read_as_a_fraction():
    r = ols_like(0.10, 1.37)  # R² = 0.10 and the text names the 0.1% significance level
    assert slips("Koeffitsiyent hatto 0.10% darajada ham ahamiyatli.", r) == []
    assert len(slips("Model o‘zgaruvchanlikning 0.1034% ini tushuntiradi.", ols_like(0.1034, 1.37))) == 1
