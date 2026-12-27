"""Profit, loss and profitability (ADR-025): every figure checked against hand arithmetic.

The farm below is a test fixture built for these checks (rule 6: tests only), not data of a real farm.
"""

import pandas as pd
import pytest

from app.analysis.assistant import (
    RULE_PROFIT_MEASURES,
    RULE_PROFIT_PLAIN,
    RULE_PROFITABILITY,
    adjust_plan,
    interpret_rules,
    tool_rule_problem,
    validate_plan,
)
from app.analysis.charts import NoChart, has_chart, profitability_chart
from app.analysis.claims import PROFIT_MEASURE, PROFIT_NO_TEST, PROFIT_VERDICT, check_claims
from app.analysis.profitability import ProfitabilityParams, param_problem
from app.analysis.tools import run_tool
from app.analysis.types import AnalysisError, AnalysisResult
from app.reports import labels as L

COSTS = ["urug", "ogit", "yoqilgi", "ish_haqi", "ijara"]


@pytest.fixture
def farm() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "yil": [2023, 2023, 2023, 2024, 2024, 2024],
            "ekin": ["bug‘doy", "paxta", "sabzavot"] * 2,
            "maydon_ga": [40, 30, 10, 40, 30, 10],
            "hosil_t": [200, 90, 250, 220, 80, 300],
            "tushum": [600, 750, 500, 700, 640, 660],
            "urug": [60, 50, 40, 62, 52, 45],
            "ogit": [120, 200, 60, 130, 210, 70],
            "yoqilgi": [80, 120, 30, 85, 125, 35],
            "ish_haqi": [100, 250, 120, 105, 260, 125],
            "ijara": [80, 60, 20, 80, 60, 20],
        }
    )


FULL = {
    "revenue": "tushum",
    "costs": COSTS,
    "group": "ekin",
    "time": "yil",
    "area": "maydon_ga",
    "output": "hosil_t",
    "fixed_costs": ["ijara"],
}


def table(r: AnalysisResult, name: str) -> dict:
    t = next(t for t in r.tables if t.name == name)
    return {
        row[0] if name != "profitability_by_group_period" else (row[0], row[1]): dict(
            zip(t.columns, row, strict=True)
        )
        for row in t.rows
    }


def test_totals_are_sums_and_ratios_of_sums(farm):
    r = run_tool("profitability", farm, {"revenue": "tushum", "costs": COSTS})
    revenue, costs = 3850, 2854  # 600+750+500+700+640+660; the five cost columns summed by hand
    s = r.summary
    assert (s["revenue_total"], s["costs_total"], s["profit_total"]) == (revenue, costs, 996)
    assert s["cost_profitability_pct"] == pytest.approx(996 / 2854 * 100)
    assert s["sales_profitability_pct"] == pytest.approx(996 / 3850 * 100)
    assert any("6 ta qatorning yig‘indisi" in n for n in r.notes)


def test_by_product_per_hectare_and_per_tonne(farm):
    r = run_tool("profitability", farm, FULL)
    g = table(r, "profitability_by_group")
    wheat = g["bug‘doy"]  # 2023: 60+120+80+100+80 = 440, 2024: 62+130+85+105+80 = 462
    assert (wheat["revenue"], wheat["costs"], wheat["profit"]) == (1300, 902, 398)
    assert wheat["cost_profitability_pct"] == pytest.approx(398 / 902 * 100)
    assert wheat["profit_per_ha"] == pytest.approx(398 / 80)
    assert wheat["unit_cost"] == pytest.approx(902 / 420) and wheat["price"] == pytest.approx(1300 / 420)
    assert list(g) == ["sabzavot", "bug‘doy", "paxta"]  # sorted by profit, highest first
    assert r.summary["groups"] == 3 and r.summary["loss_groups"] == 0


def test_a_loss_in_one_year_is_named_even_when_the_product_is_profitable_overall(farm):
    r = run_tool("profitability", farm, FULL)
    gp = table(r, "profitability_by_group_period")
    assert gp[("paxta", 2024)]["profit"] == 640 - 707  # 52+210+125+260+60
    assert table(r, "profitability_by_group")["paxta"]["profit"] == 3
    assert any("«paxta» 2024 (-67)" in n for n in r.notes)


