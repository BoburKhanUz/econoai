import assert from "node:assert/strict";
import { test } from "node:test";

import { yearProblem, yearText } from "@/lib/searchForm";

const words = { from: (y: string) => `${y} dan`, to: (y: string) => `${y} gacha` };

test("yearProblem: no years, one year or a proper range pass; years the server refuses and a reversed range do not", () => {
  assert.equal(yearProblem("", ""), null);
  assert.equal(yearProblem("2015", ""), null);
  assert.equal(yearProblem("2015", "2015"), null);
  assert.equal(yearProblem("20", ""), "range");
  assert.equal(yearProblem("", "2101"), "range");
  assert.equal(yearProblem("2015.5", ""), "range");
  assert.equal(yearProblem("2022", "2015"), "order");
});

test("yearText: what the «Yil» button shows", () => {
  assert.equal(yearText("", "", words), null);
  assert.equal(yearText("2015", "2022", words), "2015–2022");
  assert.equal(yearText("2020", "2020", words), "2020");
  assert.equal(yearText("2015", "", words), "2015 dan");
  assert.equal(yearText("", "2022", words), "2022 gacha");
});
