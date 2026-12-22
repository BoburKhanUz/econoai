// Unit tests of the SIAT import helpers (ADR-019): pure functions only, no stack, no network, no backend mocks.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/siat.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";
import {
  DEFAULT_FILTERS,
  filtersProblem,
  frequencyConflict,
  isSiatQuery,
  parseYear,
  periodYear,
  siatImportBody,
} from "@/lib/siat";

test("isSiatQuery: 2+ characters or a number (indicator id)", () => {
  assert.equal(isSiatQuery(""), false);
  assert.equal(isSiatQuery("  a "), false);
  assert.equal(isSiatQuery("ah"), true);
  assert.equal(isSiatQuery("7"), true);
  assert.equal(isSiatQuery(" 246 "), true);
  assert.equal(isSiatQuery("2.01"), true);
});

test("frequencyConflict: only distinct known frequencies clash (the API refuses them)", () => {
  assert.equal(frequencyConflict([]), null);
  assert.equal(frequencyConflict(["A", "A"]), null);
  assert.equal(frequencyConflict(["A", null]), null);
  assert.deepEqual(frequencyConflict(["A", "Q", "A"]), ["A", "Q"]);
  assert.deepEqual(frequencyConflict(["M", null, "Q"]), ["M", "Q"]);
});

test("periodYear / parseYear", () => {
  assert.equal(periodYear("2024"), 2024);
  assert.equal(periodYear("2024-Q1"), 2024);
  assert.equal(periodYear("2024-01"), 2024);
  assert.equal(periodYear(null), null);
  assert.equal(periodYear("Q1"), null);
  assert.equal(parseYear(""), undefined);
  assert.equal(parseYear(" 2015 "), 2015);
  assert.ok(Number.isNaN(parseYear("15")));
});

test("siatImportBody: server defaults are left out; the Republic and picked regions are sent as SOATO codes", () => {
  assert.deepEqual(siatImportBody([246, 246], DEFAULT_FILTERS), { indicators: [246] });
  assert.deepEqual(siatImportBody([246], { yearFrom: "2015", yearTo: "2020", regions: { kind: "default" } }), {
    indicators: [246],
    year_from: 2015,
    year_to: 2020,
  });
  assert.deepEqual(siatImportBody([246, 2835], { yearFrom: "", yearTo: "2020", regions: { kind: "republic" } }), {
    indicators: [246, 2835],
    regions: ["1700"],
    year_to: 2020,
  });
  assert.deepEqual(siatImportBody([246], { ...DEFAULT_FILTERS, regions: { kind: "custom", codes: ["1703", "1726"] } }), {
    indicators: [246],
    regions: ["1703", "1726"],
  });
});

test("filtersProblem: invalid year, reversed range, no region picked", () => {
  assert.equal(filtersProblem(DEFAULT_FILTERS), null);
  assert.equal(filtersProblem({ ...DEFAULT_FILTERS, yearFrom: "20" }), "year");
  assert.equal(filtersProblem({ ...DEFAULT_FILTERS, yearFrom: "2021", yearTo: "2015" }), "order");
  assert.equal(filtersProblem({ ...DEFAULT_FILTERS, yearFrom: "2015", yearTo: "2015" }), null);
  assert.equal(filtersProblem({ ...DEFAULT_FILTERS, regions: { kind: "custom", codes: [] } }), "regions");
  assert.equal(filtersProblem({ ...DEFAULT_FILTERS, regions: { kind: "custom", codes: ["1703"] } }), null);
});

test("SIAT UI strings: suggestion chips carry a search text, the dataset badge has a label", () => {
  assert.ok(uz.analysis.siatSuggestions.length >= 5);
  for (const s of uz.analysis.siatSuggestions) assert.ok(s.label && s.query.trim().length >= 2);
  assert.equal(uz.analysis.sources.siat, "SIAT (stat.uz)");
  assert.equal(uz.analysis.siatFound(3, 3), "3 ta ko‘rsatkich topildi.");
  assert.match(uz.analysis.siatFound(301, 20), /301 ta .* 20 tasi/);
});