def test_periods_in_order_with_changes(farm):
    p = table(run_tool("profitability", farm, FULL), "profitability_by_period")
    assert list(p) == [2023, 2024]
    assert p[2023]["profit"] == 1850 - 1390 and p[2024]["profit"] == 2000 - 1464
    assert p[2024]["profit_change"] == 536 - 460
    assert p[2024]["revenue_growth_pct"] == pytest.approx((2000 - 1850) / 1850 * 100)
    assert p[2023]["profit_change"] is None


def test_first_to_last_period_growth_answers_which_grows_faster(farm):
    r = run_tool("profitability", farm, FULL)
    rev, cost = (2000 - 1850) / 1850 * 100, (1464 - 1390) / 1390 * 100
    assert r.summary["revenue_change_pct"] == pytest.approx(rev)
    assert r.summary["costs_change_pct"] == pytest.approx(cost)
    assert (
        "Birinchi davrdan (2023) oxirgisigacha (2024): daromad +8.11%, xarajat +5.32% — xarajat daromaddan "
        "sekinroq o‘sgan." in r.notes
    )


@pytest.mark.parametrize(
    ("revenue", "costs", "verdict"),
    [
        ((100, 110), (80, 100), "xarajat daromaddan tezroq o‘sgan"),
        ((100, 90), (80, 88), "daromad kamaygan, xarajat o‘sgan"),
        ((100, 110), (80, 72), "daromad o‘sgan, xarajat kamaygan"),
        ((100, 80), (80, 72), "xarajat daromaddan sekinroq kamaygan"),
        ((100, 110), (80, 88), "xarajat va daromad bir xil sur’atda o‘zgargan"),
    ],
)
def test_first_to_last_verdicts(revenue, costs, verdict):
    df = pd.DataFrame({"yil": [2020, 2021], "tushum": revenue, "xarajat": costs})
    notes = run_tool("profitability", df, {"revenue": "tushum", "costs": ["xarajat"], "time": "yil"}).notes
    assert any(n.startswith("Birinchi davrdan (2020) oxirgisigacha (2021)") and verdict in n for n in notes)


def test_cost_structure_shares(farm):
    c = table(run_tool("profitability", farm, FULL), "cost_structure")
    assert c["ish_haqi"]["amount"] == 960 and c["ish_haqi"]["share_pct"] == pytest.approx(960 / 2854 * 100)
    assert sum(row["share_pct"] for row in c.values()) == pytest.approx(100)


def test_break_even_uses_the_last_period(farm):
    r = run_tool("profitability", farm, FULL)
    wheat = table(r, "break_even")["bug‘doy"]  # 2024 only: revenue 700, costs 462, fixed 80, output 220
    price, variable = 700 / 220, (462 - 80) / 220
    assert wheat["break_even_output"] == pytest.approx(80 / (price - variable))
    assert wheat["safety_margin_pct"] == pytest.approx((220 - 80 / (price - variable)) / 220 * 100)
    assert any("oxirgi davr (2024)" in n for n in r.notes)


def test_no_break_even_when_price_does_not_cover_variable_cost():
    df = pd.DataFrame({"tushum": [100.0], "ozgaruvchan": [120.0], "ijara": [10.0], "hajm": [10.0]})
    r = run_tool(
        "profitability",
        df,
        {"revenue": "tushum", "costs": ["ozgaruvchan", "ijara"], "output": "hajm", "fixed_costs": ["ijara"]},
    )
    assert table(r, "break_even")["jami"]["break_even_output"] is None
    assert r.summary["profit_total"] == -30
    assert any("zararsizlik nuqtasi yo‘q" in n for n in r.notes)


def test_a_single_row_is_enough():
    r = run_tool(
        "profitability", pd.DataFrame({"t": [500.0], "x": [400.0]}), {"revenue": "t", "costs": ["x"]}
    )
    assert r.summary["profit_total"] == 100 and r.summary["cost_profitability_pct"] == 25


