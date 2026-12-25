"""FEVD, Engle–Granger and difference-in-differences as EconoAI tools: behaviour, refusals, notes, planner
registry and plan validation, plan rules, number/claim checks and charts (no DB, no LLM). Reference values
against other software (R `vars`, Stata `egranger`, a numpy CR1 sandwich) are in test_analysis_golden.py.

All data here are simulated with fixed seeds (tests only, rule 6); expected outcomes follow from the
data-generating process.
"""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from app.analysis.assistant import (
    TOOL_LABELS_UZ,
    PlanError,
    adjust_plan,
    context_texts,
    tool_signatures,
    validate_plan,
)
from app.analysis.charts import has_chart, render_chart
from app.analysis.claims import check_claims
from app.analysis.numbers import check_numbers
from app.analysis.structure import Structure
from app.analysis.tools import TOOLS, run_tool
from app.analysis.types import AnalysisError, result_numbers
from app.research.methods_kb import METHODS

SERIES = Structure(time="yil", n_periods=100)
PANEL = Structure(time="yil", entity="hudud", n_entities=20, n_periods=10)


def rows_of(result, name):
    t = next(t for t in result.tables if t.name == name)
    return [dict(zip(t.columns, r, strict=True)) for r in t.rows]


def _ds(df: pd.DataFrame):
    types = {c: ("numeric" if pd.api.types.is_numeric_dtype(df[c]) else "text") for c in df.columns}
    return SimpleNamespace(
        title="Test", rows=len(df), columns=[{"name": c, "type": types[c], "missing": 0} for c in df.columns]
    )


@pytest.fixture(scope="module")
def stationary() -> pd.DataFrame:
    """VAR(1): a drives b (a_t = 0.5 a_{t-1} + e1; b_t = 0.6 a_{t-1} + 0.3 b_{t-1} + e2)."""
    rng = np.random.default_rng(7)
    n = 150
    a, b = np.zeros(n), np.zeros(n)
    for t in range(1, n):
        a[t] = 0.5 * a[t - 1] + rng.normal()
        b[t] = 0.6 * a[t - 1] + 0.3 * b[t - 1] + rng.normal()
    return pd.DataFrame({"yil": np.arange(1870, 1870 + n), "a": a, "b": b})


@pytest.fixture(scope="module")
def walks() -> pd.DataFrame:
    rng = np.random.default_rng(3)
    n = 100
    x = np.cumsum(rng.normal(size=n))
    return pd.DataFrame(
        {
            "yil": np.arange(1920, 1920 + n),
            "x": x,
            "y": 2.0 * x + rng.normal(scale=0.5, size=n),  # cointegrated with x
            "w": np.cumsum(rng.normal(size=n)),  # independent random walk
            "s": rng.normal(size=n),  # stationary noise
            "v": np.cumsum(np.random.default_rng(22).normal(size=n)),  # another independent random walk
        }
    )


