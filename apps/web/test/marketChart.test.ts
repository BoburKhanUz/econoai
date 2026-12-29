import assert from "node:assert/strict";
import { test } from "node:test";

import { answerSteps, foldedSteps } from "@/lib/answerSteps";
import { marketView } from "@/lib/marketChart";
import type { UIMessage } from "@/lib/turnView";

// Qd = 100 − 4P, Qs = 10 + 5P
const curves = {
  demand: [[100, 0], [60, 10], [20, 20]] as [number, number][],
  supply: [[10, 0], [60, 10], [110, 20]] as [number, number][],
};

test("market chart: both quantities at each price, axes from zero, names at the right ends", () => {
  const v = marketView(curves);
  assert.deepEqual(v.rows, [
    { price: 0, demand: 100, supply: 10 },
    { price: 10, demand: 60, supply: 60 },
    { price: 20, demand: 20, supply: 110 },
  ]);
  assert.equal(v.qTicks[0], 0);
  assert.ok(v.qTicks.at(-1)! >= 110 && v.pTicks[0] === 0 && v.pTicks.at(-1)! >= 20);
  assert.deepEqual(v.ends, { demand: [100, 0], supply: [110, 20] });
});

test("market chart: a curve that is not defined at a price has no quantity there", () => {
  const v = marketView({ demand: [[5, 1]], supply: [[1, 0], [2, 1]] });
  assert.deepEqual(v.rows[0], { price: 0, demand: null, supply: 1 });
});

test("a solved market problem says the program computed it; a question back has no steps", () => {
  const m = (status: "solved" | "ask") =>
    ({ id: 1, role: "assistant", content: "…", status: "complete", tool: "market", tool_data: { kind: "market", status, question: "" } }) as unknown as UIMessage;
  const folded = foldedSteps(answerSteps(m("solved")));
  assert.ok(folded.ok);
  assert.match(folded.text, /dastur yechdi/);
  assert.deepEqual(answerSteps(m("ask")), []);
});
