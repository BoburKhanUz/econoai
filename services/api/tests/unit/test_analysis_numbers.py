"""Number verification of LLM interpretations (rule 10)."""

import pytest

from app.analysis.numbers import check_numbers, extract_numbers, nearest, readable, tidy_scales


def tokens(text):
    return [n.token for n in extract_numbers(text)]


def test_extracts_uzbek_and_english_formats_but_not_identifiers():
    text = "R² = 0,87; koeffitsient 1.523 (p=0.001), 12 345,6 so‘m, 95% oraliq, x1 ustuni, 2020–2025 yillar"
    assert tokens(text) == ["0,87", "1.523", "0.001", "12 345,6", "95", "2020", "2025"]


def test_dates_and_arima_orders_are_not_single_numbers():
    assert tokens("19.12.2026 kuni ARIMA(1,1,0) tanlandi") == []


def test_real_numbers_verified_and_invented_flagged():
    result = [1.52347, 0.000812, 0.8734, 20.0]
    text = "x ning koeffitsienti 1.523 (p = 0.0008), R² 0,873. Kuzatuvlar 20 ta. Elastiklik 3.7 ga teng."
    c = check_numbers(text, result)
    assert c.unverified == ["3.7"]
    assert set(c.verified) == {"1.523", "0.0008", "0,873", "20"}
    assert c.checked == 5


def test_percent_form_and_sign_are_accepted():
    c = check_numbers(
        "Model 87.3% o‘zgaruvchanlikni tushuntiradi; koeffitsient 0.42 ga kamayadi.", [0.873, -0.42]
    )
    assert c.unverified == []


def test_rounding_must_be_consistent_with_shown_decimals():
    assert check_numbers("qiymat 1.53", [1.52347]).unverified == ["1.53"]  # 1.52347 rounds to 1.52
    assert check_numbers("qiymat 1.52", [1.52347]).unverified == []


def test_derived_numbers_are_flagged():
    # The LLM computed a difference itself (12.9 - 8.1 = 4.8): not in the result → unverified.
    c = check_numbers("Inflyatsiya 12.9 dan 8.1 ga, ya’ni 4.8 punktga tushdi.", [12.9, 8.1])
    assert c.unverified == ["4.8"]


def test_context_small_ints_and_conventional_levels():
    c = check_numbers(
        "2015–2024 davrida 3 ta model; p < 0.05 darajasida ahamiyatli; 5 yillik prognoz.",
        [],
        context_texts=['{"horizon": 5}', "2015 2024"],
    )
    assert c.unverified == []


def test_ambiguous_thousands_comma_accepts_either_reading():
    assert check_numbers("YaIM 1,234 so‘m", [1234.0]).unverified == []
    assert check_numbers("koeffitsient 1,234", [1.234]).unverified == []


def test_repeated_numbers_listed_once():
    c = check_numbers("3.7 va yana 3.7, keyin 1.5 va 1.5", [1.5])
    assert c.checked == 4 and c.unverified == ["3.7"] and c.verified == ["1.5"]


def test_scientific_notation_p_values():
    # Seen with gemma4:e4b: "p-qiymati 1.99e-97" — the exponent used to be read as a separate number 97.
    assert tokens("p = 1.99e-97 va 2,5E+3") == ["1.99e-97", "2,5E+3"]
    assert check_numbers("p-qiymati 1.99e-97, p < 0.001", [1.9873e-97]).unverified == []
    assert check_numbers("p-qiymati 3.1e-5", [1.9873e-97]).unverified == ["3.1e-5"]


def test_times_ten_power_notation():
    # Seen with gemma4:e4b in a panel interpretation: "$p = 3.50 \\times 10^{-24}$" for p = 3.50e-24.
    assert tokens("p = 3.50 \\times 10^{-24}, q = 2,1 × 10^-3") == ["3.50 \\times 10^{-24}", "2,1 × 10^-3"]
    assert check_numbers("Hausman p = 3.50 \\times 10^{-24}", [3.5029e-24]).unverified == []
    assert check_numbers("p = 4.1 × 10^-3", [3.5029e-24]).unverified == ["4.1 × 10^-3"]
    assert tokens("10^3 va 2 × 5") == ["10", "3", "2", "5"]  # not scientific notation: read as written


@pytest.mark.parametrize(
    "text",
    [
        "p = 3.50124×10⁻²⁴",  # superscript exponent (suspected in a demo recommendations warning)
        "p = 3.50124 × 10⁻²⁴",
        "p = 3.50124 x 10^-24",  # Latin x
        "p = 3.50124 х 10^-24",  # Cyrillic х
        "p = 3,50124·10⁻²⁴",
        "p = 3.50124 * 10^(-24)",
        "p = 3.50124 ⋅ 10^{−24}",
    ],
)
def test_more_times_ten_power_forms_are_one_number(text):
    r = check_numbers(text, [3.501244247078994e-24])
    assert r.unverified == [] and r.checked == 1


def test_times_ten_forms_still_catch_wrong_values_and_plain_products():
    assert check_numbers("p = 4.2×10⁻²⁴", [3.501244247078994e-24]).unverified == ["4.2×10⁻²⁴"]
    assert check_numbers("p = 3.50124×10⁻²³", [3.501244247078994e-24]).unverified == ["3.50124×10⁻²³"]
    assert tokens("2 x 10 marta") == ["2", "10"]  # no exponent: not scientific notation
    assert tokens("3x10") == []  # glued to a letter: an identifier, as before