def did_frame(effect: float = 2.0, seed: int = 5, staggered: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(20):
        treated = int(i < 8)
        start = 2015 + (i % 3 if staggered else 0)
        a = rng.normal(0, 1.5)
        for t in range(2010, 2020):
            post = int(t >= start) if treated else int(t >= 2015)
            y = a + 0.2 * (t - 2010) + effect * treated * post + rng.normal(scale=0.7)
            rows.append(
                {"hudud": f"H{i}", "yil": t, "tajriba": treated, "keyin": post, "z": rng.normal(), "y": y}
            )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ registry and planner


def test_new_tools_are_registered_for_the_planner():
    for name in ("fevd", "engle_granger", "did"):
        assert name in TOOLS and TOOLS[name].description and name in TOOL_LABELS_UZ
    s = tool_signatures()
    assert "fevd(columns: list[string]" in s and "horizon: integer = 10" in s
    assert "engle_granger(y: string, x: string" in s and 'trend: "c"|"ct" = "c"' in s
    assert "did(y: string, treated: string, post: string|null = null" in s
    assert "fixed_effects: boolean = false" in s and "controls: list[string] = []" in s
    assert "farqlar farqi" in TOOLS["did"].description and "FEVD" in TOOLS["fevd"].description


def test_methods_catalogue_points_to_the_new_tools():
    assert METHODS["difference_in_differences"].tool == "did"
    assert "engle_granger" in METHODS["cointegration"].when_uz
    assert "FEVD" in METHODS["granger_var"].when_uz
    assert all(m.tool is None or m.tool in TOOLS for m in METHODS.values())


def test_plan_validation_resolves_did_columns_and_fills_defaults():
    df = did_frame()
    tool, params, fixes = validate_plan(
        {"tool": "did", "params": {"y": "Y", "treated": "tajriba", "post": "keyin", "controls": ["Z"]}},
        _ds(df),
    )
    assert tool == "did" and params["fixed_effects"] is False and params["entity"] is None
    assert params["y"] == "y" and params["controls"] == ["z"] and fixes == ["Y → y", "Z → z"]


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"y": "y", "treated": "tajriba"}, "Davr belgisini kiriting"),
        ({"y": "y", "treated": "tajriba", "post": "keyin", "treatment_start": 2015}, "faqat bittasini"),
        ({"y": "y", "treated": "tajriba", "treatment_start": 2015}, "vaqt ustuni"),
        ({"y": "y", "treated": "tajriba", "post": "keyin", "fixed_effects": True}, "Fixed effects uchun"),
        ({"y": "y", "treated": "y", "post": "keyin"}, "farq qilishi kerak"),
        ({"y": "y", "treated": "tajriba", "post": "keyin", "controls": ["keyin"]}, "Nazorat o‘zgaruvchilari"),
        ({"y": "y", "treated": "guruh", "post": "keyin"}, "Bunday ustun yo‘q: guruh"),
    ],
)
def test_plan_validation_rejects_invalid_did_designs(params, message):
    with pytest.raises(PlanError, match=message):
        validate_plan({"tool": "did", "params": params}, _ds(did_frame()))


def test_plan_validation_rules_for_engle_granger_and_irf(walks):
    with pytest.raises(PlanError, match="x va y turli"):
        validate_plan({"tool": "engle_granger", "params": {"y": "x", "x": "x"}}, _ds(walks))
    with pytest.raises(PlanError, match="«x»"):
        validate_plan({"tool": "engle_granger", "params": {"y": "y"}}, _ds(walks))  # x missing
    with pytest.raises(PlanError, match="impulse"):
        validate_plan({"tool": "irf", "params": {"columns": ["x", "y"], "impulse": "w"}}, _ds(walks))
    _, params, _ = validate_plan({"tool": "engle_granger", "params": {"y": "y", "x": "x"}}, _ds(walks))
    assert params == {"y": "y", "x": "x", "time": None, "trend": "c", "lags": None}


def test_plan_rules_time_column_and_differencing_for_fevd(walks, stationary):
    _, params, _ = validate_plan({"tool": "fevd", "params": {"columns": ["yil", "x", "w"]}}, _ds(walks))
    tool, adjusted, notes = adjust_plan("fevd", params, SERIES, walks)
    assert tool == "fevd" and adjusted["columns"] == ["x", "w"] and adjusted["time"] == "yil"
    assert adjusted["differences"] is True and "VAR birinchi farqlar bilan hisoblandi" in notes[-1]
    _, kept, notes = adjust_plan("fevd", {"columns": ["a", "b"], "time": "yil"}, SERIES, stationary)
    assert "differences" not in kept and notes == []


def test_plan_rules_engle_granger_gets_time_but_is_never_differenced(walks):
    _, params, _ = validate_plan({"tool": "engle_granger", "params": {"y": "y", "x": "x"}}, _ds(walks))
    _, adjusted, notes = adjust_plan("engle_granger", params, SERIES, walks)
    assert adjusted["time"] == "yil" and "differences" not in adjusted
    assert notes == ["vaqt ustuni «yil» qo‘yildi"]


def test_plan_rules_did_on_panel_gets_entity_and_time():
    df = did_frame()
    _, params, _ = validate_plan(
        {"tool": "did", "params": {"y": "y", "treated": "tajriba", "post": "keyin"}}, _ds(df)
    )
    _, adjusted, notes = adjust_plan("did", params, PANEL, df)
    assert adjusted["entity"] == "hudud" and adjusted["time"] == "yil"
    assert notes == [
        "obyekt ustuni «hudud» qo‘yildi (farqlar farqi, panel ma’lumot)",
        "vaqt ustuni «yil» qo‘yildi (farqlar farqi, panel ma’lumot)",
    ]
    _, same, notes = adjust_plan("did", params, SERIES, df)  # not panel data: left as it is
    assert same["entity"] is None and notes == []


