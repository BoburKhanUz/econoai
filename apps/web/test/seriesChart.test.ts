import assert from "node:assert/strict";
import { test } from "node:test";

import type { AnalysisRun } from "@/lib/api";
import { axisTicks, captionOf, chartPanels, scaledUnit, scaleOf, shortNumber, shownTicks, xPositions } from "@/lib/seriesChart";

test("scale: large values are counted in millions or billions, an already scaled unit is left alone", () => {
  assert.equal(scaleOf(306e9, "AQSh dollari").size, 1e9);
  assert.equal(scaleOf(4_404_168, "so‘m").size, 1e6);
  assert.deepEqual(scaleOf(514_670), { size: 1, unit: null });
  assert.deepEqual(scaleOf(5e9, "mlrd so‘m"), { size: 1, unit: null });
  assert.equal(shortNumber(306.33e9, 1e9), "306");
  assert.equal(shortNumber(54996), "54\u00a0996");
  assert.equal(scaledUnit("mlrd", "joriy narxlarda, AQSh dollari"), "joriy narxlarda, mlrd AQSh dollari");
  assert.equal(scaledUnit("mln", "so‘m"), "mln so‘m");
  assert.equal(scaledUnit(null, "%"), "%");
});

test("axis: round steps that cover the data; close values do not start from zero", () => {
  assert.deepEqual(axisTicks(2991, 115463), [0, 50000, 100000, 150000]);
  const near = axisTicks(95, 104);
  assert.ok(near[0] > 0 && near[0] <= 95 && near[near.length - 1] >= 104);
  const negative = axisTicks(-5, 8);
  assert.ok(negative[0] <= -5 && negative.includes(0) && negative[negative.length - 1] >= 8);
  assert.ok(axisTicks(7, 7).length >= 2);
});

test("time axis: years keep their distance, labels are round years", () => {
  assert.deepEqual(xPositions([2010, 2011, 2015]), [2010, 2011, 2015]);
  assert.deepEqual(xPositions(["2020-01", "2020-02"]), [0, 1]);
  const years = Array.from({ length: 26 }, (_, i) => 2000 + i);
  assert.deepEqual(shownTicks(years, 7).map((i) => years[i]), [2000, 2005, 2010, 2015, 2020, 2025]);
  const months = Array.from({ length: 12 }, (_, i) => `2024-${i + 1}`);
  const shown = shownTicks(months, 4);
  assert.ok(shown.length <= 4 && shown[shown.length - 1] === 11);
});

test("caption: what the lines share goes to the title, what differs to the legend", () => {
  assert.deepEqual(captionOf(["YaIM — Qozog‘iston, AQSh dollari", "YaIM — O‘zbekiston, AQSh dollari"]), {
    title: "YaIM",
    unit: "AQSh dollari",
    names: ["Qozog‘iston", "O‘zbekiston"],
  });
  assert.equal(captionOf(["Eksport, mln", "Import, %"]).unit, "");
});

test("only forecast and dynamics runs with a stored series are drawn by the page", () => {
  const run = (tool: string, series: unknown) => ({ tool, params: {}, result: { tables: [], summary: {}, series } }) as unknown as AnalysisRun;
  assert.equal(chartPanels(run("ols", undefined), {}), null);
  assert.equal(chartPanels(run("forecast", undefined), {}), null);
});
