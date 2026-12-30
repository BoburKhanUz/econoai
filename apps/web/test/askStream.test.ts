// Unit tests of src/lib/askStream.ts `askCheck` (R-6: the document Q&A answer check shown in the answer card)
// and of plainMath on document/chat answer text (display-only LaTeX cleanup must keep [n] markers intact).
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/askStream.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { askCheck, type AskEvent } from "@/lib/askStream";
import { plainMath } from "@/lib/plainMath";

type Done = Extract<AskEvent, { type: "done" }>;
const base: Done = { type: "done", cited: [1], uncited: false, no_sources: false, latency_ms: 10 };

test("askCheck: reads invalid markers and unverified numbers from the done event", () => {
  const e: Done = {
    ...base,
    invalid_markers: ["[7]", "[2, 9]"],
    numbers: { checked: 3, verified: ["5,2"], unverified: ["12.4", "2019"] },
  };
  assert.deepEqual(askCheck(e), {
    cited: [1],
    uncited: false,
    not_found: false,
    invalid_markers: ["[7]", "[2, 9]"],
    numbers: { checked: 3, verified: ["5,2"], unverified: ["12.4", "2019"] },
  });
});

test("askCheck: a clean answer gives empty lists, not null", () => {
  const e: Done = { ...base, invalid_markers: [], numbers: { checked: 1, verified: ["4,5"], unverified: [] } };
  const check = askCheck(e);
  assert.deepEqual([check?.invalid_markers, check?.numbers.unverified], [[], []]);
});

test("askCheck: no check when nothing was retrieved (no_sources done event carries none)", () => {
  assert.equal(askCheck({ type: "done", cited: [], no_sources: true, latency_ms: 0 }), null);
});

test("askCheck: one half missing is treated as empty", () => {
  const parts = (e: Done) => [askCheck(e)?.invalid_markers, askCheck(e)?.numbers.unverified];
  assert.deepEqual(parts({ ...base, invalid_markers: ["[4]"] }), [["[4]"], []]);
  assert.deepEqual(parts({ ...base, numbers: { checked: 1, verified: [], unverified: ["7"] } }), [[], ["7"]]);
});

test("plainMath: answer text with citation markers keeps the markers as written", () => {
  assert.equal(plainMath("Inflyatsiya $\\approx 9.8$% ga tushdi [1, 2]."), "Inflyatsiya ≈ 9.8% ga tushdi [1, 2].");
  assert.equal(plainMath("$R^2 = 0.91$ [3–5]"), "R² = 0.91 [3–5]");
  assert.equal(plainMath("Oddiy matn [1] va [12]"), "Oddiy matn [1] va [12]");
});

test("plainMath: partial (streaming) text with an unclosed $ is left readable", () => {
  // the closing $ has not arrived yet: the delimiter stays until it does, nothing is dropped
  assert.equal(plainMath("koeffitsient $0.85"), "koeffitsient $0.85");
  assert.equal(plainMath("koeffitsient $0.85$ [2]"), "koeffitsient 0.85 [2]");
});

test("plainMath: the currency in World Bank indicator names is not a formula", () => {
  const name = "Investitsiya (current US$) ning GDP (current US$) (yaim) ga ta’siri";
  assert.equal(plainMath(name), name);
  assert.equal(plainMath("GDP (current US$), $R^2$ = 0,9"), "GDP (current US$), R² = 0,9");
});
