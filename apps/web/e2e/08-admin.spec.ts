import { randomBytes } from "node:crypto";

import { request, type Locator, type Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import type { JobStatus } from "../src/lib/api";
import { appCli, BACKEND } from "./env";
import { acceptNextDialog, expect, test } from "./fixtures";

const t = uz.admin;
const a = uz.account;
/** services/api/app/auth/service.py `change_password` (not a UI string). */
const WRONG_CURRENT = "Hozirgi parol noto‘g‘ri.";

async function loginForm(page: Page, email: string, password: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel(uz.auth.email, { exact: true }).fill(email);
  await page.getByLabel(uz.auth.password, { exact: true }).fill(password);
  await page.getByRole("button", { name: uz.auth.submitLogin }).click();
  await expect(page).toHaveURL(/\/chat$/);
}

/** The admin panel is opened from the user menu; it starts on the overview. */
async function openPanel(page: Page): Promise<void> {
  await page.getByTestId("user-menu").click();
  await page.locator(".sidebar-user").getByRole("link", { name: uz.shell.admin }).click();
  await expect(page).toHaveURL(/\/admin/);
  await expect(page.getByRole("heading", { level: 1, name: t.title })).toBeVisible();
}

/** An account action is in the «…» menu of the user's row. */
async function rowAction(row: Locator, name: string): Promise<void> {
  await row.getByTestId("user-actions").click();
  await row.getByRole("button", { name, exact: true }).click();
}

/** Reads the one-time password panel of /admin and checks its note. */
async function readTempPassword(page: Page, email: string): Promise<string> {
  const panel = page.getByTestId("temp-password");
  await expect(panel).toBeVisible();
  await expect(panel).toContainText(t.temp.forUser(email));
  await expect(panel).toContainText(t.temp.note);
  await expect(panel.getByRole("heading", { name: t.temp.title })).toBeFocused();
  const value = (await page.getByTestId("temp-password-value").textContent())?.trim() ?? "";
  expect(value).toMatch(/^([A-Za-z2-9]{4}-){3}[A-Za-z2-9]{4}$/);
  return value;
}

test("oddiy foydalanuvchi: boshqaruv menyusi yo‘q, /admin suhbatga qaytaradi", async ({ page }) => {
  await page.goto("/chat");
  await page.getByTestId("user-menu").click();
  await expect(page.getByRole("link", { name: uz.account.title })).toBeVisible();
  await expect(page.getByRole("link", { name: uz.shell.admin })).toHaveCount(0);

  // The page is not shown at all: the browser is sent to the start page (the API refuses the user anyway).
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByTestId("admin-users")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: t.title })).toHaveCount(0);
  expect((await page.request.get("/api/admin/users")).status()).toBe(403);
});

