// Unit tests of src/lib/askStream.ts `askCheck` (R-6: the document Q&A answer check shown in the answer card).
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/askStream.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { askCheck, type AskEvent } from "@/lib/askStream";

type Done = Extract<AskEvent, { type: "done" }>;
const base: Done = { type: "done", cited: [1], uncited: false, no_sources: false, latency_ms: 10 };

test("askCheck: reads invalid markers and unverified numbers from the done event", () => {
  const e: Done = {
    ...base,
    invalid_markers: ["[7]", "[2, 9]"],
    numbers: { checked: 3, verified: ["5,2"], unverified: ["12.4", "2019"] },
  };
  assert.deepEqual(askCheck(e), { invalidMarkers: ["[7]", "[2, 9]"], unverified: ["12.4", "2019"] });
});

test("askCheck: a clean answer gives empty lists, not null", () => {
  const e: Done = { ...base, invalid_markers: [], numbers: { checked: 1, verified: ["4,5"], unverified: [] } };
  assert.deepEqual(askCheck(e), { invalidMarkers: [], unverified: [] });
});

test("askCheck: no check when nothing was retrieved (no_sources done event carries none)", () => {
  assert.equal(askCheck({ type: "done", cited: [], no_sources: true, latency_ms: 0 }), null);
});

test("askCheck: one half missing is treated as empty", () => {
  assert.deepEqual(askCheck({ ...base, invalid_markers: ["[4]"] }), { invalidMarkers: ["[4]"], unverified: [] });
  assert.deepEqual(askCheck({ ...base, numbers: { checked: 1, verified: [], unverified: ["7"] } }), {
    invalidMarkers: [],
    unverified: ["7"],
  });
});
