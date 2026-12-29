import { readFileSync } from "node:fs";
import path from "node:path";

import { uz } from "../src/i18n/uz";
import { EXPECT_LLM, EXPECT_PLAN } from "./env";
import { deleteConversation, reopenLatest } from "./chat";
import { expect, test } from "./fixtures";

const t = uz.chat;
// Real official statistics (SIAT, CC BY 4.0), one row per year. See demo/README.md.
const REPUBLIC_XLSX = path.resolve(__dirname, "../../../demo/data/respublika_2010_2025.xlsx");
const QUESTION = "Investitsiyalar YHMga qanday bog‘liq? Regressiya bilan baholang va natijani sharhlang.";

let datasetId: string | null = null;

test.afterEach(async ({ page }) => {
  // Safety net: the dataset (and its runs) is removed even if the test failed half-way.
  if (datasetId) {
    const r = await page.request.delete(`/api/datasets/${datasetId}`);
    expect([204, 404]).toContain(r.status());
    datasetId = null;
  }
});

// Chat-first analysis (ADR-027): attach a file in the chat, ask in words; the AI picks the tool, the code computes,
// the AI interprets. Structure only (steps, computed card, stored turn); answer quality is not judged here.
test("chat: fayl biriktirib savol — AI qadamlari, hisoblangan karta, suhbat tarixida saqlanadi", async ({ page }) => {
  test.setTimeout(8 * 60_000);
  await page.goto("/chat");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.emptyTitle);

  // Attach: upload from the composer.
  await page.getByTestId("attach-data").click();
  const uploaded = page.waitForResponse(
    (r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/datasets",
  );
  await page.getByTestId("attach-upload").setInputFiles(REPUBLIC_XLSX);
  expect((await uploaded).status()).toBe(201);
  const chip = page.getByTestId("attachment");
  await expect(chip).toBeVisible();
  // The upload response body is not kept by the browser (large raw request): the id comes from the list.
  const title = (await chip.locator(".attachment-title").textContent()) ?? "";
  const list = (await (await page.request.get("/api/datasets")).json()) as { id: string; title: string }[];
  datasetId = list.find((d) => d.title === title)?.id ?? null;
  expect(datasetId, `uploaded dataset «${title}» is listed by the API`).not.toBeNull();
  await expect(page.getByTestId("attach-panel")).toHaveCount(0);
  // Example questions are built from the file's columns.
  await expect(page.getByTestId("data-example").first()).toBeVisible();

  await page.getByTestId("composer").fill(QUESTION);
  const streamed = page.waitForResponse(
    (r) => r.request().method() === "POST" && /^\/api\/chat\/conversations\/[^/]+\/analyze$/.test(new URL(r.url()).pathname),
  );
  await page.getByTestId("send").click();
  const response = await streamed;
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toMatch(/^text\/event-stream/);

  const user = page.getByTestId("msg-user");
  await expect(user).toHaveCount(1);
  await expect(user.getByTestId("msg-dataset")).toBeVisible();
  const answer = page.getByTestId("msg-assistant");
  const steps = answer.getByTestId("analysis-answer");
  await expect(steps).toBeVisible();
  await expect(steps.locator("[data-testid^='step-']")).toHaveCount(4);

  // Finished: the send button is back.
  await expect(page.getByTestId("send")).toBeVisible({ timeout: 7 * 60_000 });

  // A small model may ask back instead of planning (ADR-030): its only step is then a finished plan step.
  const askedBack = (await answer.getByTestId("clarify").count()) > 0;
  const planned = !askedBack && (await answer.getByTestId("step-plan").getAttribute("data-state")) === "done";
  if (EXPECT_PLAN) expect(planned, "the demo model picks a tool from the question").toBe(true);
  if (planned) {
    await expect(answer.getByTestId("step-plan")).toHaveAttribute("data-state", "done");
    await expect(answer.getByTestId("step-compute")).toHaveAttribute("data-state", "done");
    await expect(answer.getByTestId("step-interpret")).toHaveAttribute("data-state", "done");
    await expect(answer.getByTestId("step-check")).toHaveAttribute("data-state", /^(done|error)$/);
    // Finished steps are one line, which opens the full list.
    const folded = answer.getByTestId("steps-summary");
    await expect(folded).toContainText(new RegExp(Object.values(t.steps.computed).join("|"), "i"));
    await expect(answer.getByTestId("step-plan")).toBeHidden();
    await folded.click();
    await expect(answer.getByTestId("step-plan")).toBeVisible();
    const run = answer.getByTestId("run");
    await expect(run).toBeVisible();
    await expect(run.getByRole("region", { name: uz.ai.computed }).first()).toBeVisible();
    // No re-interpret or delete inside the chat.
    await expect(run.getByTestId("interpret")).toHaveCount(0);

    // Stored: reopen the conversation; the card comes from the saved run, the file stays attached.
    await reopenLatest(page);
    await expect(page.getByTestId("msg-user").getByTestId("msg-dataset")).toBeVisible();
    await expect(page.getByTestId("msg-assistant").getByTestId("run")).toBeVisible();
    await expect(page.getByTestId("attachment")).toBeVisible();
  } else if (askedBack) {
    await expect(answer.getByTestId("run")).toHaveCount(0);
    test.info().annotations.push({ type: "warning", description: "the model asked back" });
  } else {
    // No model, or the tiny CI model wrote no valid plan: the plan step says so, and nothing is computed.
    await expect(answer.getByTestId("step-plan")).toHaveAttribute("data-state", "error");
    await expect(answer.getByTestId("run")).toHaveCount(0);
    test.info().annotations.push({ type: "warning", description: "no valid plan from this model" });
  }

  // Detach: the next question would go to plain chat.
  await page.getByTestId("attachment-remove").click();
  await expect(page.getByTestId("attachment")).toHaveCount(0);

  await deleteConversation(page);
});

