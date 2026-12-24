"""VAR, impulse responses and the Johansen test as EconoAI tools: behaviour, refusals, notes, plan rule D4,
claim check and chart (no DB, no LLM). Reference values against other software are in test_analysis_golden.py.

All data here are simulated with fixed seeds (tests only, rule 6); expected outcomes follow from the
data-generating process (a stationary VAR(1); a cointegrated pair y = 2x + noise with x a random walk; two
independent random walks).
"""

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from app.analysis.assistant import adjust_plan, validate_plan
from app.analysis.charts import has_chart, render_chart
from app.analysis.claims import check_claims
from app.analysis.numbers import check_numbers
from app.analysis.structure import Structure
from app.analysis.tools import TOOLS, run_tool
from app.analysis.types import AnalysisError, result_numbers
from app.analysis.vector_ar import level_unit_roots, var_max_lag, var_min_obs

SERIES = Structure(time="yil", n_periods=80)


def rows_of(result, name):
    t = next(t for t in result.tables if t.name == name)
    return [dict(zip(t.columns, r, strict=True)) for r in t.rows]


@pytest.fixture(scope="module")
def stationary() -> pd.DataFrame:
    """VAR(1): a_t = 0.5 a_{t-1} + e1; b_t = 0.4 a_{t-1} + 0.3 b_{t-1} + e2 (a drives b, not the reverse)."""
    rng = np.random.default_rng(7)
    n = 120
    a, b = np.zeros(n), np.zeros(n)
    for t in range(1, n):
        a[t] = 0.5 * a[t - 1] + rng.normal()
        b[t] = 0.4 * a[t - 1] + 0.3 * b[t - 1] + rng.normal()
    return pd.DataFrame({"yil": np.arange(1900, 1900 + n), "a": a, "b": b})


@pytest.fixture(scope="module")
def walks() -> pd.DataFrame:
    rng = np.random.default_rng(3)
    n = 100
    x = np.cumsum(rng.normal(size=n))
    return pd.DataFrame(
        {
            "yil": np.arange(1920, 1920 + n),
            "x": x,
            "y": 2.0 * x + rng.normal(scale=0.5, size=n),  # cointegrated with x: y − 2x is stationary
            "w": np.cumsum(rng.normal(size=n)),  # independent random walk
        }
    )


def test_registered_with_planner_descriptions():
    for name in ("var", "irf", "cointegration"):
        assert name in TOOLS and TOOLS[name].description
    from app.analysis.assistant import TOOL_LABELS_UZ, tool_signatures

    s = tool_signatures()
    assert "var(columns: list[string]" in s and "irf(columns: list[string]" in s
    assert "horizon: integer = 10" in s and "det_order: -1|0 = 0" in s and '"aic"|"bic"' in s
    assert {"var", "irf", "cointegration"} <= set(TOOL_LABELS_UZ)


def test_lag_cap_by_sample_size():
    assert var_max_lag(15, 2) == 1 and var_max_lag(30, 2) == 3 and var_max_lag(55, 4) == 4
    assert var_max_lag(202, 3) == 12  # long quarterly series: at most 12
    assert var_min_obs(2) == 14 and var_max_lag(13, 2) == 0


def test_var_recovers_the_data_generating_process(stationary):
    res = run_tool("var", stationary, {"columns": ["a", "b"], "time": "yil"})
    assert res.summary["lags"] == 1 and res.summary["lag_selection"] == "AIC"
    assert res.summary["stability"] == "barqaror" and res.summary["series"] == "daraja"
    coef = {(r["equation"], r["term"]): r for r in rows_of(res, "var_coefficients")}
    assert (
        coef[("b", "a(t-1)")]["coef"] == pytest.approx(0.4, abs=0.15)
        and coef[("b", "a(t-1)")]["p_value"] < 0.01
    )
    assert coef[("a", "b(t-1)")]["p_value"] > 0.05
    assert {r["column"]: r["conclusion"] for r in rows_of(res, "stationarity")} == {
        "a": "statsionar",
        "b": "statsionar",
    }
    assert not any("statsionar bo‘lmasligi" in n for n in res.notes)
    assert any(n.startswith("Barqarorlik:") for n in res.notes)


def test_var_bic_and_fixed_lags(stationary):
    fixed = run_tool("var", stationary, {"columns": ["a", "b"], "lags": 3})
    assert fixed.summary["lags"] == 3 and fixed.summary["lag_selection"] == "qo‘lda (3)"
    assert len(rows_of(fixed, "var_coefficients")) == 2 * (1 + 2 * 3)
    assert len(rows_of(fixed, "var_stability")) == 2 * 3
    bic = run_tool("var", stationary, {"columns": ["a", "b"], "criterion": "bic", "max_lag": 4})
    assert bic.summary["lag_selection"] == "BIC" and bic.summary["max_lag_tested"] == 4
    assert [r["lag"] for r in rows_of(bic, "lag_selection")] == [0, 1, 2, 3, 4]


def test_white_noise_gets_one_lag_with_a_note():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"a": rng.normal(size=60), "b": rng.normal(size=60)})
    res = run_tool("var", df, {"columns": ["a", "b"], "criterion": "bic"})
    assert res.summary["lags"] == 1 and any("0 lagni tanladi" in n for n in res.notes)


