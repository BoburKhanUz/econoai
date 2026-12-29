// Official statistics in the chat (ADR-028, ADR-029) against the REAL stack and the REAL World Bank / SIAT services:
// a question without a file → the program finds and loads the indicators → computes → the model interprets.
// Opt out with E2E_SIAT_LIVE=0 (a stack without outbound network).
import type { Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import type { ChatMessage, DataToolData } from "../src/lib/api";
import { EXPECT_PLAN } from "./env";
import { reopenLatest } from "./chat";
import { expect, test } from "./fixtures";

const t = uz.chat;
const TURN = /^\/api\/chat\/conversations\/([^/]+)\/turn$/;
let conversationId: string | null = null;
const datasets = new Set<string>();

test.skip(process.env.E2E_SIAT_LIVE === "0", "E2E_SIAT_LIVE=0: statistics services are not reachable from this stack");

test.afterEach(async ({ page }) => {
  if (conversationId) expect([204, 404]).toContain((await page.request.delete(`/api/chat/conversations/${conversationId}`)).status());
  for (const id of datasets) expect([204, 404]).toContain((await page.request.delete(`/api/datasets/${id}`)).status());
  conversationId = null;
  datasets.clear();
});

async function ask(page: Page, question: string): Promise<ChatMessage> {
  await page.getByTestId("composer").fill(question);
  const streamed = page.waitForResponse((r) => r.request().method() === "POST" && TURN.test(new URL(r.url()).pathname));
  await page.getByTestId("send").click();
  const response = await streamed;
  expect(response.status()).toBe(200);
  conversationId = TURN.exec(new URL(response.url()).pathname)![1];
  await expect(page.getByTestId("send")).toBeVisible({ timeout: 8 * 60_000 });
  const conv = (await (await page.request.get(`/api/chat/conversations/${conversationId}`)).json()) as { messages: ChatMessage[] };
  const answer = conv.messages.at(-1)!;
  if (answer.tool_data?.kind === "data") datasets.add(answer.tool_data.dataset.id);
  return answer;
}

test("chat: faylsiz savol — rasmiy ma’lumot topiladi, hisoblanadi, sharhlanadi; davom savoli shu jadvalda", async ({ page }) => {
  test.setTimeout(20 * 60_000);
  await page.goto("/chat");
  // Two known indicators and a relation: this route is a rule, so it does not depend on the model.
  const first = await ask(page, "O‘zbekistonda investitsiya YaIMga qanday ta’sir qiladi?");
  const shown = page.getByTestId("msg-assistant").first();
  await expect(shown.getByTestId("step-route")).toContainText(t.steps.routeNames.data);
  expect(first.tool).toBe("data");

  const loaded = first.tool_data?.kind === "data";
  if (EXPECT_PLAN) expect(loaded, "official data is loaded").toBe(true);
  if (first.tool_data?.kind === "clarify") {
    // Allowed (ADR-030), but not for the demo model on this question: both indicators are named.
    await expect(shown.getByTestId("clarify-option")).toHaveCount(first.tool_data.options.length);
    test.info().annotations.push({ type: "warning", description: "the model asked back" });
    return;
  }
  if (!loaded) {
    // The tiny CI model named no usable indicator, or both services were down: said plainly, nothing computed.
    await expect(shown.getByTestId("step-data")).toHaveAttribute("data-state", "error");
    await expect(shown.getByTestId("run")).toHaveCount(0);
    test.info().annotations.push({ type: "warning", description: `no official data: ${first.error_code}` });
    return;
  }
  const data = first.tool_data as DataToolData;
  await expect(shown.getByTestId("step-data")).toHaveAttribute("data-state", "done");
  const names = [...new Set(data.indicators.map((i) => t.indicatorSources[i.source]))].join(t.steps.and);
  await expect(shown.getByTestId("steps-summary")).toContainText(t.steps.dataDone(names, data.indicators.length));
  await expect(shown.getByTestId("indicator")).toHaveCount(data.indicators.length);
  await expect(shown.getByTestId("indicator").first().getByRole("link")).toHaveAttribute("href", /^https:\/\//);
  if (!EXPECT_PLAN) return; // the tool and its interpretation depend on the model

  expect(data.indicators.length).toBeGreaterThanOrEqual(2);
  await expect(shown.getByTestId("step-compute")).toHaveAttribute("data-state", "done");
  await expect(shown.getByTestId("run")).toBeVisible();
  await expect(shown.getByTestId("step-interpret")).toHaveAttribute("data-state", "done");
  await page.screenshot({ path: test.info().outputPath("chat-data-1.png"), fullPage: true });

  const second = await ask(page, "Endi YaIMni keyingi 3 yilga prognoz qil");
  expect(second.tool_data?.kind).toBe("data");
  expect((second.tool_data as DataToolData).dataset.id, "the same table is used again").toBe(data.dataset.id);
  await expect(page.getByTestId("msg-assistant").nth(1).getByTestId("run")).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("chat-data-2.png"), fullPage: true });

  // Reopened from history: the same indicators and both computed cards.
  await reopenLatest(page);
  await expect(page.getByTestId("run")).toHaveCount(2);
  await expect(page.getByTestId("msg-assistant").first().getByTestId("indicator")).toHaveCount(data.indicators.length);
});
