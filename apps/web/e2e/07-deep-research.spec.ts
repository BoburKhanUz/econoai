import { uz } from "../src/i18n/uz";
import { acceptNextDialog, expect, test } from "./fixtures";

const t = uz.research.deep;
const QUESTION = "Pul o‘tkazmalari uy xo‘jaliklari iste’moliga qanday ta’sir qiladi? (e2e sinov)";

let runId: string | null = null;

test.afterEach(async ({ page }) => {
  // Safety net: a queued run left behind would occupy the worker and the model.
  if (runId) {
    const r = await page.request.delete(`/api/research/deep/${runId}`);
    expect([204, 404]).toContain(r.status());
    runId = null;
  }
});

// Only the queue wiring through the UI: the full run takes many LLM calls (scripts/demo_scenarios.py --deep).
test("chuqur tadqiqot: savol navbatga qo‘yiladi, holat belgisi bilan ro‘yxatda, so‘ng o‘chiriladi", async ({ page }) => {
  await page.goto("/research#chuqur");
  await expect(page).toHaveURL(/#chuqur$/);
  const panel = page.getByRole("main");
  await expect(panel.getByRole("heading", { level: 1, name: uz.research.heads.deep, exact: true })).toBeVisible();

  await panel.getByTestId("deep-question").fill(QUESTION);
  const created = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/research/deep");
  await panel.getByTestId("deep-submit").click();
  const response = await created;
  expect(response.status()).toBe(201);
  const run = (await response.json()) as { id: string; status: string };
  runId = run.id;
  expect(run.status).toBe("queued");
  await expect(panel.getByRole("status").filter({ hasText: t.queued })).toBeVisible();

  const item = panel.getByRole("listitem").filter({ has: page.getByRole("button", { name: t.openRun(QUESTION) }) });
  await expect(item).toHaveCount(1);
  const chip = item.getByTestId("deep-status");
  await expect(chip).toHaveAttribute("data-status", /^(queued|running|done|failed)$/);
  const status = (await chip.getAttribute("data-status")) ?? "";
  await expect(chip).toContainText(t.status[status]);

  // An active run is stopped, a finished one deleted: the same button, named after what it does.
  const confirmed = acceptNextDialog(page);
  await item.getByRole("button", { name: new RegExp(`^(${t.stopRun}|${t.remove}): `) }).click();
  expect([t.confirmRemove, t.confirmRemoveActive]).toContain(await confirmed);
  await expect(item).toHaveCount(0);
  expect((await page.request.get(`/api/research/deep/${run.id}`)).status()).toBe(404);
  runId = null;
});
