// Unit tests of the tool form's default column choices: pure functions, no stack, no backend mocks.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/toolDefaults.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { guessTimeColumn, measureColumns } from "@/lib/toolDefaults";

test("guessTimeColumn: a column named like a period", () => {
  assert.equal(guessTimeColumn(["Yil", "id"]), "Yil");
  assert.equal(guessTimeColumn(["id", "year"]), "year");
  assert.equal(guessTimeColumn(["id"]), "");
});

test("measureColumns: the year is never the default y (SIAT: Yil, siat_1299, siat_1326)", () => {
  assert.deepEqual(measureColumns(["Yil", "siat_1299", "siat_1326"], "Yil"), [
    "siat_1299",
    "siat_1326",
    "Yil",
  ]);
  // a second year-like column is skipped too, and nothing is dropped
  assert.deepEqual(measureColumns(["year", "Yil", "gdp"], "year"), [
    "gdp",
    "year",
    "Yil",
  ]);
  assert.deepEqual(measureColumns(["y", "x"], ""), ["y", "x"]);
  assert.deepEqual(measureColumns(["Yil"], "Yil"), ["Yil"]);
  assert.deepEqual(measureColumns([], ""), []);
});
