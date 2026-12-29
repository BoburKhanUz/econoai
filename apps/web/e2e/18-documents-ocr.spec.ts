// Scanned PDF (ADR-020): an image-only PDF with no text layer, built in the test from our own text
// (e2e/fixtures/scanned-pdf.ts), is parsed by the REAL worker (Docling + Tesseract OCR). The documents page must
// show the OCR mark («1 bet OCR») and the OCR warning; with E2E_EXPECT_LLM=1 a question is answered from the OCR
// text, the excerpts hold the rendered words, and with E2E_EXPECT_CITATIONS=1 the answer must carry an [n] citation
// to one of them (structure only: the wording is not judged).
import { uz } from "../src/i18n/uz";
import { EXPECT_CITATIONS, EXPECT_LLM } from "./env";
import { acceptNextDialog, expect, test } from "./fixtures";
import { scannedPdf } from "./fixtures/scanned-pdf";

const t = uz.documents;
const FILENAME = "skan-namuna-e2e.pdf";

type Doc = { id: string; filename: string; title: string; status: string; pages: number | null; chunks: number | null; ocr_pages: number | null; error: string | null };

let documentId: string | null = null;

test.afterEach(async ({ page }) => {
  // Safety net if the test failed before deleting the document in the UI.
  if (documentId) {
    const r = await page.request.delete(`/api/documents/${documentId}`);
    expect([204, 404]).toContain(r.status());
    documentId = null;
  }
});

