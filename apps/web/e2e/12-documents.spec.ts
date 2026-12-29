import { randomBytes } from "node:crypto";

import { uz } from "../src/i18n/uz";
import { BACKEND } from "./env";
import { acceptNextDialog, expect, test } from "./fixtures";
import { docx } from "./ooxml";

const t = uz.documents;

type Doc = { id: string; filename: string; status: string; pages: number | null; chunks: number | null; confidential: boolean; embedding_model: string | null };

let documentId: string | null = null;

test.afterEach(async ({ page }) => {
  // Safety net if the test failed before deleting the document in the UI.
  if (documentId) {
    const r = await page.request.delete(`/api/documents/${documentId}`);
    expect([204, 404]).toContain(r.status());
    documentId = null;
  }
});

// QA-4 (F8): the documents page without a language model — upload validation, parsing state, marking as
// confidential and deletion. Questions to the documents need a model and are covered by 11-documents-qa-llm.
test("hujjatlar: noto‘g‘ri fayl o‘zbekcha rad etiladi, DOCX tahlil qilinadi, maxfiy belgilanadi va o‘chiriladi (LLM kerak emas)", async ({
  page,
}) => {
  // Parsing runs in the worker (Docling); CI allows the smoke test 900 s for a document.
  test.setTimeout(15 * 60_000);
  await page.goto("/documents");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);

  const input = page.getByTestId("upload-input");
  const alert = page.getByRole("main").getByRole("alert");
  const rows = page.getByTestId("doc");
  const uploadResponse = () =>
    page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/documents");

  // Refused uploads: the server checks the content (not the name) and answers in Uzbek; nothing is listed.
  const refused: { name: string; mimeType: string; buffer: Buffer; status: number; message: string }[] = [
    { name: "izoh.txt", mimeType: "text/plain", buffer: Buffer.from("Oddiy matnli fayl, PDF ham, DOCX ham emas.\n"), status: 415, message: BACKEND.documentUnsupported },
    // Legacy Word: the OLE container signature.
    { name: "eski.doc", mimeType: "application/msword", buffer: Buffer.concat([Buffer.from("d0cf11e0a1b11ae1", "hex"), Buffer.alloc(504)]), status: 415, message: BACKEND.documentLegacyDoc },
    { name: "bosh.pdf", mimeType: "application/pdf", buffer: Buffer.alloc(0), status: 422, message: BACKEND.documentEmpty },
  ];
  for (const f of refused) {
    const res = uploadResponse();
    await input.setInputFiles({ name: f.name, mimeType: f.mimeType, buffer: f.buffer });
    expect((await res).status(), f.name).toBe(f.status);
    await expect(alert).toHaveText(f.message);
    await expect(rows.filter({ hasText: f.name })).toHaveCount(0);
  }

  // A real Word package (built here like scripts/smoke_test.py does); a unique name tells it apart in the list.
  const filename = `e2e-${randomBytes(3).toString("hex")}.docx`;
  const uploaded = uploadResponse();
  await input.setInputFiles({
    name: filename,
    mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    buffer: docx([
      "Hausman testi qat’iy va tasodifiy effektlar modelini tanlashda qo‘llanadi.",
      "Pul o‘tkazmalari uy xo‘jaliklari iste’molini barqarorlashtiradi.",
    ]),
  });
  expect((await uploaded).status()).toBe(201);
  await expect(alert).toHaveCount(0);
  // The id comes from the list (the browser does not always keep the body of a raw-body upload response).
  const listed = (await (await page.request.get("/api/documents")).json()) as Doc[];
  const mine = listed.find((d) => d.filename === filename);
  expect(mine, "uploaded document is listed by the API").toBeDefined();
  documentId = mine!.id;

  const row = rows.filter({ hasText: filename });
  await expect(row).toHaveCount(1);
  const status = row.getByTestId("doc-status");
  // The page polls while the document is queued or parsing; it ends either ready or failed (with the reason shown).
  const { ready, failed } = t.statuses;
  await expect(status).toHaveText(new RegExp(`^(${ready}|${failed})$`), { timeout: 14 * 60_000 });
  if ((await status.textContent()) === failed) {
    throw new Error(`document parse failed in the worker: ${await row.locator(".error").textContent()}`);
  }

  // What the row says is what the API stored: chunk count, no pages for a Word file, embeddings or full text only.
  const doc = (await (await page.request.get(`/api/documents/${documentId}`)).json()) as Doc;
  expect(doc.status).toBe("ready");
  expect(doc.chunks ?? 0).toBeGreaterThanOrEqual(1);
  expect(doc.pages ?? 0).toBe(0);
  // The actions of a row appear when it is hovered (or focused).
  const menu = row.getByTestId("doc-menu");
  await row.hover();
  await menu.click();
  await expect(row).toContainText(filename);
  await expect(row).toContainText(t.chunks(doc.chunks!));
  if (doc.embedding_model) await expect(row).not.toContainText(t.noEmbeddings);
  else await expect(row).toContainText(t.noEmbeddings);
  await menu.click();
  // A ready document can be asked about (the question is not sent here: answers need a model).
  await page.getByTestId("ask-input").fill("Hausman testi nima?");
  await expect(page.getByTestId("ask-submit")).toBeEnabled();
  await expect(page.getByText(t.noReady)).toHaveCount(0);
  await expect(page.getByText(t.waitReady)).toHaveCount(0);
  const scope = page.getByTestId("ask-scope");
  const heading = page.getByRole("heading", { level: 1 });
  const chosen = page.getByTestId("doc-chosen").getByRole("listitem");
  // A file just added is what the next question is about: it is chosen, and questions to begin with are offered.
  await expect(row.getByRole("checkbox")).toBeChecked();
  await expect(chosen).toHaveText(filename);
  await expect(heading).toHaveText(t.titleReady(1));
  await expect(page.getByTestId("doc-ready")).toContainText(filename);
  // (its one short section is not worth a question of its own)
  await expect(page.getByTestId("doc-starter")).toHaveText([...t.starters(1)]);
  await expect(page.getByTestId("drop-zone")).toBeHidden();
  await chosen.getByRole("button", { name: t.unchoose(filename) }).click();
  await expect(heading).toHaveText(t.title);
  await expect(page.getByTestId("doc-ready")).toHaveCount(0);
  await expect(scope).toHaveText(t.allReady);
  await row.getByRole("checkbox").check();
  await expect(heading).toHaveText(t.titleReady(1));
  await row.getByRole("checkbox").uncheck();
  await expect(row.getByRole("checkbox")).not.toBeChecked();
  await expect(scope).toHaveText(t.allReady);

  // Marking as confidential asks first and cannot be undone: the badge replaces the button.
  expect(doc.confidential).toBe(false);
  let confirmed = acceptNextDialog(page);
  await row.hover();
  await menu.click();
  await row.getByRole("button", { name: t.markConfidential, exact: true }).click();
  expect(await confirmed).toBe(t.confirmConfidential);
  await expect(row.getByText(t.confidentialBadge, { exact: true })).toBeVisible();
  await row.hover();
  await menu.click();
  await expect(row.getByText(t.confidentialReasons.user)).toBeVisible();
  await expect(row.getByRole("button", { name: t.markConfidential, exact: true })).toHaveCount(0);
  await menu.click();
  expect(((await (await page.request.get(`/api/documents/${documentId}`)).json()) as Doc).confidential).toBe(true);

  confirmed = acceptNextDialog(page);
  await row.hover();
  await row.getByTestId("doc-delete").click();
  expect(await confirmed).toBe(t.confirmDelete);
  await expect(row).toHaveCount(0);
  expect((await page.request.get(`/api/documents/${documentId}`)).status()).toBe(404);
  documentId = null;
});

