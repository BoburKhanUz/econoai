"""Values and change over time (ADR-033): which questions, the numbers and the sentences. The wages are the
real SIAT series (indicator 500); the other tables are synthetic."""

import pandas as pd
import pytest

from app.analysis.charts import has_chart, render_chart
from app.analysis.dynamics import answer, lookup_params, quoted
from app.analysis.numbers import check_numbers
from app.analysis.tools import run_tool
from app.analysis.types import AnalysisError

YEARS = list(range(2017, 2026))
WAGES = [1251538.0, 1542598.3, 1946778.3, 2227141.2, 2662002.8, 3204301.4, 3799613.5, 4404167.8, 5179326.0]
WAGE = pd.DataFrame({"Yil": YEARS, "ish_haqi": WAGES})
GDP = pd.DataFrame({"Yil": [2023, 2024, 2025], "a": [2.6e11, 2.9e11, 3.0e11], "b": [1.0e11, 1.2e11, 1.5e11]})
CPI = pd.DataFrame(
    {"Yil": [2022, 2023, 2024, 2025], "x": [11.4, 10.0, 9.6, 7.3], "z": [15.0, None, 8.6, 11.0]}
)


def tell(question, df, names, unit):
    columns = [c for c in df if c != "Yil"]
    units = {c: unit for c in columns}
    params = lookup_params(question, columns, "Yil", int(df["Yil"].max()), units)
    assert params is not None
    r = run_tool("dynamics", df, params)
    text = answer(r, params, names, units, question)
    assert check_numbers(text, quoted(r), [question]).as_dict()["unverified"] == []
    return text.replace("\u00a0", " ")


@pytest.mark.parametrize(
    ("question", "periods"),
    [
        ("2024 yilda ish haqi qancha bolgan", [2024]),
        ("Hozir inflyatsiya qancha?", []),
        ("Davlat qarzi YaIMga nisbatan necha foiz?", []),
        ("Qozog'iston YaIMi bilan O'zbekistonnikini solishtir", []),
        ("Eksport oxirgi 10 yilda qanday o‘zgargan?", []),
        ("Inflyatsiya qaysi yilda eng yuqori bo‘lgan?", []),
        ("Сколько составила инфляция в 2023 году?", [2023]),
        ("How has GDP changed since 2018?", []),
        ("Oxirgi 5 yilda eksport hajmi", []),
        ("Kambag'allik darajasi kamayyaptimi?", []),
        ("Hozir inflyatsiya necha foiz bo'ladi?", []),
        ("Сравни инфляцию в Узбекистане и Казахстане с 2015 года", []),
        ("2015 yildan beri eksport qanday o'zgargan?", []),
        ("2015-2020 yillarda ish haqi qancha o'zgargan?", []),
    ],
)
def test_questions_about_values(question, periods):
    p = lookup_params(question, ["x"], "Yil", 2025, {"x": "foiz"})
    assert p is not None and p["periods"] == periods


@pytest.mark.parametrize(
    "question",
    [
        "2030 yilda aholi soni qancha bo‘ladi?",  # not yet: a forecast
        "Inflyatsiyani 3 yilga prognoz qil",
        "kelasi yil inflatsiya necha foiz bo'ladi",
        "Eksport uch yildan keyin qancha bo‘ladi?",
        "Сколько будет инфляция в следующем году?",
        "Endi 5 yilga hisobla, qancha bo‘ladi?",
        "Investitsiya YaIMga qancha ta’sir qiladi?",
        "Inflyatsiya va ishsizlik o‘rtasida qanday bog‘liqlik bor?",
        "Nega inflyatsiya 2022 yilda o‘zgargan?",
        "Inflyatsiya statsionarmi, qancha farq olish kerak?",
        "Xuddi shuni eksport uchun ham",
        "Как изменение ставки влияет на инфляцию?",
    ],
)
def test_questions_for_the_other_tools(question):
    assert lookup_params(question, ["x"], "Yil", 2025, {"x": "foiz"}) is None


def test_the_value_of_a_year_is_told_as_a_value_not_as_a_forecast():
    text = tell("2024 yilda ish haqi qancha bolgan", WAGE, {"ish_haqi": "O‘rtacha oylik ish haqi"}, "so‘m")
    assert text.startswith("O‘rtacha oylik ish haqi: 2024-yilda 4 404 168 so‘m.")
    assert "2023-yildagidan (3 799 614 so‘m) 15.9% ko‘p" in text and "+313.8%" in text
    assert "prognoz" not in text and "ishonch" not in text


