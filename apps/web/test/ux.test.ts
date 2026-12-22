// Unit tests of the UX-1 helpers (fewer steps): pure functions only, no stack, no network, no backend mocks.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/ux.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";
import { analysisExamples } from "@/lib/analysisExamples";
import type { DatasetColumn } from "@/lib/api";
import { pickInitialDataset } from "@/lib/lastDataset";
import { newestRun } from "@/lib/newestRun";
import { EMPTY_REPORT, withRunSection } from "@/lib/reportStore";
import { isSubmitShortcut } from "@/lib/submitShortcut";
import { topicTitles } from "@/lib/topicTitles";

const col = (name: string, type: DatasetColumn["type"]): DatasetColumn => ({ name, original: name, type, missing: 0, invalid: 0, note: null });

test("isSubmitShortcut: Ctrl+Enter and ⌘+Enter submit; plain/Shift+Enter and IME composition do not", () => {
  assert.equal(isSubmitShortcut({ key: "Enter", ctrlKey: true, metaKey: false }), true);
  assert.equal(isSubmitShortcut({ key: "Enter", ctrlKey: false, metaKey: true }), true);
  assert.equal(isSubmitShortcut({ key: "Enter", ctrlKey: false, metaKey: false }), false);
  assert.equal(isSubmitShortcut({ key: "a", ctrlKey: true, metaKey: false }), false);
  assert.equal(isSubmitShortcut({ key: "Enter", ctrlKey: true, metaKey: false, isComposing: true }), false);
});

test("pickInitialDataset: remembered (if still listed) > the only dataset > none", () => {
  assert.equal(pickInitialDataset(["a", "b"], "b"), "b");
  assert.equal(pickInitialDataset(["a", "b"], "gone"), null);
  assert.equal(pickInitialDataset(["a", "b"], null), null);
  assert.equal(pickInitialDataset(["a"], null), "a");
  assert.equal(pickInitialDataset(["a"], "gone"), "a");
  assert.equal(pickInitialDataset([], "a"), null);
});

test("withRunSection: appends a run section in the stored shape and never duplicates it", () => {
  const first = withRunSection(null, 7);
  assert.deepEqual(first, { ...EMPTY_REPORT, sections: [{ kind: "run", run_id: 7, heading: "", include_interpretation: true }] });
  assert.equal(withRunSection(first, 7), null);
  const kept = { ...EMPTY_REPORT, title: "T", sections: [{ kind: "text" as const, heading: "h", body: "b" }] };
  const second = withRunSection(kept, 8);
  assert.equal(second?.title, "T");
  assert.equal(second?.sections.length, 2);
  assert.equal(second?.sections[0].kind, "text");
});

test("analysisExamples: built from the dataset's own numeric columns; the year column is time, not a series", () => {
  const ex = uz.analysis.examples;
  const cols = [col("Hudud", "text"), col("Yil", "integer"), col("ln_YHM", "numeric"), col("ln_Investitsiya", "numeric")];
  assert.deepEqual(analysisExamples(cols), [
    ex.describe("ln_YHM, ln_Investitsiya"),
    ex.forecast("ln_YHM"),
    ex.correlation("ln_YHM", "ln_Investitsiya"),
  ]);
  // No time column: no forecast example; one numeric column: no correlation example.
  assert.deepEqual(analysisExamples([col("Hudud", "text"), col("x", "numeric")]), [ex.describe("x")]);
  assert.deepEqual(analysisExamples([col("Hudud", "text")]), []);
});

test("topicTitles: «## n. Mavzu» headings without markdown and [n] markers; other lines ignored", () => {
  const text = [
    "## Dolzarb muammolar",
    "Matn [1].",
    "## 1. Pul o‘tkazmalari va iste’mol [1, 2]",
    "Xatboshi [2].",
    "## 2) **Raqamli to‘lovlar** va bandlik",
    "### 3. «Kichik biznes krediti»",
    "## 2) **Raqamli to‘lovlar** va bandlik",
    "1. oddiy ro‘yxat bandi",
  ].join("\n");
  assert.deepEqual(topicTitles(text), ["Pul o‘tkazmalari va iste’mol", "Raqamli to‘lovlar va bandlik", "Kichik biznes krediti"]);
  assert.deepEqual(topicTitles("Sarlavhasiz matn"), []);
});

test("newestRun: latest created_at, then the larger id", () => {
  const runs = [
    { id: 1, created_at: "2026-12-01T10:00:00Z" },
    { id: 3, created_at: "2026-12-02T10:00:00Z" },
    { id: 2, created_at: "2026-12-02T10:00:00Z" },
  ];
  assert.equal(newestRun(runs)?.id, 3);
  assert.equal(newestRun([]), null);
});
