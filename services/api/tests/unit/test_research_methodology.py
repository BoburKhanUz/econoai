"""Methodology assistant: catalogue integrity, answer validation and the deterministic hypothesis verdict."""

import re
from types import SimpleNamespace

import pytest

from app.analysis.assistant import PlanError
from app.analysis.types import AnalysisResult, Table
from app.research.methodology import (
    HypothesisSpec,
    h0_h1,
    parse_object,
    tool_params,
    validate_answer,
    verdict,
)
from app.research.methods_kb import METHODS, catalog_for_prompt

DS = SimpleNamespace(
    title="Hududlar",
    rows=60,
    columns=[{"name": n, "type": "number"} for n in ("Hudud", "Yil", "YHM", "Investitsiya", "Mehnat")],
)
COLS = ["term", "coef", "std_err", "t", "p_value", "ci_low", "ci_high"]


def test_every_method_has_a_doi_and_a_known_tool():
    from app.analysis.tools import TOOLS

    for m in METHODS.values():
        assert m.refs, m.id
        for r in m.refs:
            assert re.fullmatch(r"10\.\d{4,9}/\S+", r.doi), r.doi
        assert m.tool is None or m.tool in TOOLS
    assert "panel_fe_re" in catalog_for_prompt() and "(EconoAI vositasi: did)" in catalog_for_prompt()


def test_catalog_marks_a_method_without_a_tool(monkeypatch):
    """Every catalogued method has a tool since `did` was added; the «not yet» wording stays for new ones."""
    from dataclasses import replace

    from app.research import methods_kb

    m = methods_kb.METHODS["difference_in_differences"]
    monkeypatch.setitem(methods_kb.METHODS, m.id, replace(m, tool=None))
    assert "EconoAI da hozircha yo‘q" in catalog_for_prompt()
    assert methods_kb.METHODS[m.id].as_dict()["available"] is False


def test_h0_h1_and_params_are_built_by_code():
    h0, h1 = h0_h1("YHM", "Investitsiya", "-")
    assert h0 == "H0: «Investitsiya» ning «YHM» ga ta’siri yo‘q (β = 0)."
    assert "salbiy" in h1 and "β < 0" in h1
    h = HypothesisSpec(
        statement="Investitsiya YHM ni oshiradi", y="YHM", x_main="Investitsiya",
        controls=["Mehnat", "Investitsiya"], expected_sign="+", tool="panel", entity="Hudud", time="Yil",
    )  # fmt: skip
    assert tool_params(h) == {
        "y": "YHM", "x": ["Investitsiya", "Mehnat"], "entity": "Hudud", "time": "Yil", "model": "compare",
        "time_effects": False,
    }  # fmt: skip
    assert tool_params(h.model_copy(update={"time_effects": True}))["time_effects"] is True


def test_validate_answer_keeps_catalogue_methods_and_resolves_columns():
    data = {
        "methods": [{"id": "panel_fe_re", "why": "Hududlar paneli"}, {"id": "neural_net"}, "panel_fe_re"],
        "research_questions": ["Investitsiya YHM ni oshiradimi?", "  ", "Investitsiya YHM ni oshiradimi?"],
        "hypotheses": [
            {"statement": "Investitsiya YHM ni oshiradi", "y": "yhm", "x_main": "Investitsiya",
             "controls": ["Mehnat"], "expected_sign": "+", "tool": "panel", "entity": "Hudud", "time": "Yil"},
            {"statement": "Yo‘q ustun", "y": "YHM", "x_main": "Eksport", "expected_sign": "+", "tool": "ols"},
            {"statement": "Panel kalitsiz", "y": "YHM", "x_main": "Mehnat", "expected_sign": "+",
             "tool": "panel"},
        ],
    }  # fmt: skip
    out = validate_answer(data, DS)
    assert [m["id"] for m in out["methods"]] == ["panel_fe_re"]
    assert out["methods"][0]["refs"][0]["url"] == "https://doi.org/10.2307/1913827"
    assert out["research_questions"] == ["Investitsiya YHM ni oshiradimi?"]
    [h] = out["hypotheses"]
    assert h["n"] == 1 and h["testable"] and h["y"] == "YHM" and h["corrections"] == ["yhm → YHM"]
    assert h["params"]["x"] == ["Investitsiya", "Mehnat"]
    assert h["spec"]["y"] == "YHM" and h["spec"]["entity"] == "Hudud"
    assert any("neural_net" in d for d in out["dropped"])
    assert any("Eksport" in d for d in out["dropped"]) and any("entity" in d for d in out["dropped"])