def test_non_stationary_levels_warn_and_differences_work(walks):
    levels = run_tool("var", walks, {"columns": ["x", "w"], "time": "yil"})
    assert any("statsionar bo‘lmasligi mumkin" in n and "Birinchi farqlar" in n for n in levels.notes)
    diff = run_tool("var", walks, {"columns": ["x", "w"], "time": "yil", "differences": True})
    assert diff.summary["series"] == "1-farq" and diff.summary["stability"] == "barqaror"
    assert any("Johansen" in n and "VECM" in n for n in diff.notes)


def test_refusals_are_uzbek_and_specific(stationary):
    with pytest.raises(AnalysisError, match="kamida 14 kuzatuv kerak"):
        run_tool("var", stationary.head(13), {"columns": ["a", "b"]})
    with pytest.raises(AnalysisError, match="eng ko‘pi 3 lag mumkin"):
        run_tool("var", stationary.head(24), {"columns": ["a", "b"], "lags": 5})
    with pytest.raises(AnalysisError, match="o‘zgarmas"):
        run_tool("var", stationary.assign(c=1.0), {"columns": ["a", "c"]})
    with pytest.raises(AnalysisError, match="Kamida 2 ta turli"):
        run_tool("var", stationary, {"columns": ["a", "a"]})
    with pytest.raises(AnalysisError, match="takroriy"):
        run_tool("var", pd.concat([stationary, stationary]), {"columns": ["a", "b"], "time": "yil"})
    with pytest.raises(AnalysisError, match="tanlangan qatorlar orasida yo‘q"):
        run_tool("irf", stationary, {"columns": ["a", "b"], "impulse": "yil"})
    with pytest.raises(AnalysisError, match="Johansen testi uchun qator juda qisqa"):
        run_tool("cointegration", stationary.head(16), {"columns": ["a", "b"]})


def test_irf_pairs_bands_and_significant_steps(stationary):
    res = run_tool("irf", stationary, {"columns": ["a", "b"], "horizon": 6, "impulse": "a", "response": "b"})
    assert [s.name for s in res.series] == ["a → b"] and res.series[0].x == list(range(7))
    summary = rows_of(res, "irf_summary")[0]
    assert summary["impulse"] == "a" and summary["response"] == "b"
    assert summary["significant_steps"].startswith("0, 1") or summary["significant_steps"].startswith("1")
    reverse = run_tool("irf", stationary, {"columns": ["a", "b"], "impulse": "b", "response": "a"})
    assert rows_of(reverse, "irf_summary")[0]["impact"] == 0.0  # Cholesky: b cannot move a at step 0
    assert rows_of(reverse, "irf_summary")[0]["significant_steps"] != "0"
    for r in rows_of(res, "irf"):
        assert r["lower"] <= r["value"] <= r["upper"]
        assert r["upper"] - r["value"] == pytest.approx(r["value"] - r["lower"])
    assert res.summary["ordering"] == "a → b" and res.summary["confidence"] == 0.95
    assert any("Cholesky tartibi: a → b" in n for n in res.notes)


def test_irf_chart_svg_and_png(stationary):
    res = run_tool("irf", stationary, {"columns": ["a", "b"], "horizon": 5})
    assert has_chart("irf") and not has_chart("var") and not has_chart("cointegration")
    svg = render_chart("irf", res.model_dump(mode="json"), {}, lambda: None, "svg").decode()
    assert svg.count("a → b") == 1 and "Impuls javoblari" in svg and "95% ishonch oralig‘i" in svg
    png = render_chart("irf", res.model_dump(mode="json"), {}, lambda: None, "png")
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_cointegrated_pair_has_rank_one_independent_walks_rank_zero(walks):
    res = run_tool("cointegration", walks, {"columns": ["y", "x"], "time": "yil"})
    assert res.summary["rank_trace"] == 1 and res.summary["deterministic"] == "konstanta"
    vec = {r["column"]: r["coefficient"] for r in rows_of(res, "cointegrating_vectors")}
    assert vec["y"] == 1.0 and vec["x"] == pytest.approx(-2.0, abs=0.1)  # y − 2x
    assert any("rangi 1" in n for n in res.notes)
    none = run_tool("cointegration", walks, {"columns": ["x", "w"], "time": "yil"})
    assert none.summary["rank_trace"] == 0 and any("kointegratsiya aniqlanmadi" in n for n in none.notes)
    assert all(t.name != "cointegrating_vectors" for t in none.tables)


def test_cointegration_flags_stationary_inputs(stationary, walks):
    df = walks.assign(a=stationary["a"].iloc[:100].to_numpy())
    res = run_tool("cointegration", df, {"columns": ["x", "a"], "det_order": -1})
    assert res.summary["deterministic"] == "deterministik qismsiz"
    assert any("darajada statsionar ko‘rinadi" in n and "«a»" in n for n in res.notes)