test.describe("administrator", () => {
  // Fresh browser: the admin logs in through the form; the stored session belongs to an ordinary user.
  test.use({ storageState: { cookies: [], origins: [] } });

  test("foydalanuvchini faolsizlantirish, qayta faollashtirish va rolini o‘zgartirish", async ({ page, baseURL }) => {
    const tag = randomBytes(4).toString("hex");
    const admin = { email: `e2e-admin-${tag}@example.invalid`, password: randomBytes(18).toString("base64url") };
    const member = { email: `e2e-member-${tag}@example.invalid`, password: randomBytes(18).toString("base64url") };
    appCli(["create-user", "--email", admin.email, "--name", "E2E Admin", "--admin", "--password-stdin"], `${admin.password}\n`);
    appCli(["create-user", "--email", member.email, "--name", "E2E A’zo", "--password-stdin"], `${member.password}\n`);
    const api = await request.newContext({ baseURL });
    try {
      // The member has an active session before the admin acts.
      expect((await api.post("/api/auth/login", { data: member })).status()).toBe(200);
      expect((await api.get("/api/auth/me")).status()).toBe(200);

      await page.goto("/login");
      await page.getByLabel(uz.auth.email, { exact: true }).fill(admin.email);
      await page.getByLabel(uz.auth.password, { exact: true }).fill(admin.password);
      await page.getByRole("button", { name: uz.auth.submitLogin }).click();
      await expect(page).toHaveURL(/\/chat$/);

      await openPanel(page);
      await page.getByTestId("admin-tab-users").click();
      await expect(page).toHaveURL(/\/admin#foydalanuvchilar$/);

      const own = page.getByTestId(`admin-row-${admin.email}`);
      await expect(own).toContainText(t.roles.admin);
      await expect(own).toContainText(t.you);
      await expect(own.getByRole("button")).toHaveCount(0);
      await expect(own.getByRole("link", { name: a.title })).toHaveAttribute("href", "/account");

      const row = page.getByTestId(`admin-row-${member.email}`);
      // «Faol» is also a substring of «Faolsizlantirilgan» and of the «Faollashtirish» button: read the status cell.
      const status = row.getByRole("cell").nth(2);
      await expect(row).toContainText(t.roles.user);
      await expect(status).toHaveText(t.active);

      page.once("dialog", (d) => void d.accept());
      await rowAction(row, t.deactivate);
      await expect(status).toHaveText(t.inactive);
      await expect(row.getByRole("cell").nth(3)).toHaveText("0");
      // Deactivation ends the member's session at once and blocks a new login.
      expect((await api.get("/api/auth/me")).status()).toBe(401);
      const denied = await api.post("/api/auth/login", { data: member });
      expect(denied.status()).toBe(401);
      expect((await denied.json()).detail).toBe(BACKEND.wrongPassword);

      await rowAction(row, t.activate);
      await expect(status).toHaveText(t.active);
      expect((await api.post("/api/auth/login", { data: member })).status()).toBe(200);

      await rowAction(row, t.makeAdmin);
      await expect(row).toContainText(t.roles.admin);
      await rowAction(row, t.makeUser);
      await expect(row).toContainText(t.roles.user);
    } finally {
      await api.dispose();
      appCli(["delete-user", "--email", member.email]);
      appCli(["delete-user", "--email", admin.email]);
    }
  });

  test("foydalanuvchi qo‘shish, vaqtinchalik parol bilan kirish, parolni o‘zgartirish va tiklash", async ({
    page,
    browser,
    baseURL,
  }) => {
    const tag = randomBytes(4).toString("hex");
    const admin = { email: `e2e-admin-${tag}@example.invalid`, password: randomBytes(18).toString("base64url") };
    const memberEmail = `e2e-new-${tag}@example.invalid`;
    const ownPassword = randomBytes(18).toString("base64url");
    appCli(["create-user", "--email", admin.email, "--name", "E2E Admin", "--admin", "--password-stdin"], `${admin.password}\n`);
    const api = await request.newContext({ baseURL });
    const memberContext = await browser.newContext({ storageState: { cookies: [], origins: [] } });
    const loginStatus = async (password: string) =>
      (await api.post("/api/auth/login", { data: { email: memberEmail, password } })).status();
    try {
      await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
      await loginForm(page, admin.email, admin.password);
      await page.goto("/admin#foydalanuvchilar"); // the users tab (the panel opens on the overview)

      // 1. Create: no password typed, the server generates one and it is shown once.
      const form = page.getByTestId("admin-create");
      await expect(form).toBeHidden();
      await page.getByRole("button", { name: t.create.title }).click();
      await form.getByLabel(t.create.email, { exact: true }).fill(memberEmail);
      await form.getByLabel(t.create.fullName, { exact: true }).fill("E2E Yangi");
      // The label's text also contains the option texts, so the select is found by its name.
      await form.locator('select[name="role"]').selectOption("user");
      await form.getByRole("button", { name: t.create.submit }).click();
      await expect(page.getByTestId("admin-notice")).toHaveText(t.create.created(memberEmail));
      const temp = await readTempPassword(page, memberEmail);
      const row = page.getByTestId(`admin-row-${memberEmail}`);
      await expect(row).toContainText(t.roles.user);
      await expect(row).not.toContainText(temp);

      await page.getByTestId("temp-password").getByRole("button", { name: t.temp.copy }).click();
      await expect(page.getByTestId("temp-password").getByRole("button", { name: t.temp.copied })).toBeVisible();
      expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(temp);

      // The same email again: refused with the server's Uzbek message.
      await form.getByLabel(t.create.email, { exact: true }).fill(memberEmail);
      await form.getByRole("button", { name: t.create.submit }).click();
      await expect(page.getByTestId("admin-create-error")).toHaveText("Bu email bilan foydalanuvchi allaqachon mavjud.");

      // Closed panel: the password is gone and the list never contains it.
      await page.getByTestId("temp-password").getByRole("button", { name: t.temp.close }).click();
      await expect(page.getByTestId("temp-password")).toHaveCount(0);
      await page.reload();
      await expect(page.getByTestId(`admin-row-${memberEmail}`)).toBeVisible();
      await expect(page.getByTestId("admin-users")).not.toContainText(temp);

      // 2. The temporary password works for logging in (an API session, ended later by the password change).
      expect(await loginStatus(temp)).toBe(200);
      expect((await api.get("/api/auth/me")).status()).toBe(200);

      // 3. The new user changes the password on /account (reached from the user menu).
      const member = await memberContext.newPage();
      await loginForm(member, memberEmail, temp);
      await member.getByTestId("user-menu").click();
      await member.locator(".sidebar-user").getByRole("link", { name: uz.account.title }).click();
      await expect(member).toHaveURL(/\/account$/);
      await expect(member.getByRole("heading", { level: 1, name: a.title })).toBeVisible();
      await member.getByLabel(a.current, { exact: true }).fill(`notogri-${temp}`);
      await member.getByLabel(a.next, { exact: true }).fill(ownPassword);
      await member.getByLabel(a.repeat, { exact: true }).fill(ownPassword);
      await member.getByRole("button", { name: a.submit }).click();
      await expect(member.getByTestId("password-error")).toHaveText(WRONG_CURRENT);
      await member.getByLabel(a.current, { exact: true }).fill(temp);
      await member.getByLabel(a.next, { exact: true }).fill(ownPassword);
      await member.getByLabel(a.repeat, { exact: true }).fill(`${ownPassword}x`);
      await member.getByRole("button", { name: a.submit }).click();
      await expect(member.getByTestId("password-error")).toHaveText(a.mismatch);
      await member.getByLabel(a.repeat, { exact: true }).fill(ownPassword);
      await member.getByRole("button", { name: a.submit }).click();
      await expect(member.getByTestId("password-done")).toHaveText(a.done(1));
      // This browser stays logged in; the other session (API) ended; only the new password works.
      await member.reload();
      await expect(member.getByRole("heading", { level: 1, name: a.title })).toBeVisible();
      expect((await api.get("/api/auth/me")).status()).toBe(401);
      expect(await loginStatus(temp)).toBe(401);
      expect(await loginStatus(ownPassword)).toBe(200);

      // 4. The admin resets the password: a new temporary one, every session of the user ends.
      const dialog = acceptNextDialog(page);
      await rowAction(page.getByTestId(`admin-row-${memberEmail}`), t.resetPassword);
      expect(await dialog).toBe(t.confirmReset(memberEmail));
      await expect(page.getByTestId("admin-notice")).toHaveText(t.resetDone(memberEmail));
      const reset = await readTempPassword(page, memberEmail);
      expect(reset).not.toBe(temp);
      await expect(page.getByTestId(`admin-row-${memberEmail}`).getByRole("cell").nth(3)).toHaveText("0");
      expect((await api.get("/api/auth/me")).status()).toBe(401);
      await member.goto("/account");
      await expect(member).toHaveURL(/\/login\?next=%2Faccount/);
      expect(await loginStatus(ownPassword)).toBe(401);
      expect(await loginStatus(reset)).toBe(200);
    } finally {
      await memberContext.close();
      await api.dispose();
      try {
        appCli(["delete-user", "--email", memberEmail]);
      } catch {
        // not created (the test failed before step 1 finished)
      }
      appCli(["delete-user", "--email", admin.email]);
    }
  });
});

test.describe("profil", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("ismni o‘zgartirish: yon panelda darhol ko‘rinadi va saqlanib qoladi", async ({ page }) => {
    const tag = randomBytes(4).toString("hex");
    const member = { email: `e2e-name-${tag}@example.invalid`, password: randomBytes(18).toString("base64url") };
    appCli(["create-user", "--email", member.email, "--name", "E2E Eski", "--password-stdin"], `${member.password}\n`);
    try {
      expect((await page.request.post("/api/auth/login", { data: member })).status()).toBe(200);
      await page.goto("/account");
      await expect(page.getByRole("heading", { level: 1, name: a.title })).toBeVisible();
      await expect(page.getByTestId("profile-name")).toHaveText("E2E Eski");
      await expect(page.getByRole("main")).toContainText(member.email);
      await expect(page.getByRole("main")).toContainText(t.roles.user);

      // Cancel keeps the old name.
      await page.getByRole("button", { name: a.editName }).click();
      const form = page.getByTestId("name-form");
      await form.getByRole("textbox", { name: a.name }).fill("Boshqa ism");
      await form.getByRole("button", { name: a.cancel }).click();
      await expect(page.getByTestId("profile-name")).toHaveText("E2E Eski");

      // Saved: the outer spaces are dropped, and the sidebar shows the new name without a reload.
      await page.getByRole("button", { name: a.editName }).click();
      await form.getByRole("textbox", { name: a.name }).fill("  E2E Yangi ism  ");
      const saved = page.waitForResponse((r) => r.request().method() === "PATCH" && r.url().endsWith("/api/auth/me"));
      await form.getByRole("button", { name: a.save }).click();
      expect((await saved).status()).toBe(200);
      await expect(page.getByTestId("profile-name")).toHaveText("E2E Yangi ism");
      await expect(page.getByTestId("user-menu")).toContainText("E2E Yangi ism");
      await page.reload();
      await expect(page.getByTestId("profile-name")).toHaveText("E2E Yangi ism");
      await expect(page.getByTestId("user-menu")).toContainText("E2E Yangi ism");
    } finally {
      appCli(["delete-user", "--email", member.email]);
    }
  });
});