// The same turn with the tool given (no planning), so every model covers compute → store → card → history.
test("chat: vosita aniq berilganda tahlil hisoblanadi, saqlanadi va suhbatda ochiladi", async ({ page }) => {
  test.setTimeout(6 * 60_000);
  await page.goto("/chat");
  const up = await page.request.post("/api/datasets?filename=respublika_chat_e2e.xlsx&confidential=false", {
    data: readFileSync(REPUBLIC_XLSX),
    headers: { "content-type": "application/octet-stream" },
  });
  expect(up.status()).toBe(201);
  datasetId = ((await up.json()) as { id: string }).id;
  const conv = (await (await page.request.post("/api/chat/conversations", { data: {} })).json()) as { id: string };
  const r = await page.request.post(`/api/chat/conversations/${conv.id}/analyze`, {
    data: {
      dataset_id: datasetId,
      question: QUESTION,
      tool: "ols",
      params: { y: "ln_YHM", x: ["ln_Investitsiya"] },
    },
    timeout: 5 * 60_000,
  });
  expect(r.status()).toBe(200);
  const events = await r.text();
  for (const kind of ["turn", "plan", "result", "saved"]) expect(events).toContain(`event: ${kind}\n`);

  await reopenLatest(page);
  await expect(page.getByTestId("msg-user")).toContainText(QUESTION);
  await expect(page.getByTestId("msg-user").getByTestId("msg-dataset")).toBeVisible();
  const answer = page.getByTestId("msg-assistant");
  await expect(answer.getByTestId("step-plan")).toHaveAttribute("data-state", "done");
  await expect(answer.getByTestId("step-compute")).toHaveAttribute("data-state", "done");
  const run = answer.getByTestId("run");
  await expect(run.getByRole("region", { name: uz.ai.computed }).first()).toBeVisible();
  await expect(run).toContainText("ln_Investitsiya");
  if (EXPECT_LLM) await expect(answer.getByTestId("step-interpret")).toHaveAttribute("data-state", "done");

  await deleteConversation(page);
});