def test_duplicate_hypotheses_are_dropped_whatever_the_wording():
    # seen with the real local model: H1 and H2 had the same y, x, controls, tool and sign
    base = {"y": "YHM", "x_main": "Investitsiya", "controls": ["Mehnat"], "expected_sign": "+",
            "tool": "panel", "entity": "Hudud", "time": "Yil"}  # fmt: skip
    data = {
        "methods": [{"id": "panel_fe_re"}],
        "hypotheses": [
            {**base, "statement": "Investitsiya YHM ni oshiradi"},
            {**base, "statement": "Investitsiya jon boshiga YHM ga ijobiy ta’sir ko‘rsatadi", "y": "yhm"},
            {**base, "statement": "Investitsiya YHM ni kamaytiradi", "expected_sign": "-"},
            {**base, "statement": "Mehnatsiz model", "controls": []},
        ],
    }
    out = validate_answer(data, DS)
    assert [h["statement"] for h in out["hypotheses"]] == [
        "Investitsiya YHM ni oshiradi",
        "Investitsiya YHM ni kamaytiradi",
        "Mehnatsiz model",
    ]
    assert [h["n"] for h in out["hypotheses"]] == [1, 2, 3]
    assert any(d.startswith("Takroriy gipoteza") for d in out["dropped"])


def test_without_dataset_hypotheses_are_text_only():
    data = {"methods": [], "hypotheses": [{"statement": "Inflyatsiya o‘sishni sekinlashtiradi",
            "y": "iqtisodiy o‘sish", "x_main": "inflyatsiya", "expected_sign": "-"}]}  # fmt: skip
    [h] = validate_answer(data, None)["hypotheses"]
    assert h["testable"] is False and h["params"] is None and "β < 0" in h["h1"]


def test_nothing_usable_raises_for_repair():
    with pytest.raises(PlanError):
        validate_answer({"methods": [{"id": "x"}], "hypotheses": []}, DS)
    with pytest.raises(PlanError):  # a dataset was given but every hypothesis is invalid
        validate_answer(
            {"methods": [{"id": "ols_robust"}],
             "hypotheses": [{"statement": "Q ga W", "y": "Q", "x_main": "W", "expected_sign": "+",
                             "tool": "ols"}]},
            DS,
        )  # fmt: skip


def test_parse_object_accepts_fences_and_rejects_garbage():
    assert parse_object('Mana:\n```json\n{"methods": []}\n```') == {"methods": []}
    with pytest.raises(PlanError):
        parse_object("JSON yo‘q")


def ols_result(coef, p) -> dict:
    return AnalysisResult(
        tool="ols",
        n_obs=30,
        tables=[Table(name="coefficients", columns=COLS, rows=[["x", coef, 0.1, 2, p, 0, 1]])],
    ).model_dump(mode="json")


@pytest.mark.parametrize(
    ("coef", "p", "sign", "status"),
    [(0.8, 0.001, "+", "supported"), (-0.8, 0.001, "+", "opposite"), (0.8, 0.3, "+", "not_significant"),
     (-0.5, 0.01, "-", "supported")],
)  # fmt: skip
def test_ols_verdict(coef, p, sign, status):
    v = verdict(ols_result(coef, p), "ols", "x", sign, 0.05)
    assert v["status"] == status and v["coef"] == coef and v["p_value"] == p
    assert "(ikki tomonlama)" in v["explanation"]


def test_alpha_changes_the_verdict():
    assert verdict(ols_result(0.8, 0.03), "ols", "x", "+", 0.01)["status"] == "not_significant"


def panel_result(hausman_p) -> dict:
    tables = [
        Table(name="coefficients_fe", columns=COLS, rows=[["x", 0.5, 0.1, 5, 0.001, 0.3, 0.7]]),
        Table(name="coefficients_re", columns=COLS, rows=[["x", -0.2, 0.1, -2, 0.2, -0.4, 0]]),
    ]
    summary = {"hausman_p": hausman_p} if hausman_p is not None else {}
    return AnalysisResult(tool="panel", n_obs=60, summary=summary, tables=tables).model_dump(mode="json")


def test_panel_verdict_follows_hausman():
    fe = verdict(panel_result(0.01), "panel", "x", "+", 0.05)
    assert (
        fe["model"] == "fe" and fe["status"] == "supported" and "fixed effects tanlandi" in fe["explanation"]
    )
    re_ = verdict(panel_result(0.4), "panel", "x", "+", 0.05)
    assert re_["model"] == "re" and re_["status"] == "not_significant"
    no_h = verdict(panel_result(None), "panel", "x", "+", 0.05)
    assert no_h["model"] == "fe" and "Hausman testi hisoblanmadi" in no_h["model_reason"]


def test_missing_term_is_not_estimated():
    assert verdict(ols_result(1, 0.01), "ols", "z", "+", 0.05)["status"] == "not_estimated"
