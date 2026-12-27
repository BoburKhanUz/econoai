import { uz } from "../src/i18n/uz";
import { EXPECT_LLM } from "./env";
import { acceptNextDialog, expect, test } from "./fixtures";

const t = uz.chat;

// Structure only (stream started, AI card, Lokal badge, finished): answer quality is never judged here.
// CI runs a tiny model (qwen2.5:0.5b); a local CPU model can take minutes, hence the long timeout.
test("AI suhbat: javob oqim bilan keladi va lokal model belgisi bilan tugaydi", async ({ page }) => {
  test.setTimeout(6 * 60_000);
  await page.goto("/chat");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.newChat);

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
  await expect(answer.getByTitle(uz.ai.aiText)).toBeVisible();

  // Finished: the composer's send button replaces the stop button.
  await expect(page.getByTestId("send")).toBeVisible({ timeout: 5 * 60_000 });
  await expect(answer.locator(".caret, .streaming")).toHaveCount(0);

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
      await expect(failure).toContainText(new RegExp(`^(${t.status.error}|${t.status.partial}): `));
      test.info().annotations.push({ type: "warning", description: `no model answered: ${await failure.textContent()}` });
    } else {
      await expect(badge).toHaveText(uz.llm.local);
    }
  }

  // The conversation is stored and listed; delete it again.
  const conversations = page.getByRole("complementary", { name: t.conversations });
  await expect(conversations.locator(".conv")).toHaveCount(1);
  const confirmed = acceptNextDialog(page);
  await page.getByRole("button", { name: t.delete, exact: true }).click();
  expect(await confirmed).toBe(t.confirmDelete);
  await expect(conversations.getByText(t.empty)).toBeVisible();
});
