import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";

import type { Locator, Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import type { ChatMessage, DocumentsToolData, SearchToolData } from "../src/lib/api";
import { BACKEND, EXPECT_CITATIONS, EXPECT_LLM, EXPECT_PLAN } from "./env";
import { deleteConversation, reopenLatest } from "./chat";
import { expect, test } from "./fixtures";
import { docx, zipText } from "./ooxml";

const t = uz.chat;
const TURN = /^\/api\/chat\/conversations\/([^/]+)\/turn$/;

let documentId: string | null = null;
let conversationId: string | null = null;

test.afterEach(async ({ page }) => {
  // Safety net if the test failed half-way.
  for (const url of [documentId && `/api/documents/${documentId}`, conversationId && `/api/chat/conversations/${conversationId}`])
    if (url) expect([204, 404]).toContain((await page.request.delete(url)).status());
  documentId = conversationId = null;
});

/** Sends the composer's text; returns the /turn request body once the stream has opened. */
async function sendTurn(page: Page, question: string): Promise<Record<string, unknown>> {
  await page.getByTestId("composer").fill(question);
  const streamed = page.waitForResponse(
    (r) => r.request().method() === "POST" && TURN.test(new URL(r.url()).pathname),
  );
  await page.getByTestId("send").click();
  const response = await streamed;
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toMatch(/^text\/event-stream/);
  conversationId = TURN.exec(new URL(response.url()).pathname)![1];
  return response.request().postDataJSON() as Record<string, unknown>;
}

/** The stored answer, which the page must show the same way as the live one. */
async function storedAnswer(page: Page): Promise<ChatMessage> {
  const conv = (await (await page.request.get(`/api/chat/conversations/${conversationId}`)).json()) as { messages: ChatMessage[] };
  return conv.messages.at(-1)!;
}

/** Downloads a Word file with the button and returns the text of its body (XML). */
async function wordFile(page: Page, button: Locator): Promise<string> {
  const downloaded = page.waitForEvent("download");
  await button.click();
  const file = await downloaded;
  expect(file.suggestedFilename()).toMatch(/\.docx$/);
  return zipText(readFileSync((await file.path())!), "word/document.xml") ?? "";
}

/** A passed check is said in the line of steps, a failed one also under the text. */
async function expectCheckShown(answer: Locator) {
  const failed = (await answer.getByTestId("step-check").getAttribute("data-state")) === "error";
  await expect(answer.getByTestId("answer-check")).toHaveCount(failed ? 1 : 0);
  await expect(answer.getByTestId("steps-summary")).toContainText(failed ? t.steps.problemBrief : t.steps.textCheckBrief);
}

/** Cards for up to three sources; the last one stands for the rest. Opens the full list with it. */
async function openSources(answer: Locator, total: number) {
  const more = answer.getByTestId("sources-more");
  const cards = answer.getByTestId("source-card");
  await expect(cards).toHaveCount(total > 3 ? 2 : total);
  if (total > 3) {
    await expect(more).toContainText(t.found.more(total - 2));
    await more.click();
  } else await cards.first().click();
}

/** The passages of a two-line document: a card opens the whole text beside the answer, Escape closes it. */
async function expectPassages(page: Page, answer: Locator, total: number) {
  await expect(answer.getByTestId("source-card")).toHaveCount(total);
  await answer.getByTestId("source-card").first().click();
  const passage = page.getByTestId("passage");
  await expect(passage.getByTestId("passage-text")).toContainText("Hausman");
  await expect(passage.getByText(uz.documents.passage.short)).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(passage).toHaveCount(0);
  await expect(answer.getByTestId("source-card").first()).toBeFocused();
}

// The tool is forced: the tiny CI model is not expected to route well. Structure only, the text is never judged.
test("chat: «Ilmiy qidiruv» — qadamlar, topilgan ishlar havolasi bilan, tarixda saqlanadi", async ({ page }) => {
  test.setTimeout(8 * 60_000);
  await page.goto("/chat");
  const mode = page.getByTestId("tool-mode");
  await expect(mode).toHaveValue("auto");
  await mode.selectOption("search");
  const body = await sendTurn(page, "Remittances and household consumption");
  expect(body.tool).toBe("search");
  expect(body).not.toHaveProperty("document_ids");

  const answer = page.getByTestId("msg-assistant");
  await expect(answer).toHaveCount(1);
  await expect(answer.getByTestId("step-route")).toHaveText(t.steps.routeBy.user(t.steps.routeNames.search));
  await expect(page.getByTestId("send")).toBeVisible({ timeout: 7 * 60_000 });

  const stored = await storedAnswer(page);
  const data = stored.tool_data as SearchToolData;
  expect(data.kind).toBe("search");
  const works = answer.getByTestId("work");
  if (data.works.length === 0) {
    // An outage of every database is accepted (as in 05-search). A working database that found nothing means a bad
    // query: the model names the concepts, so only the demo model has to get them right.
    const answered = data.sources.some((s) => s.status === "ok");
    if (EXPECT_PLAN) expect(answered, `«${data.query.search_text}» found nothing`).toBe(false);
    await expect(answer.getByTestId("step-search")).toHaveAttribute("data-state", answered ? "done" : "error");
    test.info().annotations.push({
      type: "warning",
      description: answered ? `nothing found for «${data.query.search_text}»` : "no academic database answered",
    });
    await deleteConversation(page);
    return;
  }

  await expect(answer.getByTestId("step-search")).toHaveAttribute("data-state", "done");
  // route, search, answer, check; and reading the full texts, when it happened
  await expect(answer.locator("[data-testid^='step-']")).toHaveCount(data.read === undefined ? 4 : 5);
  await expect(answer.getByTestId("steps-summary")).toContainText(t.steps.searchBrief(data.works.length));
  expect(data.works.every((w) => !w.work.provenance.is_sample), "real records only").toBe(true);

  // Compact cards first; the full records (save, abstract, databases) are one click away, and fold back.
  await expect(works).toHaveCount(0);
  await openSources(answer, data.works.length);
  await expect(works).toHaveCount(data.works.length);
  await expect(answer.getByTestId("summarized-note")).toBeVisible();
  await expect(works.first().locator(".badge-source")).toHaveCount(1);
  const links = await works.locator("a[href^='http']").count();
  expect(links, "at least one work links to its source").toBeGreaterThan(0);
  await answer.getByTestId("sources-fold").click();
  await expect(works).toHaveCount(0);

  if (EXPECT_LLM) {
    await expect(answer.getByTestId("step-answer")).toHaveAttribute("data-state", "done");
    await expect(answer.getByTestId("step-check")).toHaveAttribute("data-state", /^(done|error)$/);
    await expectCheckShown(answer);
    await expect(answer.getByTestId("msg-locality")).toHaveText(uz.llm.local);
    if (EXPECT_CITATIONS) await expect(answer.getByTestId("cite").first()).toBeVisible();
    const cite = answer.getByTestId("cite").first();
    if (await cite.count()) {
      const n = (await cite.textContent())!.trim();
      await cite.click();
      await expect(works.filter({ hasText: `[${n}]` }).first()).toBeFocused();
    }
  }

  // The conversation as a Word file (ADR-031): the question and the found works are in it. Without a model the works
  // are stored with a failed answer, which the report leaves out.
  if (stored.status === "complete") {
    for (const button of [page.getByTestId("conversation-report"), answer.getByTestId("answer-word")]) {
      const xml = await wordFile(page, button);
      expect(xml).toContain("Remittances and household consumption");
      expect(xml).toContain(BACKEND.reportReferences);
    }
  }

  // The choice is per conversation: a new one starts with the automatic mode again.
  await expect(mode).toHaveValue("search");
  await page.getByTestId("new-chat").click();
  await expect(mode).toHaveValue("auto");

  await reopenLatest(page);
  await expect(page.getByTestId("source-card")).toHaveCount(data.works.length > 3 ? 2 : data.works.length);
  await expect(page.getByTestId("step-search")).toHaveAttribute("data-state", "done");
  await deleteConversation(page);
});

test("chat: hujjat biriktirib savol — tayyor bo‘lishi kutiladi, javob parchalar bilan, tarixda biriktirilgan qoladi", async ({
  page,
}) => {
  // Docling parses in the worker (CI allows 900 s for a document), then a CPU model answers.
  test.setTimeout(22 * 60_000);
  await page.goto("/chat");
  const filename = `chat-e2e-${randomBytes(3).toString("hex")}.docx`;
  await page.getByTestId("attach-data").click();
  const uploaded = page.waitForResponse(
    (r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/documents",
  );
  await page.getByTestId("attach-doc-upload").setInputFiles({
    name: filename,
    mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    buffer: docx([
      "Hausman testi qat’iy va tasodifiy effektlar modelini tanlashda qo‘llanadi.",
      "Pul o‘tkazmalari uy xo‘jaliklari iste’molini barqarorlashtiradi.",
    ]),
  });
  expect((await uploaded).status()).toBe(201);
  // The id comes from the list (the browser does not always keep the body of a raw-body upload response).
  const list = (await (await page.request.get("/api/documents")).json()) as { id: string; filename: string }[];
  documentId = list.find((d) => d.filename === filename)?.id ?? null;
  expect(documentId, "uploaded document is listed by the API").not.toBeNull();

  const chip = page.getByTestId("attachment-doc");
  await expect(chip).toHaveCount(1);
  await expect(page.getByTestId("attach-panel")).toHaveCount(0);
  // With a file attached there is nothing to choose.
  await expect(page.getByTestId("tool-mode")).toHaveCount(0);
  await page.getByTestId("composer").fill("Hausman testi nima uchun qo‘llanadi?");
  // While the worker reads the document the question cannot be sent (both read at the same moment).
  const now = await page.evaluate(() => ({
    status: document.querySelector<HTMLElement>('[data-testid="attachment-doc"]')?.dataset.status,
    sendDisabled: document.querySelector<HTMLButtonElement>('[data-testid="send"]')?.disabled,
  }));
  if (now.status !== "ready") expect(now.sendDisabled, `send while the document is ${now.status}`).toBe(true);
  await expect(chip).toHaveAttribute("data-status", /^(ready|failed)$/, { timeout: 15 * 60_000 });
  expect(await chip.getAttribute("data-status"), "the worker parsed the document").toBe("ready");
  await expect(page.getByTestId("send")).toBeEnabled();

  const body = await sendTurn(page, "Hausman testi nima uchun qo‘llanadi?");
  expect(body.document_ids).toEqual([documentId]);
  expect(body).not.toHaveProperty("tool");
  await expect(page.getByTestId("msg-user").getByTestId("msg-doc")).toHaveCount(1);
  await expect(page.getByTestId("send")).toBeVisible({ timeout: 5 * 60_000 });

  const answer = page.getByTestId("documents-answer");
  await expect(answer.locator("[data-testid^='step-']")).toHaveCount(4);
  await expect(answer.getByTestId("step-find")).toHaveAttribute("data-state", "done");
  const data = (await storedAnswer(page)).tool_data as DocumentsToolData;
  expect(data.sources.length, "the question repeats the document's words").toBeGreaterThan(0);
  await expectPassages(page, answer, data.sources.length);
  if (EXPECT_LLM) {
    await expect(answer.getByTestId("step-answer")).toHaveAttribute("data-state", "done");
    await expectCheckShown(answer);
    // Invented markers are flagged in the text and in the warning alike.
    const inText = (await answer.getByTestId("cite-invalid").count()) > 0;
    expect((await answer.getByTestId("answer-invalid-markers").count()) > 0).toBe(inText);
  } else {
    await expect(answer.getByTestId("step-answer")).toHaveAttribute("data-state", /^(done|error)$/);
  }

  await reopenLatest(page);
  await expectPassages(page, page.getByTestId("documents-answer"), data.sources.length);
  await expect(page.getByTestId("attachment-doc")).toHaveAttribute("data-status", "ready");
  await page.getByTestId("attachment-doc-remove").click();
  await expect(page.getByTestId("tool-mode")).toBeVisible();
  await deleteConversation(page);
});

// Plain chat, so that it depends on nothing but a model that answers.
test("chat: «Qayta yozish» — savol ikki marta so‘ralmaydi, yangi javob eskisining o‘rniga yoziladi; «Word» faqat shu javobni beradi", async ({
  page,
}) => {
  test.skip(!EXPECT_LLM, "needs a model that finishes an answer");
  test.setTimeout(16 * 60_000);
  await page.goto("/chat");
  await page.getByTestId("tool-mode").selectOption("chat");
  const answers = page.getByTestId("msg-assistant");
  const questions = ["Inflyatsiya nima? Bir gap bilan javob bering.", "Deflyatsiya nima? Bir gap bilan javob bering."];
  for (const [i, q] of questions.entries()) {
    await sendTurn(page, q);
    await expect(answers.nth(i).getByTestId("answer-word")).toBeVisible({ timeout: 5 * 60_000 });
  }
  // Only the last answer can be written again.
  await expect(page.getByTestId("answer-rewrite")).toHaveCount(1);
  const before = await storedAnswer(page);

  // One answer as a file: its question is in it, the other one is not.
  const xml = await wordFile(page, answers.nth(1).getByTestId("answer-word"));
  expect(xml).toContain("Deflyatsiya nima?");
  expect(xml).not.toContain("Inflyatsiya nima?");

  const again = page.waitForRequest((r) => r.method() === "POST" && TURN.test(new URL(r.url()).pathname));
  await answers.nth(1).getByTestId("answer-rewrite").click();
  expect((await again).postDataJSON()).toMatchObject({ content: questions[1], replace: true });
  await expect(page.getByTestId("answer-rewrite")).toHaveCount(0);
  await expect(page.getByTestId("answer-rewrite")).toBeVisible({ timeout: 5 * 60_000 });
  await expect(page.getByTestId("msg-user")).toHaveCount(2);
  await expect(answers).toHaveCount(2);

  const conv = (await (await page.request.get(`/api/chat/conversations/${conversationId}`)).json()) as { messages: ChatMessage[] };
  expect(conv.messages.map((m) => m.role)).toEqual(["user", "assistant", "user", "assistant"]);
  const after = conv.messages[3];
  expect([after.id, after.status]).toEqual([before.id, "complete"]);

  // Stopped half-way: the finished answer comes back, on the page and in the database.
  await page.getByTestId("answer-rewrite").click();
  await page.getByRole("button", { name: t.stop, exact: true }).click();
  await expect(page.getByText(t.rewriteStopped)).toBeVisible();
  await expect(answers).toHaveCount(2);
  expect((await storedAnswer(page)).content).toBe(after.content);
  await deleteConversation(page);
});
