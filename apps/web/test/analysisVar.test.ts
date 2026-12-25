// Unit test of the VAR / IRF / Johansen labels: the own `analysisVar` block of uz.ts is merged into the shared
// analysis maps, so the run card, reports page and methodology tab show Uzbek names (no raw keys).
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/analysisVar.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";

test("VAR tools, tables, columns and summary keys have Uzbek labels in the shared maps", () => {
  for (const tool of ["var", "irf", "cointegration"]) assert.ok(uz.analysis.tools[tool], tool);
  assert.equal(uz.analysis.tools.irf, "Impuls javob funksiyalari (IRF)");
  for (const table of ["lag_selection", "var_coefficients", "var_stability", "irf_summary", "irf", "johansen_trace", "johansen_maxeig", "cointegrating_vectors"])
    assert.ok(uz.analysis.tableNames[table], table);
  for (const column of ["equation", "impulse", "response", "significant_steps", "eigenvalue", "h0", "modulus"])
    assert.ok(uz.analysis.columnNames[column], column);
  for (const key of ["stability", "rank_trace", "rank_maxeig", "ordering", "max_modulus", "lags"])
    assert.ok(uz.analysis.summaryNames[key], key);
});

test("the merge never overrides an existing label", () => {
  assert.equal(uz.analysis.tools.granger, "Granger sababiyat testi");
  assert.equal(uz.analysis.columnNames.lag, "Lag");
  assert.equal(uz.analysis.summaryNames.aic, "AIC");
});

test("FEVD, Engle–Granger and DiD labels join the shared maps", () => {
  for (const tool of ["fevd", "engle_granger", "did"]) assert.ok(uz.analysis.tools[tool], tool);
  for (const table of ["fevd_summary", "fevd", "engle_granger", "cointegrating_regression", "did_means", "group_means", "pre_trend"])
    assert.ok(uz.analysis.tableNames[table], table);
  for (const column of ["share", "share_first", "share_last", "horizon", "direction", "group", "pre_mean", "post_mean", "change", "phase", "treated_mean", "control_mean", "difference", "periods"])
    assert.ok(uz.analysis.columnNames[column], column);
  for (const key of ["did_coef", "did_std_err", "did_p_value", "did_ci_low", "did_ci_high", "cointegration", "statistic", "pre_trend_p_value"])
    assert.ok(uz.analysis.summaryNames[key], key);
  // existing labels are kept (the shared `analysis` map wins)
  assert.equal(uz.analysis.columnNames.statistic, "Statistika");
});
