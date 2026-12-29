import path from "node:path";

import { uz } from "../src/i18n/uz";
import { EXPECT_LLM } from "./env";
import { acceptNextDialog, expect, test } from "./fixtures";

const t = uz.documents;
// The same 2-page Uzbek PDF scripts/smoke_test.py parses (a Hausman test passage on page 2).
const PDF = path.resolve(__dirname, "../../../services/api/tests/fixtures/documents/test_uz_2pages.pdf");

let documentId: string | null = null;

test.afterEach(async ({ page }) => {
  // Safety net if the test failed before deleting the document in the UI.
  if (documentId) {
    const r = await page.request.delete(`/api/documents/${documentId}`);
    expect([204, 404]).toContain(r.status());
    documentId = null;
  }
});

// R-6: the answer card shows the server's check of the finished answer (app/documents/qa.py `answer_check`):
// markers to excerpts that were not given and numbers found in no excerpt. Structure only: the model's answer
// is never judged; whatever it wrote, the card must show the check and flag exactly what the server flagged.
// Needs Docling in the worker and a local model, so it runs only with E2E_EXPECT_LLM=1 (as CI does).
test("hujjat Q&A: javob [n] havolalari va tekshiruv natijasi bilan (R-6)", async ({ page }) => {
  test.skip(!EXPECT_LLM, "E2E_EXPECT_LLM=1 kerak: Docling (worker) va lokal model");
  test.setTimeout(20 * 60_000);
  await page.goto("/documents");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);

  const uploaded = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/documents");
  await page.getByTestId("upload-input").setInputFiles(PDF);
  expect((await uploaded).status()).toBe(201);
  // The id comes from the list (the browser does not always keep the body of a raw-body upload response).
  const list = (await (await page.request.get("/api/documents")).json()) as { id: string; filename: string }[];
  const mine = list.find((d) => d.filename === path.basename(PDF));
  expect(mine, "uploaded document is listed by the API").toBeDefined();
  documentId = mine!.id;

  // Docling parses in the worker (CI allows the smoke test 900 s for the same file); the page polls the list.
  const doc = page.getByTestId("doc");
  await expect(doc).toHaveCount(1);
  await expect(doc.getByTestId("doc-status")).toHaveText(t.statuses.ready, { timeout: 15 * 60_000 });

  await page.getByTestId("ask-input").fill("Hausman testi nima uchun ishlatiladi?");
  await page.getByTestId("ask-submit").click();
  const answer = page.getByTestId("answer");
  await expect(answer).toHaveCount(1);
  await expect(answer).toHaveAttribute("aria-busy", "false", { timeout: 5 * 60_000 });

  await expect(answer.getByTestId("answer-error")).toHaveCount(0);
  // A card opens the whole passage of the document beside the answer.
  await answer.getByTestId("source-card").first().click();
  await expect(page.getByTestId("passage").getByTestId("passage-text")).not.toBeEmpty();
  await page.getByTestId("passage-close").click();
  await expect(page.getByTestId("passage")).toHaveCount(0);
  await expect(answer.locator(".msg-body")).not.toBeEmpty();

  // The line of steps says that the answer was checked; what the check found is under the answer.
  const check = answer.getByTestId("answer-check");
  const ok = (await answer.getByTestId("step-check").getAttribute("data-state")) === "done";
  await expect(answer.getByTestId("steps-summary")).toContainText(ok ? uz.chat.steps.textCheckBrief : uz.chat.steps.problemBrief);
  await expect(check).toHaveCount(ok ? 0 : 1);

  // A marker flagged in the text (number outside the source list) and the server's invalid_markers agree.
  const flaggedInText = (await answer.getByTestId("cite-invalid").count()) > 0;
  const flaggedByServer = (await check.getByTestId("answer-invalid-markers").count()) > 0;
  expect(flaggedInText, "invalid [n] markers in the text vs the warning line").toBe(flaggedByServer);
  test.info().annotations.push({
    type: "info",
    description: `cites=${await answer.getByTestId("cite").count()} invalid=${flaggedByServer} ok=${ok} (model output not judged)`,
  });

  // «Boshidan» goes back to the list, where the document can be deleted.
  await page.getByTestId("tool-restart").click();
  await expect(answer).toHaveCount(0);
  const confirmed = acceptNextDialog(page);
  await doc.hover();
  await doc.getByTestId("doc-delete").click();
  expect(await confirmed).toBe(t.confirmDelete);
  await expect(doc).toHaveCount(0);
  documentId = null;
});
