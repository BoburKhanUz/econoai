import { uz } from "../src/i18n/uz";
import { EXPECT_LLM } from "./env";
import { deleteConversation } from "./chat";
import { expect, test } from "./fixtures";

const t = uz.chat;

// Structure only (stream started, AI card, Lokal badge, finished): answer quality is never judged here.
// CI runs a tiny model (qwen2.5:0.5b); a local CPU model can take minutes, hence the long timeout.
test("AI suhbat: javob oqim bilan keladi va lokal model belgisi bilan tugaydi", async ({ page }) => {
  test.setTimeout(6 * 60_000);
  await page.goto("/chat");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.emptyTitle);

  // Plain chat is chosen here, so this test does not depend on how a tiny model routes the question.
  await page.getByTestId("tool-mode").selectOption("chat");
  await page.getByTestId("composer").fill("Inflyatsiya nima? Bir gap bilan javob bering.");
  const streamed = page.waitForResponse(
    (r) => r.request().method() === "POST" && /^\/api\/chat\/conversations\/[^/]+\/turn$/.test(new URL(r.url()).pathname),
  );
  await page.getByTestId("send").click();
  const response = await streamed;
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toMatch(/^text\/event-stream/);

  await expect(page.getByTestId("msg-user")).toHaveCount(1);
  const answer = page.getByTestId("msg-assistant");
  await expect(answer).toHaveCount(1);
  await expect(answer).toContainText(t.assistant);

  // Finished: the composer's send button replaces the stop button.
  await expect(page.getByTestId("send")).toBeVisible({ timeout: 5 * 60_000 });
  await expect(answer.locator(".caret, .spinner")).toHaveCount(0);

  const badge = answer.getByTestId("msg-locality");
  const failure = answer.getByRole("alert");
  if (EXPECT_LLM) {
    await expect(failure).toHaveCount(0);
    await expect(badge).toHaveText(uz.llm.local);
    await expect(answer.locator(".msg-body")).not.toBeEmpty();
  } else {
    // Without a reachable model the answer ends with an Uzbek error instead (as scripts/smoke_test.py accepts).
    await expect(badge.or(failure).first()).toBeVisible();
    if (await failure.count()) {
      await expect(failure).toContainText(new RegExp(`^(${t.status.error}|${t.status.partial})(: |$)`));
      test.info().annotations.push({ type: "warning", description: `no model answered: ${await failure.textContent()}` });
    } else {
      await expect(badge).toHaveText(uz.llm.local);
    }
  }

  // Copy: the answer's text and nothing else (a plain answer has no sources), confirmed on the button.
  const copy = answer.getByTestId("answer-copy");
  if (await copy.count()) {
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    await copy.click();
    await expect(copy).toHaveText(t.copied);
    const copied = await page.evaluate(() => navigator.clipboard.readText());
    expect(copied.trim()).not.toBe("");
    expect(copied).not.toContain(t.copySources);
    await expect(copy).toHaveText(t.copy);
  }
  await expect(answer.getByTestId("answer-rewrite")).toHaveCount((await page.getByTestId("chat-error").count()) ? 0 : 1);

  // The conversation is stored and listed; delete it again.
  const conversations = page.getByRole("region", { name: t.conversations });
  await expect(conversations.locator(".conv")).toHaveCount(1);
  await deleteConversation(page);
  await expect(conversations.locator(".conv")).toHaveCount(0);
});

test("AI suhbat: noto‘g‘ri yoki begona havola aniq aytiladi, yangi savol yozsa bo‘ladi", async ({ page }) => {
  for (const id of ["nimadir", "00000000-0000-4000-8000-000000000000"]) {
    await page.goto("/tools"); // a new hash alone would not load the page again
    await page.goto(`/chat#${id}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.missingTitle);
    await expect(page.getByTestId("chat-missing")).toHaveText(t.missing);
    await page.getByTestId("composer").fill("Savol");
    await expect(page.getByTestId("send")).toBeEnabled();
  }
  await page.getByTestId("new-chat").click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.emptyTitle);
  await expect(page.getByTestId("chat-missing")).toHaveCount(0);
});

test("AI suhbat: boshlash tugmalari faqat o‘z fayllarini ko‘rsatadi, «+» hammasini", async ({ page }) => {
  await page.goto("/chat");
  const panel = page.getByTestId("attach-panel");
  const data = panel.getByRole("region", { name: t.dataGroup });
  const docs = panel.getByRole("region", { name: t.docGroup });

  await page.getByTestId("start-data").click();
  await expect(data).toBeVisible();
  await expect(docs).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);

  await page.getByTestId("start-book").click();
  await expect(docs).toBeVisible();
  await expect(data).toHaveCount(0);
  await page.getByRole("heading", { level: 1 }).click(); // a click elsewhere closes it
  await expect(panel).toHaveCount(0);

  await page.getByTestId("attach-data").click();
  await expect(data).toBeVisible();
  await expect(docs).toBeVisible();
  // The panel never covers the text field.
  const [box, field] = [(await panel.boundingBox())!, (await page.getByTestId("composer").boundingBox())!];
  expect(box.y >= field.y + field.height || box.y + box.height <= field.y).toBe(true);
});