test("hujjatlar: ro‘yxat bo‘sh bo‘lsa yuklash joyi, sudrab tashlangan fayl maxfiy bo‘lib yuklanadi (LLM kerak emas)", async ({ page }) => {
  await page.goto("/documents");
  const zone = page.getByTestId("drop-zone");
  await expect(zone).toBeVisible();
  await expect(page.getByTestId("doc")).toHaveCount(0);
  // Without a document the question has to wait, and the page says for what.
  await page.getByTestId("ask-input").fill("Qaysi model qo‘llangan?");
  await expect(page.getByTestId("ask-submit")).toBeDisabled();
  await expect(page.getByText(t.noDocs)).toBeVisible();

  await zone.getByText(t.confidentialUpload, { exact: true }).click();
  await expect(page.getByTestId("upload-confidential")).toBeChecked();
  await expect(page.getByText(t.confidentialOn)).toBeVisible();

  const filename = `e2e-${randomBytes(3).toString("hex")}.docx`;
  const transfer = await page.evaluateHandle(
    ({ name, bytes }) => {
      const data = new DataTransfer();
      data.items.add(new File([new Uint8Array(bytes)], name));
      return data;
    },
    { name: filename, bytes: [...docx(["Sudrab tashlangan hujjat."])] },
  );
  await zone.dispatchEvent("dragover", { dataTransfer: transfer });
  await expect(zone).toHaveAttribute("data-over", "true");
  const uploaded = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/documents");
  await zone.dispatchEvent("drop", { dataTransfer: transfer });
  expect((await uploaded).status()).toBe(201);
  const listed = (await (await page.request.get("/api/documents")).json()) as Doc[];
  const mine = listed.find((d) => d.filename === filename);
  expect(mine?.confidential).toBe(true);
  documentId = mine!.id;
  const row = page.getByTestId("doc");
  await expect(row).toHaveCount(1);
  await expect(row.getByText(t.confidentialBadge, { exact: true })).toBeVisible();

  const confirmed = acceptNextDialog(page);
  await row.hover();
  await row.getByTestId("doc-delete").click();
  expect(await confirmed).toBe(t.confirmDelete);
  await expect(row).toHaveCount(0);
  documentId = null;
});