# ------------------------------------------------------------------ FEVD


def test_fevd_shares_follow_the_data_generating_process(stationary):
    res = run_tool("fevd", stationary, {"columns": ["a", "b"], "horizon": 8, "time": "yil"})
    s = {(r["response"], r["impulse"]): r for r in rows_of(res, "fevd_summary")}
    # a is first in the Cholesky order and is not driven by b: its variance is (almost) all its own shock
    assert s[("a", "a")]["share_first"] == pytest.approx(1.0) and s[("a", "b")]["share_first"] == 0.0
    assert s[("a", "a")]["share_last"] > 0.95
    # a drives b: the share of a's shock in b's forecast error grows with the horizon
    assert s[("b", "a")]["share_last"] > s[("b", "a")]["share_first"] and s[("b", "a")]["share_last"] > 0.2
    assert len(rows_of(res, "fevd")) == 2 * 8 * 2 and res.summary["horizon"] == 8
    assert res.summary["ordering"] == "a → b" and any(
        n.startswith("Cholesky tartibi: a → b") for n in res.notes
    )
    assert [s.name for s in res.series] == ["a → a", "b → a", "a → b", "b → b"]
    reordered = run_tool("fevd", stationary, {"columns": ["b", "a"], "horizon": 8})
    first = {(r["response"], r["impulse"]): r["share_first"] for r in rows_of(reordered, "fevd_summary")}
    assert first[("b", "b")] == pytest.approx(1.0)  # the ordering changes the result (stated in the notes)


def test_fevd_refusals_and_differences_note(walks):
    with pytest.raises(AnalysisError, match="qator juda qisqa"):
        run_tool("fevd", walks.head(8), {"columns": ["x", "w"]})
    res = run_tool("fevd", walks, {"columns": ["x", "w"], "differences": True, "horizon": 4})
    assert any("1-farqlar prognoz xatosi" in n for n in res.notes)


def test_fevd_chart_uses_the_irf_panels(stationary):
    res = run_tool("fevd", stationary, {"columns": ["a", "b"], "horizon": 5})
    assert has_chart("fevd")
    svg = render_chart("fevd", res.model_dump(mode="json"), {}, lambda: None, "svg").decode()
    assert "Prognoz xatosi dispersiyasi ulushlari" in svg and svg.count("a → b") == 1
    assert "ishonch oralig‘i" not in svg  # no band for variance shares
    png = render_chart("fevd", res.model_dump(mode="json"), {}, lambda: None, "png")
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


# ------------------------------------------------------------------ Engle–Granger


def test_engle_granger_finds_the_cointegrated_pair_only(walks):
    res = run_tool("engle_granger", walks, {"y": "y", "x": "x", "time": "yil"})
    assert res.summary["cointegration"] == "aniqlandi" and res.summary["p_value"] < 0.01
    main, reverse = rows_of(res, "engle_granger")
    assert main["direction"] == "y ~ x" and reverse["direction"] == "x ~ y"
    assert main["conclusion"] == "H0 rad etildi" and main["crit_1"] < main["crit_5"] < main["crit_10"] < 0
    coef = {r["term"]: r["coef"] for r in rows_of(res, "cointegrating_regression")}
    assert coef["x"] == pytest.approx(2.0, abs=0.05) and set(coef) == {"x", "const"}
    assert res.summary["lag_selection"] == "AIC" and any("AIC bo‘yicha" in n for n in res.notes)
    none = run_tool("engle_granger", walks, {"y": "x", "x": "v", "trend": "ct"})
    assert none.summary["cointegration"] == "aniqlanmadi" and none.summary["p_value"] > 0.05
    assert set(r["term"] for r in rows_of(none, "cointegrating_regression")) == {"v", "const", "trend"}
    assert any("kointegratsiya aniqlanmadi" in n for n in none.notes)


def test_engle_granger_i1_precheck_warnings(walks):
    res = run_tool("engle_granger", walks, {"y": "x", "x": "s"})
    assert any("darajada statsionar ko‘rinadi" in n and "«s»" in n for n in res.notes)
    levels = {(r["column"], r["series"]): r["conclusion"] for r in rows_of(res, "stationarity")}
    assert levels[("s", "daraja")] == "statsionar" and levels[("x", "daraja")] == "birlik ildiz rad etilmadi"
    i2 = walks.assign(z=np.cumsum(np.cumsum(np.random.default_rng(9).normal(size=len(walks)))))
    res = run_tool("engle_granger", i2, {"y": "z", "x": "x"})
    assert any("I(2)?" in n and "«z»" in n for n in res.notes)