test("chat: /chat?d=… faylni biriktiradi, q=… savolni darhol yuboradi; to‘xtatilgan javob savol bilan qoladi", async ({ page }) => {
  test.setTimeout(3 * 60_000);
  const up = await page.request.post("/api/datasets?filename=respublika_havola_e2e.xlsx&confidential=false", {
    data: readFileSync(REPUBLIC_XLSX),
    headers: { "content-type": "application/octet-stream" },
  });
  expect(up.status()).toBe(201);
  datasetId = ((await up.json()) as { id: string }).id;
  await page.goto(`/chat?d=${datasetId}`);
  await expect(page.getByTestId("attachment")).toBeVisible();
  await expect(page.getByTestId("msg-user")).toHaveCount(0);

  await page.goto(`/chat?q=${encodeURIComponent(QUESTION)}&d=${datasetId}`);
  await expect(page.getByTestId("msg-user")).toContainText(QUESTION);
  await expect(page.getByTestId("msg-user").getByTestId("msg-dataset")).toBeVisible();
  await expect(page).toHaveURL(/\/chat#./); // opened again, the page does not ask once more
  // Without a model the answer may have ended with an error already.
  const stop = page.getByRole("button", { name: t.stop, exact: true });
  if (await stop.isVisible()) await stop.click({ timeout: 5_000 }).catch(() => undefined);
  await expect(page.getByTestId("send")).toBeVisible();
  await expect(page.getByTestId("msg-user")).toHaveCount(1);
  await expect(page.getByTestId("msg-assistant")).toHaveCount(1);
  await deleteConversation(page);
});

test("bosh sahifa: kirgan foydalanuvchiga yozish maydoni; savol suhbatga o‘tadi", async ({ page }) => {
  test.setTimeout(6 * 60_000);
  await page.goto("/");
  await page.waitForURL("**/chat");
  await expect(page.getByTestId("attach-data")).toBeVisible();
  await expect(page.getByTestId("send")).toBeDisabled();
  await page.getByTestId("composer").fill("Inflyatsiya nima? Bir gap bilan javob bering.");
  const streamed = page.waitForResponse(
    (r) => r.request().method() === "POST" && /^\/api\/chat\/conversations\/[^/]+\/turn$/.test(new URL(r.url()).pathname),
  );
  await page.getByTestId("send").click();
  expect((await streamed).status()).toBe(200);
  await expect(page).toHaveURL(/\/chat#./);
  await expect(page.getByTestId("msg-user")).toContainText("Inflyatsiya nima?");
  // Another page and back: the answer went on being written meanwhile.
  await page.getByRole("link", { name: uz.shell.tools, exact: true }).click();
  await page.waitForURL("**/tools");
  await page.locator(".conv").first().click();
  await expect(page.getByTestId("msg-user")).toHaveCount(1);
  await expect(page.getByTestId("msg-assistant")).toHaveCount(1);
  await expect(page.getByTestId("send")).toBeVisible({ timeout: 5 * 60_000 });
  if (EXPECT_LLM) await expect(page.getByTestId("msg-assistant").getByTestId("answer-copy")).toBeVisible();
  await deleteConversation(page);
});

// ADR-030: a forecast without an indicator is asked back; an option is a button that continues the same table.
test("chat: noaniq savolda AI variant so‘raydi, variant bosilganda hisoblaydi", async ({ page }) => {
  test.skip(!EXPECT_PLAN, "needs a model that plans the forecast");
  test.setTimeout(10 * 60_000);
  const up = await page.request.post("/api/datasets?filename=respublika_savol_e2e.xlsx&confidential=false", {
    data: readFileSync(REPUBLIC_XLSX),
    headers: { "content-type": "application/octet-stream" },
  });
  expect(up.status()).toBe(201);
  datasetId = ((await up.json()) as { id: string }).id;
  await page.goto(`/chat?d=${datasetId}`);
  await expect(page.getByTestId("attachment")).toBeVisible();
  await page.getByTestId("composer").fill("5 yilga prognoz qiling");
  await page.getByTestId("send").click();
  const options = page.getByTestId("clarify-option");
  await expect(options.first()).toBeVisible({ timeout: 4 * 60_000 });
  expect(await options.count()).toBeGreaterThanOrEqual(2);
  const option = (await options.first().textContent())!;
  await options.first().click();
  await expect(page.getByTestId("msg-user").nth(1)).toContainText(option);
  await expect(options).toHaveCount(0); // answered: no buttons any more
  await expect(page.getByTestId("send")).toBeVisible({ timeout: 7 * 60_000 });
  const run = page.getByTestId("msg-assistant").nth(1).getByTestId("run");
  await expect(run.getByRole("region", { name: uz.ai.computed }).first()).toBeVisible();

  await deleteConversation(page);
});
