"""Golden tests through EconoAI's own tool functions (stage-3 acceptance).

References (published, independent of the libraries under test):
- NIST StRD "Longley" certified regression values: https://www.itl.nist.gov/div898/strd/lls/data/Longley.shtml
- Grunfeld investment data, 10 firms 1935-1954 (Baltagi, Econometric Analysis of Panel Data, Table 2.1;
  identical to Stata `xtreg` on `webuse grunfeld`). Same values as spikes/03_econometrics/test_golden.py.
The datasets ship with statsmodels (public reference data, used only in tests).
"""

import pytest
import statsmodels.api as sm

from app.analysis.tools import run_tool

NIST_LONGLEY = {
    "const": (-3482258.63459582, 890420.383607373),
    "GNPDEFL": (15.0618722713733, 84.9149257747669),
    "GNP": (-0.358191792925910e-01, 0.334910077722432e-01),
    "UNEMP": (-2.02022980381683, 0.488399681651699),
    "ARMED": (-1.03322686717359, 0.214274163161675),
    "POP": (-0.511041056535807e-01, 0.226073200069370),
    "YEAR": (1829.15146461355, 455.478499142212),
}
NIST_LONGLEY_R2 = 0.995479004577296

GRUNFELD = {
    "fe": {"value": 0.1101238, "capital": 0.3100653},
    "re": {"const": -57.83441, "value": 0.1097811, "capital": 0.3081130},
    "pooled": {"const": -42.71437, "value": 0.1155622, "capital": 0.2306785},
}


def coefs(result, table_name):
    t = next(t for t in result.tables if t.name == table_name)
    i_coef, i_se = t.columns.index("coef"), t.columns.index("std_err")
    return {r[0]: (r[i_coef], r[i_se]) for r in t.rows}


@pytest.fixture(scope="module")
def longley_df():
    ds = sm.datasets.longley.load_pandas()
    return ds.data


def test_ols_matches_nist_longley(longley_df):
    res = run_tool(
        "ols",
        longley_df,
        {"y": "TOTEMP", "x": ["GNPDEFL", "GNP", "UNEMP", "ARMED", "POP", "YEAR"], "robust": "none"},
    )
    got = coefs(res, "coefficients")
    for term, (coef, se) in NIST_LONGLEY.items():
        assert got[term][0] == pytest.approx(coef, rel=1e-7), term
        assert got[term][1] == pytest.approx(se, rel=1e-7), term
    assert res.summary["r_squared"] == pytest.approx(NIST_LONGLEY_R2, rel=1e-9)
    assert res.n_obs == 16
    assert any("Multikollinearlik" in n for n in res.notes)  # Longley is ill-conditioned on purpose


@pytest.fixture(scope="module")
def grunfeld_df():
    df = sm.datasets.grunfeld.load_pandas().data
    df = df[df["firm"] != "American Steel"].copy()  # statsmodels ships 11 firms; Baltagi uses 10
    df["year"] = df["year"].astype(int)
    assert df["firm"].nunique() == 10 and len(df) == 200
    return df


def test_panel_matches_baltagi_grunfeld(grunfeld_df):
    res = run_tool(
        "panel",
        grunfeld_df,
        {"y": "invest", "x": ["value", "capital"], "entity": "firm", "time": "year", "model": "compare"},
    )
    for kind, expected in GRUNFELD.items():
        got = coefs(res, f"coefficients_{kind}")
        for term, v in expected.items():
            assert got[term][0] == pytest.approx(v, rel=1e-4 if kind == "re" else 1e-5), (kind, term)
    assert res.summary["entities"] == 10 and res.summary["periods"] == 20 and res.n_obs == 200
    # Hausman: computed, valid range. (No published reference value is asserted here.)
    assert res.summary["hausman_df"] == 2 and 0 <= res.summary["hausman_p"] <= 1
    # the FE/RE decision is made by the program and stated in a note (not left to the AI interpretation)
    expected = "fe" if res.summary["hausman_p"] < 0.05 else "re"
    assert res.summary["preferred_model"] == expected
    assert any(n.startswith("Hausman testi p = ") and f"({expected.upper()})" in n for n in res.notes)


def test_panel_time_effects_in_every_model(grunfeld_df):
    """time_effects=True: pooled and RE get period dummies too, so FE/RE/Hausman compare one specification.

    Reference: statsmodels OLS with year dummies (pooled) and with firm + year dummies (two-way FE, LSDV).
    """
    res = run_tool(
        "panel",
        grunfeld_df,
        {
            "y": "invest",
            "x": ["value", "capital"],
            "entity": "firm",
            "time": "year",
            "model": "compare",
            "time_effects": True,
        },
    )
    pooled = sm.OLS.from_formula("invest ~ value + capital + C(year)", grunfeld_df).fit()
    lsdv = sm.OLS.from_formula("invest ~ value + capital + C(firm) + C(year)", grunfeld_df).fit()
    got_pooled, got_fe = coefs(res, "coefficients_pooled"), coefs(res, "coefficients_fe")
    for term in ("value", "capital"):
        assert got_pooled[term][0] == pytest.approx(pooled.params[term], rel=1e-8)
        assert got_fe[term][0] == pytest.approx(lsdv.params[term], rel=1e-8)
    assert set(coefs(res, "coefficients_re")) == {"const", "value", "capital"}  # dummies not shown
    assert set(got_pooled) == {"const", "value", "capital"}
    assert res.summary["hausman_df"] == 2 and 0 <= res.summary["hausman_p"] <= 1
    assert any("Vaqt effektlari barcha modellarga" in n for n in res.notes)
