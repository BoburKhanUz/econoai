"""Column meanings from source metadata for LLM prompts (SIAT `siat_<id>` columns). No LLM, no DB."""

from types import SimpleNamespace

from app.analysis.assistant import context_texts, interpret_messages, plan_messages
from app.analysis.types import AnalysisResult
from app.datasets.column_labels import (
    chosen_labels,
    column_labels,
    columns_for_prompt,
    labels_for_prompt,
    regression_roles,
    used_columns,
)
from app.research import methodology

COLUMNS = [
    {"name": "Hudud", "type": "text", "missing": 0},
    {"name": "Yil", "type": "integer", "missing": 0},
    {"name": "siat_1299", "type": "numeric", "missing": 0},
    {"name": "siat_1326", "type": "numeric", "missing": 1},
]
PROVENANCE = {
    "source": "siat",
    "via": "siat_api",
    "indicator_meta": {
        "1299": {
            "column": "siat_1299",
            "name": "Yalpi ichki (hududiy) mahsulot hajmi (yillik)",
            "unit": "joriy narxlarda, mlrd so‘m",
        },
        "1326": {
            "column": "siat_1326",
            "name": "Asosiy kapitalga investitsiyalar hajmi  (yillik)",
            "unit": "",
        },
        "9": {"column": "siat_9", "name": "Not in this dataset", "unit": "x"},
    },
}
SIAT = SimpleNamespace(
    title="SIAT: 1299, 1326 (14 hudud, 2015–2024)", rows=140, columns=COLUMNS, provenance=PROVENANCE
)
UPLOAD = SimpleNamespace(title="Hududlar", rows=140, columns=COLUMNS, provenance=None)
RESULT = AnalysisResult(tool="panel", n_obs=140, summary={"r2_within": 0.83}, tables=[], notes=[])


def test_labels_come_from_stored_indicator_metadata_only():
    labels = column_labels(SIAT)
    assert labels == {
        "siat_1299": "Yalpi ichki (hududiy) mahsulot hajmi (yillik), joriy narxlarda, mlrd so‘m",
        "siat_1326": "Asosiy kapitalga investitsiyalar hajmi (yillik)",  # spaces collapsed, no unit
    }
    assert column_labels(UPLOAD) == {}  # nothing guessed from column names
    assert column_labels(SimpleNamespace(columns=COLUMNS, provenance={"indicator_meta": "bad"})) == {}


def test_planner_sees_what_each_column_is():
    system = plan_messages(SIAT, "Investitsiyalar YaIMga qanday ta’sir qiladi?")[0].content
    assert (
        "- siat_1299: numeric, 0 — Yalpi ichki (hududiy) mahsulot hajmi (yillik), joriy narxlarda" in system
    )
    assert "- siat_1326: numeric, 1 — Asosiy kapitalga investitsiyalar hajmi (yillik)" in system
    assert "- Hudud: text, 0\n" in system  # unlabelled columns unchanged
    assert "«A B ga qanday ta’sir\nqiladi?» savolida y = B, x = [A]" in system  # direction rule
    plain = plan_messages(UPLOAD, "?")[0].content
    assert "- siat_1299: numeric, 0\n" in plain and " — Yalpi" not in plain


def test_interpreter_gets_meanings_of_used_columns_only():
    params = {"y": "siat_1299", "x": ["siat_1326"], "entity": "Hudud", "time": "Yil"}
    user = interpret_messages("?", "panel", params, RESULT, column_labels(SIAT))[1].content
    assert "Ustunlar ma’nosi" in user
    assert "- siat_1299 — Yalpi ichki" in user and "- siat_1326 — Asosiy kapitalga" in user
    assert "«Yalpi ichki (hududiy) mahsulot hajmi (yillik) (siat_1299)»" in user  # example from this dataset
    assert "Ustunlar ma’nosi" not in interpret_messages("?", "panel", params, RESULT)[1].content
    only_y = interpret_messages("?", "forecast", {"value": "siat_1299"}, RESULT, column_labels(SIAT))[
        1
    ].content
    assert "siat_1326" not in only_y


def test_label_text_may_be_repeated_by_the_interpretation():
    texts = context_texts("?", {"y": "siat_1299"}, RESULT, SIAT)
    assert "Yalpi ichki (hududiy) mahsulot hajmi (yillik), joriy narxlarda, mlrd so‘m" in texts


def test_methodology_prompt_has_labels():
    system = methodology.plan_messages("Investitsiyalar o‘sishga ta’sir qiladimi?", SIAT)[0].content
    assert "- siat_1326: numeric — Asosiy kapitalga investitsiyalar hajmi (yillik)" in system


def test_helpers():
    assert used_columns({"y": "a", "x": ["b", 3], "columns": ["c"], "value": None, "time": "t"}) == [
        "a",
        "b",
        "c",
        "t",
    ]
    assert labels_for_prompt({"a": "A"}, ["b"]) == ""
    assert columns_for_prompt(UPLOAD, missing=False).splitlines()[0] == "- Hudud: text"


def test_regression_roles_name_y_and_x_for_the_interpreter():
    params = {"y": "siat_1299", "x": ["siat_1326"], "entity": "Hudud", "time": "Yil"}
    roles = regression_roles(params, column_labels(SIAT))
    assert "bog‘liq o‘zgaruvchi (y) — Yalpi ichki (hududiy) mahsulot hajmi (yillik) (siat_1299)" in roles
    assert "omil(lar) (x) — Asosiy kapitalga investitsiyalar hajmi (yillik) (siat_1326)" in roles
    assert regression_roles(params, {}).startswith(
        "Hisoblangan regressiya yo‘nalishi: bog‘liq o‘zgaruvchi (y) — siat_1299;"
    )
    assert regression_roles({"value": "siat_1299"}, {}) == ""  # forecast: no y/x
    user = interpret_messages("?", "panel", params, RESULT, column_labels(SIAT))[1].content
    assert "Hisoblangan regressiya yo‘nalishi" in user and "teskari yo‘nalish" in user


def test_uzbek_name_of_an_indicator_the_program_chose_comes_first():
    meta = {"column": "yaim", "name": "GDP (current US$)", "label_uz": "YaIM", "unit": None}
    ds = SimpleNamespace(columns=[{"name": "yaim"}], provenance={"indicator_meta": {"NY.GDP.MKTP.CD": meta}})
    assert column_labels(ds) == {"yaim": "YaIM"}
    meta["unit_uz"] = "joriy narxlarda, AQSh dollari"
    assert column_labels(ds) == {"yaim": "YaIM, joriy narxlarda, AQSh dollari"}


def test_columns_the_program_chose_are_told_from_an_import():
    """Also in tables stored before the rule existed: the same table is reused for the same question."""
    assert chosen_labels(SIAT) == {} and chosen_labels(UPLOAD) == {}
    wages = {"column": "ish_haqi", "name": "O‘rtacha oylik ish haqi", "unit": "so‘m"}
    gdp = {"columns": {"yaim_uzb": "YaIM — O‘zbekiston"}, "label_uz": "YaIM", "unit_uz": "AQSh dollari"}
    ds = SimpleNamespace(
        columns=[{"name": "ish_haqi"}, {"name": "yaim_uzb"}],
        provenance={"indicator_meta": {"500": wages, "NY.GDP.MKTP.CD": gdp}},
    )
    assert chosen_labels(ds) == {
        "ish_haqi": ("O‘rtacha oylik ish haqi", "so‘m"),
        "yaim_uzb": ("YaIM — O‘zbekiston", "AQSh dollari"),
    }