def test_d4_var_and_irf_plans_on_non_stationary_levels_use_differences(walks):
    assert set(level_unit_roots(walks, ["x", "w"], "yil", None)) == {"x", "w"}
    _, params, _ = validate_plan({"tool": "irf", "params": {"columns": ["x", "w"]}}, _ds(walks))
    tool, adjusted, notes = adjust_plan("irf", params, SERIES, walks)
    assert adjusted["time"] == "yil" and adjusted["differences"] is True
    assert notes[0] == "vaqt ustuni «yil» qo‘yildi" and "VAR birinchi farqlar bilan hisoblandi" in notes[1]
    # the Johansen test is a test for levels: never differenced
    _, coint, _ = validate_plan(
        {"tool": "cointegration", "params": {"columns": ["yil", "x", "w"]}}, _ds(walks)
    )
    _, coint, notes = adjust_plan("cointegration", coint, SERIES, walks)
    assert coint["columns"] == ["x", "w"] and "differences" not in coint
    assert notes == [
        "vaqt ustuni «yil» test qilinadigan qatorlardan olib tashlandi",
        "vaqt ustuni «yil» qo‘yildi",
    ]


def test_d4_leaves_stationary_or_too_short_series(stationary, walks):
    _, params, notes = adjust_plan(
        "var", {"columns": ["a", "b"], "time": "yil", "lags": None}, SERIES, stationary
    )
    assert "differences" not in params and notes == []
    assert level_unit_roots(walks.head(14), ["x", "w"], "yil", None) == {}  # 13 differences: too short


def _ds(df: pd.DataFrame):
    from types import SimpleNamespace

    return SimpleNamespace(columns=[{"name": c, "type": "numeric", "missing": 0} for c in df.columns])


def test_claim_check_reads_var_stability(stationary):
    stable = run_tool("var", stationary, {"columns": ["a", "b"]})
    wrong = check_claims("VAR modeli barqaror emas, chunki ildizlar katta.", stable)
    assert [c["claim"] for c in wrong.contradictions] == ["barqaror emas deb yozilgan"]
    assert (
        check_claims("Model barqaror: barcha ildizlar birlik doiradan ichkarida.", stable).contradictions
        == []
    )
    # JMulTi's VAR(4) on the macrodata levels has a root |z| = 0.9958 < 1 (test_analysis_golden.py)
    macro = sm.datasets.macrodata.load_pandas().data[["realcons", "realgdp", "realinv"]]
    unstable = run_tool("var", macro, {"columns": list(macro.columns), "lags": 4})
    assert unstable.summary["stability"] == "barqaror emas"
    found = check_claims("VAR modeli barqaror.", unstable).contradictions
    assert [(c["subject"], c["claim"]) for c in found] == [("VAR barqarorligi", "barqaror deb yozilgan")]
    assert check_claims("VAR modeli barqaror emas.", unstable).contradictions == []
    # economic wording without the model, hedges and conditionals are not judged
    assert check_claims("Iqtisodiy o‘sish barqaror bo‘ldi.", stable).contradictions == []
    assert check_claims("Agar model barqaror emas bo‘lsa, javoblar ishonchsiz.", stable).contradictions == []


def test_claim_check_reads_the_johansen_rank(walks):
    one = run_tool("cointegration", walks, {"columns": ["y", "x"]})
    zero = run_tool("cointegration", walks, {"columns": ["x", "w"]})
    assert check_claims("Qatorlar orasida kointegratsiya mavjud: 1 ta munosabat.", one).contradictions == []
    found = check_claims("Trace testi bo‘yicha kointegratsiya yo‘q.", one).contradictions
    assert [c["claim"] for c in found] == ["kointegratsiya yo‘q deb yozilgan"]
    found = check_claims(
        "Bu qatorlar kointegratsiyalangan, uzoq muddatli bog‘liqlik bor.", zero
    ).contradictions
    assert [c["claim"] for c in found] == ["kointegratsiya bor deb yozilgan"]
    assert check_claims("Kointegratsiya aniqlanmadi (rang 0).", zero).contradictions == []
    # the H0 wording itself and hedged sentences are not claims
    assert check_claims("H0: kointegratsiya yo‘q (r ≤ 0) rad etildi.", one).contradictions == []
    assert (
        check_claims("Kointegratsiya bor bo‘lishi mumkin, lekin tanlanma kichik.", zero).contradictions == []
    )


def test_numbers_quoted_from_the_results_are_verified(stationary, walks):
    res = run_tool("irf", stationary, {"columns": ["a", "b"], "impulse": "a", "response": "b", "horizon": 4})
    s = rows_of(res, "irf_summary")[0]
    text = f"«a» zarbasiga «b» ning eng katta javobi {s['peak']:.4f} ({s['peak_step']}-davrda)."
    check = check_numbers(text, result_numbers(res))
    assert check.unverified == [] and check.checked == 2
    jo = run_tool("cointegration", walks, {"columns": ["y", "x"]})
    tr = rows_of(jo, "johansen_trace")[0]
    text = f"Trace statistikasi {tr['statistic']:.2f}, 5% kritik qiymat {tr['crit_5']:.2f}; qiymat 99.12."
    assert check_numbers(text, result_numbers(jo)).unverified == ["99.12"]
