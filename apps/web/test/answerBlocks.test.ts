import assert from "node:assert/strict";
import { test } from "node:test";

import { answerBlocks } from "@/lib/answerBlocks";
import { answerSteps } from "@/lib/answerSteps";
import { answerText } from "@/lib/answerText";
import type { UIMessage } from "@/lib/turnView";

const TEXT = "### 1-masala. Bug‘doy\n\nShart.\n\n| Ko‘rsatkich | Birlik | Qiymat |\n|---|---|---:|\n| Maydon | ga | 40 |\n| Urug‘lik | mln so‘m | 60 |\n\n**Topish kerak:**";

test("a table between two texts", () => {
  assert.deepEqual(answerBlocks(TEXT), [
    { kind: "text", text: "### 1-masala. Bug‘doy\n\nShart." },
    { kind: "table", header: ["Ko‘rsatkich", "Birlik", "Qiymat"], rows: [["Maydon", "ga", "40"], ["Urug‘lik", "mln so‘m", "60"]], right: [false, false, true] },
    { kind: "text", text: "**Topish kerak:**" },
  ]);
});

test("a text without a table is unchanged, an unfinished table is still text", () => {
  for (const text of ["\n Oddiy javob\n\n", "a | b", "| faqat | sarlavha |", "| a | b |\n| c | d |"])
    assert.deepEqual(answerBlocks(text), [{ kind: "text", text }]);
});

test("a short row is filled, a long one is cut", () => {
  const [t] = answerBlocks("| a | b |\n|---|---|\n| 1 |\n| 1 | 2 | 3 |");
  assert.deepEqual(t.kind === "table" && t.rows, [["1", ""], ["1", "2"]]);
});

const message = (over: Partial<UIMessage>) => ({ role: "assistant", status: "complete", content: "", tool: "practice", ...over }) as UIMessage;

test("copied: cells with tabs, links with their address", () => {
  const copied = answerText(message({ content: `${TEXT}\n\n- Manba: [1458](https://siat.stat.uz/data/1458/)` }));
  assert.match(copied, /Maydon\tga\t40\nUrug‘lik\tmln so‘m\t60/);
  assert.match(copied, /Manba: 1458 \(https:\/\/siat\.stat\.uz\/data\/1458\/\)/);
  assert.doesNotMatch(copied, /\||\*\*|###/);
});

test("steps say who wrote the problems", () => {
  const steps = (by: "program" | "ai", n: number) =>
    answerSteps(message({ route: { tool: "practice", by: "rule", note: null }, tool_data: { kind: "practice", by, asked: 3, problems: Array.from({ length: n }, () => ({ title: "T" })) } }));
  assert.match(steps("program", 3)[1].text, /Dastur 3 ta masala tuzdi/);
  assert.match(steps("ai", 2)[1].text, /AI 2 ta masala yozdi/);
  assert.match(steps("ai", 0)[1].text, /chiqmadi/);
});