def test_engle_granger_refusals(walks):
    with pytest.raises(AnalysisError, match="kamida 20 kuzatuv"):
        run_tool("engle_granger", walks.head(15), {"y": "y", "x": "x"})
    with pytest.raises(AnalysisError, match="12 lag bilan"):
        run_tool("engle_granger", walks.head(30), {"y": "y", "x": "x", "lags": 12})
    with pytest.raises(AnalysisError, match="x va y turli"):
        run_tool("engle_granger", walks, {"y": "y", "x": "y"})
    with pytest.raises(AnalysisError, match="kollinear"):
        run_tool("engle_granger", walks.assign(v=3 * walks["x"] + 1), {"y": "v", "x": "x"})


# ------------------------------------------------------------------ difference-in-differences


def test_did_estimates_the_effect_with_cluster_robust_inference():
    df = did_frame(effect=2.0)
    params = {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "hudud", "time": "yil"}
    res = run_tool("did", df, params)
    s = res.summary
    assert s["did_ci_low"] < 2.0 < s["did_ci_high"] and s["did_p_value"] < 0.001
    assert s["cov_type"] == "klaster (obyekt)" and s["clusters"] == 20 and s["treated_entities"] == 8
    assert s["periods"] == 10 and s["pre_periods"] == 5 and s["fixed_effects"] == "yo‘q"
    means = rows_of(res, "did_means")
    assert [r["group"] for r in means] == ["Tajriba guruhi", "Nazorat guruhi", "Farq (tajriba − nazorat)"]
    assert means[2]["change"] == pytest.approx(s["did_coef"], abs=1e-9)  # no controls, no FE: the 2×2 DiD
    periods = rows_of(res, "group_means")
    assert [r["phase"] for r in periods] == ["oldin"] * 5 + ["keyin"] * 5 and periods[0]["period"] == 2010
    trend = rows_of(res, "pre_trend")[0]
    assert trend["periods"] == 5 and trend["conclusion"].startswith("H0 rad etilmadi")
    assert [x.name for x in res.series] == ["Tajriba guruhi", "Nazorat guruhi"]
    assert any("parallel trendlar farazi" in n for n in res.notes)
    assert not any("Klasterlar soni kam" in n for n in res.notes)  # 20 clusters, 8 treated: enough
    fe = run_tool("did", df, {**params, "fixed_effects": True, "controls": ["z"]})
    terms = [r["term"] for r in rows_of(fe, "coefficients")]
    assert terms == ["farqlar_farqi", "z"]  # group, period and constant are absorbed by the fixed effects
    assert any("fixed effects ga singib ketdi" in n for n in fe.notes)
    assert fe.summary["did_ci_low"] < 2.0 < fe.summary["did_ci_high"]


def test_did_without_effect_or_entity():
    df = did_frame(effect=0.0, seed=8)
    res = run_tool("did", df, {"y": "y", "treated": "tajriba", "treatment_start": 2015, "time": "yil"})
    assert res.summary["did_p_value"] > 0.05 and res.summary["cov_type"] == "HC1"
    assert res.summary["did_term"] == "tajriba × yil ≥ 2015"
    assert any("klasterlanmagan" in n for n in res.notes) and any("ahamiyatsiz" in n for n in res.notes)
    bare = run_tool("did", df, {"y": "y", "treated": "tajriba", "post": "keyin"})
    assert [t.name for t in bare.tables] == ["coefficients", "did_means"] and bare.series == []
    assert any("Vaqt ustuni berilmagan" in n for n in bare.notes)


