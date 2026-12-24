// Unit tests of the IMF WEO import helpers (ADR-021): pure functions only, no stack, no network, no backend mocks.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/imf.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";
import { countriesProblem, imfImportBody, isImfQuery, MAX_IMF_COUNTRIES, parseCountries, yearsProblem } from "@/lib/imf";

test("isImfQuery: at least 2 characters", () => {
  assert.equal(isImfQuery(""), false);
  assert.equal(isImfQuery(" g "), false);
  assert.equal(isImfQuery("lp"), true);
  assert.equal(isImfQuery("NGDP_RPCH"), true);
});

test("parseCountries / countriesProblem", () => {
  assert.deepEqual(parseCountries(" uzb, kaz;KGZ  uzb "), ["UZB", "KAZ", "KGZ"]);
  assert.deepEqual(parseCountries(""), []);
  assert.equal(countriesProblem([]), "empty");
  assert.equal(countriesProblem(["UZB", "UZBEKISTAN"]), "invalid");
  assert.equal(countriesProblem(["UZ1"]), "invalid");
  assert.equal(countriesProblem(Array.from({ length: MAX_IMF_COUNTRIES + 1 }, (_, i) => `A${String.fromCharCode(65 + (i % 26))}${String.fromCharCode(65 + Math.floor(i / 26))}`)), "tooMany");
  assert.equal(countriesProblem(["UZB", "KAZ"]), null);
});

test("yearsProblem", () => {
  assert.equal(yearsProblem("", ""), null);
  assert.equal(yearsProblem("2010", ""), null);
  assert.equal(yearsProblem("20x0", ""), "year");
  assert.equal(yearsProblem("2020", "2010"), "order");
});

test("imfImportBody: defaults are left to the server", () => {
  assert.deepEqual(imfImportBody(["NGDP_RPCH", "NGDP_RPCH"], ["UZB"], "", "", false), {
    indicators: ["NGDP_RPCH"],
    countries: ["UZB"],
  });
  assert.deepEqual(imfImportBody(["NGDP_RPCH", "PCPIPCH"], ["UZB", "KAZ"], "2010", "2030", true), {
    indicators: ["NGDP_RPCH", "PCPIPCH"],
    countries: ["UZB", "KAZ"],
    year_from: 2010,
    year_to: 2030,
    include_projections: true,
  });
});

test("IMF texts live in their own i18n block and show the projection boundary", () => {
  assert.equal(uz.imf.countryYears("UZB", 1992, 2031, 2025), "UZB: 1992–2031 (haqiqiy 2025 gacha, keyin IMF prognozi)");
  assert.equal(uz.imf.countryYears("UZB", 1992, 2025, 2025), "UZB: 1992–2025");
  assert.equal(uz.imf.countryYears("TKM", null, null, null), "TKM: ma’lumot yo‘q");
  assert.equal(uz.imf.import(2), "Import qilish (2)");
});