test.describe("boshqaruv paneli", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("umumiy ko‘rinish, vazifalar, harakatlar tarixi va tizim bo‘limlari", async ({ page }) => {
    const tag = randomBytes(4).toString("hex");
    const admin = { email: `e2e-panel-${tag}@example.invalid`, password: randomBytes(18).toString("base64url") };
    const member = `e2e-panel-member-${tag}@example.invalid`;
    appCli(["create-user", "--email", admin.email, "--name", "E2E Admin", "--admin", "--password-stdin"], `${admin.password}\n`);
    expect((await page.request.post("/api/auth/login", { data: admin })).status()).toBe(200);

    // The start page has no system section, not even for an admin: it lives in the admin panel.
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: uz.chat.emptyTitle })).toBeVisible();
    await expect(page.getByRole("heading", { name: uz.status.title })).toHaveCount(0);

    // Overview (default tab): real counts and a row per user.
    await openPanel(page);
    await expect(page.getByTestId("admin-tab-overview")).toHaveAttribute("aria-selected", "true");
    await expect(page.getByTestId("tile-users").locator(".stat-value")).toHaveText(/^\d+$/);
    await expect(page.getByTestId(`usage-row-${admin.email}`)).toBeVisible();
    await expect(page.getByTestId("admin-activity")).toBeVisible();

    // An account change shows up in the audit log.
    await page.getByTestId("admin-tab-users").click();
    await page.getByRole("button", { name: t.create.title }).click();
    const form = page.getByTestId("admin-create");
    await form.getByLabel(t.create.email).fill(member);
    await form.getByRole("button", { name: t.create.submit }).click();
    await expect(page.getByTestId("temp-password")).toBeVisible();
    await page.getByTestId("admin-tab-audit").click();
    await expect(page).toHaveURL(/\/admin#tarix$/);
    const audit = page.getByTestId("admin-audit");
    await expect(audit.getByRole("row").filter({ hasText: member }).first()).toContainText(t.audit.actions.user_created);
    await expect(audit).not.toContainText(await page.getByTestId("temp-password-value").innerText());

    // Jobs: the worker check queued from the system tab is the newest job in the list (whether or not the
    // worker has reached it yet), and the status filter keeps it.
    await page.getByTestId("admin-tab-system").click();
    await expect(page).toHaveURL(/\/admin#tizim$/);
    const system = page.locator("#panel-system");
    await expect(system.getByRole("heading", { name: uz.status.title })).toBeVisible();
    await expect(system.getByRole("heading", { name: uz.llm.title })).toBeVisible();
    const queued = page.waitForResponse((r) => r.url().endsWith("/api/system/worker-check") && r.request().method() === "POST");
    await system.getByRole("button", { name: uz.workerCheck.run }).click();
    const job = (await (await queued).json()) as { job_id: number };
    await page.getByTestId("admin-tab-jobs").click();
    await expect(page.locator("#panel-users")).toBeHidden();
    const row = page.getByTestId(`job-row-${job.job_id}`);
    await expect(row).toContainText(t.jobs.types.ping);
    const shown = (await row.getByTestId("job-status").innerText()).trim();
    const status = (Object.keys(t.jobs.statuses) as JobStatus[]).find((k) => t.jobs.statuses[k] === shown);
    expect(status).toBeDefined();
    await page.getByTestId("admin-jobs-filter").selectOption(status!);
    await expect(page.getByTestId("admin-jobs").getByTestId("job-status").first()).toHaveText(shown);
  });
});