def test_missing_values_drop_the_row_and_are_reported(farm):
    farm.loc[0, "ogit"] = None
    r = run_tool("profitability", farm, {"revenue": "tushum", "costs": COSTS})
    assert r.dropped_rows == 1 and r.summary["revenue_total"] == 3850 - 600
    assert any("1 ta qator hisobga olinmadi" in n for n in r.notes)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"ogit": -5}, "Manfiy qiymat"),
        ({"ekin": "x"}, None),  # a text product label is fine
    ],
)
def test_negative_money_is_an_error(farm, change, message):
    for col, v in change.items():
        farm.loc[0, col] = v
    if message is None:
        run_tool("profitability", farm, FULL)
        return
    with pytest.raises(AnalysisError, match=message):
        run_tool("profitability", farm, FULL)


def test_a_total_picked_with_its_parts_is_refused(farm):
    farm["jami_xarajat"] = farm[COSTS].sum(axis=1)
    with pytest.raises(AnalysisError, match="ikki marta"):
        run_tool("profitability", farm, {"revenue": "tushum", "costs": [*COSTS, "jami_xarajat"]})


@pytest.mark.parametrize(
    ("params", "fragment"),
    [
        ({"revenue": "a", "costs": ["a", "b"]}, "xarajatlar (costs) ichida"),
        ({"revenue": "a", "costs": ["b", "b"]}, "takrorlanmasin"),
        ({"revenue": "a", "costs": ["b"], "group": "b"}, "daromad yoki xarajat"),
        ({"revenue": "a", "costs": ["b"], "group": "g", "time": "g"}, "turli ustunlar"),
        ({"revenue": "a", "costs": ["b"], "output": "q", "fixed_costs": ["c"]}, "ichidan tanlanadi"),
        ({"revenue": "a", "costs": ["b", "c"], "fixed_costs": ["c"]}, "output"),
    ],
)
def test_parameter_rules(params, fragment):
    problem = param_problem(ProfitabilityParams.model_validate(params))
    assert problem and fragment in problem
    assert tool_rule_problem("profitability", params) == problem


class _Ds:
    columns = [{"name": n} for n in ["yil", "ekin", "tushum", "urug", "ogit", "maydon_ga"]]


def test_planner_columns_are_resolved_for_profitability_fields():
    plan = {
        "tool": "profitability",
        "params": {"revenue": "Tushum", "costs": ["urug", "Ogit"], "group": "ekin"},
    }
    tool, params, corrections = validate_plan(plan, _Ds())
    assert tool == "profitability" and (params["revenue"], params["costs"]) == ("tushum", ["urug", "ogit"])
    assert corrections == ["Tushum → tushum", "Ogit → ogit"]
    with pytest.raises(Exception, match="xarajatlar \\(costs\\) ichida"):
        validate_plan({"tool": "profitability", "params": {"revenue": "urug", "costs": ["urug"]}}, _Ds())


def test_chart_by_product_then_period_then_cost_structure(farm):
    assert has_chart("profitability")
    full = run_tool("profitability", farm, FULL)
    assert "mahsulotlar" in profitability_chart(full).axes[0].get_title(loc="left")
    by_year = run_tool("profitability", farm, {"revenue": "tushum", "costs": COSTS, "time": "yil"})
    assert "davrlar" in profitability_chart(by_year).axes[0].get_title(loc="left")
    total = run_tool("profitability", farm, {"revenue": "tushum", "costs": COSTS})
    assert "tarkibi" in profitability_chart(total).axes[0].get_title(loc="left")
    single = run_tool("profitability", farm, {"revenue": "tushum", "costs": ["urug"]})
    with pytest.raises(NoChart):
        profitability_chart(single)


def test_every_key_of_the_full_result_has_a_report_label(farm):
    r = run_tool("profitability", farm, FULL)
    assert [t.name for t in r.tables if t.name not in L.TABLES] == []
    assert sorted({c for t in r.tables for c in t.columns if c not in L.COLUMNS}) == []
    assert sorted(k for k in r.summary if k not in L.SUMMARY) == []


