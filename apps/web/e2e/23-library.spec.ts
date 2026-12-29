import { randomBytes } from "node:crypto";

import { request, type Browser, type Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { appCli } from "./env";
import { acceptNextDialog, expect, test } from "./fixtures";
import { docx } from "./ooxml";

const t = uz.documents;

async function signIn(page: Page, who: { email: string; password: string }): Promise<void> {
  await page.goto("/login");
  await page.getByLabel(uz.auth.email, { exact: true }).fill(who.email);
  await page.getByLabel(uz.auth.password, { exact: true }).fill(who.password);
  await page.getByRole("button", { name: uz.auth.submitLogin }).click();
  await expect(page).toHaveURL(/\/chat$/);
  await page.goto("/documents");
}

async function freshPage(browser: Browser): Promise<Page> {
  return (await browser.newContext({ storageState: { cookies: [], origins: [] } })).newPage();
}

// ADR-037: an admin opens a book to everybody; the others read it and cannot change it. No language model is needed.
test("umumiy kutubxona: admin kitobni hammaga ochadi, boshqalar uni ko‘radi, lekin o‘zgartira olmaydi", async ({ browser, baseURL }) => {
  // Parsing runs in the worker (Docling); CI allows the smoke test 900 s for a document.
  test.setTimeout(15 * 60_000);
  const tag = randomBytes(4).toString("hex");
  const admin = { email: `e2e-lib-admin-${tag}@example.invalid`, password: randomBytes(18).toString("base64url") };
  const member = { email: `e2e-lib-member-${tag}@example.invalid`, password: randomBytes(18).toString("base64url") };
  appCli(["create-user", "--email", admin.email, "--name", "E2E Admin", "--admin", "--password-stdin"], `${admin.password}\n`);
  appCli(["create-user", "--email", member.email, "--name", "E2E A’zo", "--password-stdin"], `${member.password}\n`);
  const api = await request.newContext({ baseURL });
  try {
    expect((await api.post("/api/auth/login", { data: admin })).status()).toBe(200);
    const filename = `kitob-${tag}.docx`;
    const up = await api.post(`/api/documents?filename=${filename}`, {
      data: docx(["Hausman testi qat’iy va tasodifiy effektlar modelini tanlashda qo‘llanadi."]),
      headers: { "content-type": "application/octet-stream" },
    });
    expect(up.status()).toBe(201);
    const { id } = (await up.json()) as { id: string };
    await expect
      .poll(async () => ((await (await api.get(`/api/documents/${id}`)).json()) as { status: string }).status, {
        timeout: 14 * 60_000,
        intervals: [2_000],
      })
      .toBe("ready");

    const reader = await freshPage(browser);
    await signIn(reader, member);
    await expect(reader.getByTestId("library")).toHaveCount(0);

    const owner = await freshPage(browser);
    await signIn(owner, admin);
    const own = owner.getByTestId("doc").filter({ hasText: filename });
    await own.hover();
    await own.getByTestId("doc-menu").click();
    const asked = acceptNextDialog(owner);
    await own.getByTestId("doc-share").click();
    expect(await asked).toBe(t.confirmShare);
    await expect(own.getByTestId("doc-shared")).toHaveText(t.sharedBadge);

    // The reader finds it under «Umumiy kutubxona», can choose it, and has nothing to change or delete it with.
    await reader.reload();
    const book = reader.getByTestId("library").getByTestId("doc").filter({ hasText: filename });
    await expect(book).toBeVisible();
    await book.getByRole("checkbox").check();
    await expect(reader.getByTestId("doc-chosen").getByRole("listitem")).toHaveText(filename);
    await expect(book.getByTestId("doc-delete")).toHaveCount(0);
    await book.hover();
    await book.getByTestId("doc-menu").click();
    await expect(book.getByTestId("doc-share")).toHaveCount(0);
    await expect(book.getByRole("button", { name: t.markConfidential, exact: true })).toHaveCount(0);

    // Deleting asks with the words of the library, and the book disappears for the reader too.
    await own.hover();
    const asked2 = acceptNextDialog(owner);
    await own.getByTestId("doc-delete").click();
    expect(await asked2).toBe(t.confirmDeleteShared);
    await expect(own).toHaveCount(0);
    await reader.reload();
    await expect(reader.getByTestId("library")).toHaveCount(0);
  } finally {
    await api.dispose();
    appCli(["delete-user", "--email", member.email]);
    appCli(["delete-user", "--email", admin.email]);
  }
});