def test_did_flags_a_pre_trend_and_staggered_adoption():
    df = did_frame()
    pre = df["yil"] < 2015
    trended = df.assign(y=df["y"] + np.where(pre & (df["tajriba"] == 1), 0.8 * (df["yil"] - 2010), 0.0))
    res = run_tool(
        "did", trended, {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "hudud", "time": "yil"}
    )
    assert rows_of(res, "pre_trend")[0]["conclusion"].startswith("H0 rad etildi")
    assert any("farazi shubhali" in n for n in res.notes) and res.summary["pre_trend_p_value"] < 0.05
    stag = run_tool(
        "did",
        did_frame(staggered=True),
        {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "hudud", "time": "yil"},
    )
    assert any("Goodman-Bacon" in n for n in stag.notes)
    assert not any("Goodman-Bacon" in n for n in res.notes)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.assign(tajriba=1), "nazorat guruhi yo‘q"),
        (lambda d: d.assign(tajriba=0), "tajriba guruhi yo‘q"),
        (lambda d: d.assign(keyin=1), "siyosatdan oldingi davr yo‘q"),
        (lambda d: d.assign(keyin=0), "siyosatdan keyingi davr yo‘q"),
        (lambda d: d[~((d["tajriba"] == 0) & (d["keyin"] == 1))], "nazorat guruhining keyingi davri"),
        (lambda d: d.assign(tajriba=d["tajriba"] * 2), "faqat 0 va 1"),
    ],
)
def test_did_invalid_designs_are_refused_in_uzbek(change, message):
    with pytest.raises(AnalysisError, match=message):
        run_tool("did", change(did_frame()), {"y": "y", "treated": "tajriba", "post": "keyin"})


def test_did_refuses_collinear_controls_and_missing_columns():
    df = did_frame().assign(nusxa=lambda d: d["tajriba"] * 3.0)
    with pytest.raises(AnalysisError, match="chiziqli bog‘liq"):
        run_tool("did", df, {"y": "y", "treated": "tajriba", "post": "keyin", "controls": ["nusxa"]})
    with pytest.raises(AnalysisError, match="Ustun topilmadi"):
        run_tool("did", df, {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "viloyat"})


def test_did_chart_shows_both_groups_and_the_policy_start():
    res = run_tool(
        "did",
        did_frame(),
        {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "hudud", "time": "yil"},
    )
    assert has_chart("did")
    svg = render_chart("did", res.model_dump(mode="json"), {}, lambda: None, "svg").decode()
    assert "Tajriba guruhi" in svg and "Nazorat guruhi" in svg and "siyosat boshlanishi" in svg
    bare = run_tool("did", did_frame(), {"y": "y", "treated": "tajriba", "post": "keyin"})
    from app.analysis.charts import NoChart

    with pytest.raises(NoChart):
        render_chart("did", bare.model_dump(mode="json"), {}, lambda: None, "svg")


# ------------------------------------------------------------------ number and claim checks


def test_numbers_quoted_from_the_new_results_are_verified(stationary, walks):
    fe = run_tool("fevd", stationary, {"columns": ["a", "b"], "horizon": 6})
    share = next(r for r in rows_of(fe, "fevd_summary") if r["response"] == "b" and r["impulse"] == "a")
    text = f"6-davrda «b» prognoz xatosining {share['share_last'] * 100:.1f}% «a» zarbasiga to‘g‘ri keladi."
    check = check_numbers(text, result_numbers(fe))
    assert check.unverified == [] and check.checked == 2
    eg = run_tool("engle_granger", walks, {"y": "y", "x": "x"})
    st, c5 = eg.summary["statistic"], eg.summary["crit_5"]
    text = f"Engle–Granger statistikasi {st:.3f}, 5% kritik qiymat {c5:.2f}."
    assert check_numbers(text, result_numbers(eg)).unverified == []
    did = run_tool("did", did_frame(), {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "hudud"})
    s = did.summary
    text = (
        f"Farqlar farqi bahosi {s['did_coef']:.3f} (standart xato {s['did_std_err']:.3f}, 95% oraliq "
        f"{s['did_ci_low']:.2f}–{s['did_ci_high']:.2f}); ta’sir 3.14 ga teng."
    )
    params = {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "hudud"}
    ds = _ds(did_frame())
    assert check_numbers(text, result_numbers(did), context_texts(None, params, did, ds)).unverified == [
        "3.14"
    ]


def test_claim_check_reads_the_did_coefficient():
    """The DiD table is named `coefficients`, so the existing coefficient check judges its significance."""
    null = run_tool(
        "did",
        did_frame(effect=0.0, seed=8),
        {"y": "y", "treated": "tajriba", "post": "keyin", "entity": "hudud"},
    )
    assert null.summary["did_p_value"] > 0.05
    found = check_claims("Farqlar farqi koeffitsienti ahamiyatli va natijani oshiradi.", null).contradictions
    assert found and found[0]["subject"] == "farqlar_farqi"
    assert check_claims("Farqlar farqi koeffitsienti 5% darajada ahamiyatsiz.", null).contradictions == []