test("skanerlangan PDF: OCR orqali o‘qiladi, «OCR» belgisi va ogohlantirish; savolga [n] havolali javob (LLM)", async ({ page, browser }, testInfo) => {
  // OCR in the worker took 5 s on the CPU stack (2026-12-24); the first Docling run can take minutes.
  test.setTimeout((EXPECT_LLM ? 25 : 16) * 60_000);
  const pdf = await scannedPdf(browser);
  // Kept in the report, so a CI failure can be checked against the exact bytes the worker received.
  await testInfo.attach("scanned.pdf", { body: pdf, contentType: "application/pdf" });
  // The fixture really has no text layer: no text operators in the page content, one JPEG image.
  expect(pdf.includes(Buffer.from("/DCTDecode"))).toBe(true);
  expect(pdf.includes(Buffer.from("/Font")), "no font resource, so no text layer").toBe(false);

  await page.goto("/documents");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);
  const uploaded = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/documents");
  await page.getByTestId("upload-input").setInputFiles({ name: FILENAME, mimeType: "application/pdf", buffer: pdf });
  expect((await uploaded).status()).toBe(201);
  const list = (await (await page.request.get("/api/documents")).json()) as Doc[];
  const mine = list.find((d) => d.filename === FILENAME);
  expect(mine, "uploaded document is listed by the API").toBeDefined();
  documentId = mine!.id;

  const doc = page.getByTestId("doc").filter({ hasText: FILENAME });
  await expect(doc).toHaveCount(1);
  // «Xato» (failed) must not be waited out for 15 minutes: stop on either final state, then require «Tayyor».
  await expect(doc.getByTestId("doc-status")).toHaveText(new RegExp(`^(${t.statuses.ready}|${t.statuses.failed})$`), { timeout: 15 * 60_000 });
  const parsed = (await (await page.request.get(`/api/documents/${documentId}`)).json()) as Doc;
  expect(parsed.status, `worker error: ${parsed.error}`).toBe("ready");
  expect(parsed.pages).toBe(1);
  expect(parsed.ocr_pages, "the only page has no text layer, so it must be read by OCR").toBe(1);
  expect(parsed.chunks ?? 0).toBeGreaterThan(0);

  // What the user sees: the OCR mark in the document line and the warning to check numbers against the scan.
  await expect(doc.getByTestId("doc-status")).toHaveText(t.statuses.ready);
  await expect(doc).toContainText(t.ocrPages(1, 1));
  await expect(doc).toContainText(t.pages(1));
  await doc.hover();
  await doc.getByTestId("doc-menu").click();
  await expect(doc.getByTestId("doc-ocr")).toHaveText(t.ocrCheck);
  await expect(doc.getByTestId("doc-ocr")).toBeVisible();
  await page.keyboard.press("Escape");
  await doc.hover();
  await doc.getByTestId("doc-menu").click();
  await expect(doc).toContainText(t.chunks(parsed.chunks!));
  await doc.getByTestId("doc-menu").click();

  if (EXPECT_LLM) {
    await doc.getByRole("checkbox").check();
    await expect(page.getByTestId("doc-chosen").getByRole("listitem")).toHaveText(FILENAME);
    await page.getByTestId("ask-input").fill("Qaysi viloyatda investitsiyalar oshgani aytilgan?");
    await page.getByTestId("ask-submit").click();
    const answer = page.getByTestId("answer");
    await expect(answer).toHaveCount(1);
    await expect(answer).toHaveAttribute("aria-busy", "false", { timeout: 8 * 60_000 });
    await expect(answer.getByTestId("answer-error")).toHaveCount(0);
    await expect(answer.locator(".msg-body")).not.toBeEmpty();

    // The excerpts are the OCR text of the scan (Tesseract output, not the model's): the rendered words are there.
    // One scanned page is one or two passages; a card opens the whole passage beside the answer.
    const cards = answer.getByTestId("source-card");
    await expect(cards.first()).toContainText(parsed.title);
    const passage = page.getByTestId("passage");
    const texts: string[] = [];
    for (let i = 0; i < (await cards.count()); i++) {
      await cards.nth(i).click();
      await expect(passage).toContainText(parsed.title);
      texts.push(await passage.getByTestId("passage-text").innerText());
      await page.keyboard.press("Escape");
      await expect(passage).toHaveCount(0);
    }
    expect(texts.some((x) => x.includes("Samarqand")), "the scanned words are in a passage").toBe(true);

    // The warning about OCR text stays with the answer, where the list of documents is no longer on the page.
    await expect(answer.getByText(t.ocrCheck)).toBeVisible();

    // [n] markers link to given excerpts; server-flagged invalid markers match the text (R-6). The real demo model
    // must cite (E2E_EXPECT_CITATIONS=1); the CI tiny model (64 output tokens) does not, and then the page must
    // show the server's «no citation» warning instead.
    const cites = answer.getByTestId("cite");
    const check = answer.getByTestId("answer-check");
    if (EXPECT_CITATIONS) {
      expect(await cites.count(), "the answer cites an OCR excerpt with [n]").toBeGreaterThan(0);
    } else if ((await cites.count()) === 0) {
      await expect(check).toContainText(t.uncited);
    }
    const nSources = parsed.chunks!;
    for (const href of await cites.evaluateAll((els) => els.map((e) => e.getAttribute("href") ?? ""))) {
      const n = Number(href.match(/(\d+)$/)?.[1]);
      expect(n >= 1 && n <= nSources, `citation ${href} points to one of the ${nSources} excerpts`).toBe(true);
    }
    const flaggedInText = (await answer.getByTestId("cite-invalid").count()) > 0;
    const flaggedByServer = (await check.getByTestId("answer-invalid-markers").count()) > 0;
    expect(flaggedInText, "invalid [n] markers in the text vs the warning line").toBe(flaggedByServer);
    test.info().annotations.push({
      type: "info",
      description: `ocr_pages=${parsed.ocr_pages} chunks=${parsed.chunks} cites=${await cites.count()} invalid=${flaggedByServer} (model wording not judged)`,
    });
  } else {
    test.info().annotations.push({ type: "info", description: "E2E_EXPECT_LLM is not 1: the question on the OCR text is not asked" });
  }

  if (EXPECT_LLM) await page.getByTestId("tool-restart").click();
  const confirmed = acceptNextDialog(page);
  await doc.hover();
  await doc.getByTestId("doc-delete").click();
  expect(await confirmed).toBe(t.confirmDelete);
  await expect(page.getByTestId("doc").filter({ hasText: FILENAME })).toHaveCount(0);
  documentId = null;
});