# --- AI interpretation checks -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "computed"),
    [
        ("Paxta 2024-yilda foyda keltirgan.", "«paxta», 2024 bo‘yicha natijada zarar"),
        ("Paxta zarar keltirgan ekin.", "«paxta» bo‘yicha natijada foyda"),  # +3 over both years
        ("Xo‘jalik umuman zarar bilan ishlagan.", "jami bo‘yicha natijada foyda"),
    ],
)
def test_a_profit_or_loss_verdict_against_the_sign_is_flagged(farm, text, computed):
    found = [c for c in check_claims(text, run_tool("profitability", farm, FULL)).contradictions]
    assert [c["claim"] for c in found] == [PROFIT_VERDICT] and computed in found[0]["computed"]


@pytest.mark.parametrize(
    "text",
    [
        "Paxta 2024-yilda zarar ko‘rgan.",  # right
        "Bug‘doy foydali ekin bo‘ldi.",  # right
        "Sabzavot zarar ko‘rmagan.",  # negation: not judged
        "Paxta va bug‘doy foydali.",  # two products: not judged
        "Zararsizlik nuqtasi bug‘doy uchun hisoblangan.",  # break-even point, not a loss
        "Paxtaning zararini kamaytirish kerak.",  # advice: not judged
        "Paxta foydali, lekin 2024-yilda zarar ko‘rgan.",  # both verdicts in one sentence: not judged
    ],
)
def test_right_negated_or_ambiguous_verdicts_pass(farm, text):
    found = check_claims(text, run_tool("profitability", farm, FULL)).contradictions
    assert [c for c in found if c["claim"] == PROFIT_VERDICT] == []


def test_the_profitability_rule_goes_only_to_profitability_results(farm):
    rules = interpret_rules(run_tool("profitability", farm, FULL))
    assert RULE_PROFITABILITY in rules
    assert RULE_PROFITABILITY not in interpret_rules(run_tool("describe", farm, {}))


# --- planner repairs seen on the real model (2026-12-26 probe) ----------------------------------------------


class _FarmDs:
    columns = [{"name": n} for n in ["yil", "ekin", "maydon_ga", "hosil_t", "tushum", *COSTS]]


@pytest.mark.parametrize("fixed", ["ijara", ["ijara"]])
def test_a_fixed_cost_given_as_one_name_or_left_out_of_costs_is_repaired(fixed):
    plan = {
        "tool": "profitability",
        "params": {"revenue": "tushum", "costs": ["urug", "ogit"], "output": "hosil_t", "fixed_costs": fixed},
    }
    tool, params, corrections = validate_plan(plan, _FarmDs())
    assert params["costs"] == ["urug", "ogit", "ijara"] and params["fixed_costs"] == ["ijara"]
    assert corrections == ["doimiy xarajat «ijara» xarajatlar ro‘yxatiga qo‘shildi"]


def test_fixed_costs_null_means_none():
    plan = {"tool": "profitability", "params": {"revenue": "tushum", "costs": COSTS, "fixed_costs": None}}
    assert validate_plan(plan, _FarmDs())[1]["fixed_costs"] == []


def test_a_volume_column_planned_as_revenue_is_replaced_by_the_income_column(farm):
    params = {"revenue": "hosil_t", "costs": COSTS, "group": "ekin", "fixed_costs": []}
    tool, fixed, notes = adjust_plan("profitability", params, None, farm)
    assert (fixed["revenue"], fixed["output"]) == ("tushum", "hosil_t")
    assert notes == [
        "«hosil_t» hajm ustuniga o‘xshaydi, daromad emas: daromad — «tushum», «hosil_t» — ishlab chiqarish "
        "hajmi"
    ]


@pytest.mark.parametrize(
    "params",
    [
        {"revenue": "tushum", "costs": COSTS},  # already the income column
        {"revenue": "maydon_ga", "costs": COSTS},  # not a volume name: left to the user
    ],
)
def test_revenue_is_left_alone_otherwise(farm, params):
    assert adjust_plan("profitability", dict(params), None, farm)[1]["revenue"] == params["revenue"]