def test_tiny_values_are_compared_to_their_shown_precision():
    # An absolute 1e-9 margin used to make any tiny number match any other tiny number.
    assert check_numbers("Hausman p = 4.2e-24", [3.501244247078994e-24]).unverified == ["4.2e-24"]
    assert check_numbers("p = 1e-30", [3.5e-24]).unverified == ["1e-30"]
    assert check_numbers("p = 3.5e-24", [3.501244247078994e-24]).unverified == []
    assert check_numbers("koeffitsient 0.13", [0.125]).unverified == []  # half-unit boundary still rounds


@pytest.mark.parametrize(
    ("text", "values", "expected"),
    [
        # Real gemma4:e4b outputs (integration run d93ae82, N-1): LaTeX e-notation despite the prompt.
        (
            "(Hausman testi $p = 3.50124\\mathrm{e}-24 < 0.05$)",
            [3.501244247078994e-24],
            ["3.50124e-24", "0.05"],
        ),
        (
            "$F$-statistikasi 1827.14, $p$-qiymati $1.18\\text{e-}16$",
            [1827.14, 1.1795e-16],
            ["1827.14", "1.18e-16"],
        ),
        ("$p$-qiymati $1.25\\text{e-}06$ bo'lib", [1.2512e-06], ["1.25e-06"]),
        ("p = 2.1\\text{e}{-}3", [0.0021], ["2.1e-3"]),
        ("p = 2.1\\mathrm{E}{-3}", [0.0021], ["2.1e-3"]),
        ("ulush 3{,}5 %", [3.5], ["3,5"]),
        ("YaIM 12\\,345 so‘m", [12345], ["12 345"]),
    ],
)
def test_latex_number_notation_is_read_as_one_number(text, values, expected):
    r = check_numbers(text, values)
    assert r.unverified == [] and r.verified == expected


def test_latex_notation_still_catches_wrong_values():
    assert check_numbers("p = 4.2\\mathrm{e}-24", [3.501244247078994e-24]).unverified == ["4.2e-24"]
    assert check_numbers("p = 1.18\\text{e-}15", [1.1795e-16]).unverified == ["1.18e-15"]
    # Words in \text{} are not numbers and are left alone.
    assert tokens("$\\text{ln\\_Investitsiya}$ va $H0$") == []


# --- «milliard» after a number (real model, 2026-12-27 forecast of GDP in dollars)

GDP = [192968702558.2, 215635334898.1]


@pytest.mark.parametrize(
    ("text", "unverified"),
    [
        ("YaIM 192968702558 milliard dollar bo‘ladi.", ["192968702558 milliard"]),
        ("YaIM 1929.70 milliardga yetadi.", ["1929.70 milliardga"]),
        ("YaIM 192.97 million dollar.", ["192.97 million"]),
        ("YaIM 192.97 milliard dollar, keyin 215,6 mlrd.", []),
        ("YaIM 192 968.7 mln dollar, ya’ni 0.193 trillion.", []),
        ("YaIM 192968702558 dollar.", []),
    ],
)
def test_scale_word_belongs_to_the_number(text, unverified):
    assert check_numbers(text, GDP).unverified == unverified


def test_scale_word_of_the_data_itself():
    label = ["Yalpi hududiy mahsulot, joriy narxlarda, mlrd so‘m"]
    assert check_numbers("Mahsulot 1849.5 milliard so‘m.", [1849.5], label).unverified == []
    assert check_numbers("Mahsulot 1849.5 milliard so‘m.", [1849.5]).unverified == ["1849.5 milliard"]
    assert check_numbers("Mahsulot 1849.5 million so‘m.", [1849.5], label).unverified == ["1849.5 million"]
    assert check_numbers("192968702558 milliard so‘m.", GDP, label).unverified == ["192968702558 milliard"]
    # A source text says it in words: the same amount in another unit is the same amount.
    source = ["Eksport hajmi 26 milliard dollarni tashkil etdi."]
    assert check_numbers("Eksport 26 mlrd dollar (26000 mln).", [], source).unverified == []
    assert check_numbers("Eksport 26 million dollar.", [], source).unverified == ["26 million"]


def test_nearest_and_readable_for_scaled_numbers():
    assert nearest("192968702558 milliard", GDP) == GDP[0]
    assert nearest("192.9 milliard", GDP) == GDP[0]
    assert readable(GDP[0]) == "192.97 milliard" and readable(-2.5e12) == "-2.50 trillion"
    assert readable(1234567.0) is None and readable(1e19) is None


def test_scale_word_written_twice():
    assert tidy_scales("215.64 milliard milliard, keyin 236.63 milliard Milliardga") == (
        "215.64 milliard, keyin 236.63 milliardga"
    )
    assert tidy_scales("5 ming milliard so‘m") == "5 ming milliard so‘m"
    assert check_numbers("5 ming milliard so‘m, 215.64 milliard milliard.", [5e12, GDP[1]]).unverified == [
        "215.64 milliard milliard"
    ]
