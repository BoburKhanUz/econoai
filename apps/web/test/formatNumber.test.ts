import assert from "node:assert/strict";
import { test } from "node:test";

import { formatNumber, groupDigits } from "../src/lib/formatNumber";

const plain = (s: string) => s.replace(/\u00a0/g, " ");

test("formatNumber: large values are grouped digits, tiny ones keep the exponent", () => {
  assert.equal(plain(formatNumber(12970123456.7)), "12 970 123 457");
  assert.equal(plain(formatNumber(-1234567)), "-1 234 567");
  assert.equal(formatNumber(1.673e-16), "1.673e-16");
  assert.equal(formatNumber(2.99834), "2.9983");
  assert.equal(formatNumber(2026), "2026");
  assert.equal(formatNumber(0), "0");
  assert.equal(formatNumber(3e20), "3.000e+20");
});

test("groupDigits: long whole numbers only", () => {
  assert.equal(plain(groupDigits("2026-yilda taxminan 192968702558, keyin -2156353.")), "2026-yilda taxminan 192 968 702 558, keyin -2 156 353.");
  for (const s of ["https://doi.org/10.1007/9783319123456", "10.1016.20101006", "1234567.89", "NE1234567", "2010 yil"])
    assert.equal(groupDigits(s), s);
});