def test_two_income_columns_are_ambiguous(farm):
    farm["sotuv_daromadi"] = farm["tushum"]
    params = {"revenue": "hosil_t", "costs": COSTS}
    assert adjust_plan("profitability", params, None, farm)[1]["revenue"] == "hosil_t"


# --- measures and invented tests (real model, 2026-12-26 probe b) -------------------------------------------


def measure_slips(text: str, r: AnalysisResult) -> list[str]:
    return [c["computed"] for c in check_claims(text, r).contradictions if c["claim"] == PROFIT_MEASURE]


@pytest.mark.parametrize(
    "text",
    [
        "Bug‘doy uchun 1 gektar hisobiga xarajat 11.275, foyda esa 4.975.",
        "Jami xarajat 2 854, daromad esa 3 850, foyda 996.",
        "2024-yilda daromad 8.11% ga o‘sgan, xarajat esa 5.32% ga.",
        "Bug‘doyning o‘rtacha narxi 3.095, paxtaniki 8.176.",
        "Xarajat rentabelligi 34.9%, sotish rentabelligi 25.87%.",  # profitability, not a measure word
    ],
)
def test_numbers_quoted_with_their_own_measure_pass(farm, text):
    assert measure_slips(text, run_tool("profitability", farm, FULL)) == []


@pytest.mark.parametrize(
    ("text", "where"),
    [
        ("Bug‘doy uchun 1 gektar hisobiga xarajat 2.148.", "tannarx (1 birlik) (bug‘doy)"),  # per tonne
        ("Paxta xarajati 8.176 ni tashkil etadi.", "o‘rtacha narx (1 birlik) (paxta)"),  # a price
        ("2024-yilda xarajatlar 5.32% o‘sgan, 2023-yilda esa 8.11% ga.", "daromad o‘"),
        ("2024-yilda xarajatlar 8.11% ga o‘sgan.", "daromad o‘"),  # revenue growth
    ],
)
def test_a_number_of_another_measure_is_flagged(farm, text, where):
    found = measure_slips(text, run_tool("profitability", farm, FULL))
    assert len(found) == 1 and where in found[0]


@pytest.mark.parametrize(
    "text",
    ["Test natijasida H0 rad etildi.", "Farq statistik ahamiyatli (p = 0.03).", "p-qiymat juda kichik."],
)
def test_test_language_in_a_profitability_text_is_flagged(farm, text):
    found = check_claims(text, run_tool("profitability", farm, FULL)).contradictions
    assert [c["claim"] for c in found] == [PROFIT_NO_TEST]


def test_profitability_rules_have_no_statistical_test_rules(farm):
    rules = interpret_rules(run_tool("profitability", farm, FULL))
    assert not any("p-qiymat bo‘yicha" in rule or "H0 orqali" in rule or "1.18e-16" in rule for rule in rules)
    assert RULE_PROFIT_PLAIN in rules and RULE_PROFIT_MEASURES in rules


def test_left_out_cost_columns_are_added_unless_the_question_names_a_cost(farm):
    """D7. Real model, 2026-12-27: «Qaysi ekin zarar ko‘rgan?» was planned with two of the cost columns."""
    params = {"revenue": "tushum", "costs": COSTS[:2], "group": "ekin"}
    tool, fixed, notes = adjust_plan("profitability", params, None, farm, "Qaysi ekin zarar ko‘rgan?")
    assert fixed["costs"] == COSTS and len(notes) == 1 and COSTS[-1] in notes[0]
    asked = "Faqat urug‘ va o‘g‘it xarajatlari bilan foyda qancha?"
    assert adjust_plan("profitability", params, None, farm, asked)[1]["costs"] == COSTS[:2]
    total = farm.assign(jami_xarajat=1.0)
    one = {**params, "costs": ["jami_xarajat"]}
    assert adjust_plan("profitability", one, None, total, "Foyda?")[1]["costs"] == ["jami_xarajat"]
    assert "jami_xarajat" not in adjust_plan("profitability", params, None, total, "Foyda?")[1]["costs"]