def test_how_many_times():
    text = tell("Ish haqi 2019 yildan beri necha baravar oshgan?", WAGE[2:], {"ish_haqi": "Ish haqi"}, "so‘m")
    assert "(+166%, ya’ni 2.66 baravar)" in text


def test_the_latest_value_says_which_year_it_is():
    text = tell("Hozir inflyatsiya qancha?", CPI[["Yil", "x"]], {"x": "Inflyatsiya"}, "yillik, foiz")
    assert text.startswith("Inflyatsiya: 2025-yilda 7.3%. Bu 2024-yildagidan (9.6%) 2.3 foiz bandiga past.")
    assert "2025-yilgacha chiqqan" in text


def test_a_year_without_a_value_is_said_first():
    text = tell("2005 yilda ish haqi qancha edi?", WAGE, {"ish_haqi": "Ish haqi"}, "so‘m")
    assert text.startswith("Ish haqi: 2005-yil uchun qiymat yo‘q (mavjud davr: 2017–2025).")


def test_a_national_value_is_not_told_as_a_regions():
    question = "Toshkent viloyatida ish haqi qancha?"
    assert tell(question, WAGE, {"ish_haqi": "Ish haqi"}, "so‘m").startswith("Bu butun mamlakat bo‘yicha")


def test_countries_are_compared_in_the_last_common_year():
    names = {"a": "YaIM — Qozog‘iston", "b": "YaIM — O‘zbekiston"}
    text = tell("YaIMni solishtir", GDP, names, "joriy narxlarda, AQSh dollari")
    first = text.split("\n\n")[0]
    assert first == (
        "YaIM, 2025-yilda: Qozog‘iston — 300.00 milliard AQSh dollari; O‘zbekiston — 150.00 milliard AQSh "
        "dollari. Qozog‘istonda O‘zbekistondagidan 2 marta katta."
    )
    text = tell("2023 yildagi inflyatsiyani solishtir", CPI, {"x": "I — A", "z": "I — B"}, "foiz")
    assert "I, 2025-yilda: B — 11%; A — 7.3%. Bda Adagidan 3.7 foiz bandiga yuqori." in text  # z has no 2023
    assert "I — B: 2023-yil uchun qiymat yo‘q" in text


def test_two_indicators_and_a_change_that_rounding_hides():
    text = tell("Eksport va importni solishtir", GDP, {"a": "Import", "b": "Eksport"}, "AQSh dollari")
    assert "Import Eksportdan 2 marta katta." in text
    flat = pd.DataFrame({"Yil": [2024, 2025], "x": [4.84, 4.78]})
    text = tell("Hozir ishsizlik qancha?", flat, {"x": "Ishsizlik"}, "foiz")
    assert "2025-yilda 4.8%. Bu 2024-yildagi bilan deyarli bir xil." in text


def test_the_result_table():
    r = run_tool("dynamics", WAGE, {"columns": ["ish_haqi"], "time": "Yil", "periods": [2024]})
    row = r.tables[0].rows[0]
    assert row[:5] == ["ish_haqi", 2024, 4404167.8, 2023, 3799613.5]
    assert row[5] == pytest.approx(604554.3) and row[6] == pytest.approx(100 * 604554.3 / 3799613.5)


def test_bad_tables_are_refused():
    twice = pd.DataFrame({"Yil": [2020, 2020], "x": [1.0, 2.0]})
    with pytest.raises(AnalysisError, match="takrorlanadi"):
        run_tool("dynamics", twice, {"columns": ["x"], "time": "Yil"})
    text = pd.DataFrame({"Yil": [2020, 2021], "x": ["a", "b"]})
    with pytest.raises(AnalysisError, match="sonli emas"):
        run_tool("dynamics", text, {"columns": ["x"], "time": "Yil"})


@pytest.mark.parametrize("same_unit", [True, False])
def test_chart(same_unit):
    params = {"columns": ["a", "b"], "time": "Yil", "same_unit": same_unit}
    r = run_tool("dynamics", GDP, params)
    assert has_chart("dynamics")
    svg = render_chart("dynamics", r.model_dump(mode="json"), params, lambda: GDP)
    assert svg.lstrip().startswith(b"<?xml")
