import { randomBytes } from "node:crypto";

import { request } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { appCli, BACKEND } from "./env";
import { expect, test } from "./fixtures";

const t = uz.admin;

test("oddiy foydalanuvchi: boshqaruv menyusi yo‘q, /admin sahifasi rad etiladi", async ({ page }) => {
  await page.goto("/chat");
  await expect(page.locator(".sidebar-user")).toBeVisible();
  await expect(page.getByRole("link", { name: uz.shell.users })).toHaveCount(0);

  await page.goto("/admin");
  await expect(page.getByTestId("admin-forbidden")).toHaveText(t.forbidden);
  await expect(page.getByTestId("admin-users")).toHaveCount(0);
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

      await page.getByRole("link", { name: uz.shell.users }).click();
      await expect(page).toHaveURL(/\/admin$/);
      await expect(page.getByRole("heading", { level: 1, name: t.title })).toBeVisible();

      const own = page.getByTestId(`admin-row-${admin.email}`);
      await expect(own).toContainText(t.roles.admin);
      await expect(own).toContainText(t.you);
      await expect(own.getByRole("button")).toHaveCount(0);

      const row = page.getByTestId(`admin-row-${member.email}`);
      // «Faol» is also a substring of «Faolsizlantirilgan» and of the «Faollashtirish» button: read the status badge.
      const status = row.getByRole("cell").nth(2).locator(".badge").first();
      await expect(row).toContainText(t.roles.user);
      await expect(status).toHaveText(t.active);

      page.once("dialog", (d) => void d.accept());
      await row.getByRole("button", { name: t.deactivate }).click();
      await expect(status).toHaveText(t.inactive);
      await expect(row.getByRole("cell").nth(3)).toHaveText("0");
      // Deactivation ends the member's session at once and blocks a new login.
      expect((await api.get("/api/auth/me")).status()).toBe(401);
      const denied = await api.post("/api/auth/login", { data: member });
      expect(denied.status()).toBe(401);
      expect((await denied.json()).detail).toBe(BACKEND.wrongPassword);

      await row.getByRole("button", { name: t.activate }).click();
      await expect(status).toHaveText(t.active);
      expect((await api.post("/api/auth/login", { data: member })).status()).toBe(200);

      await row.getByRole("button", { name: t.makeAdmin }).click();
      await expect(row).toContainText(t.roles.admin);
      await row.getByRole("button", { name: t.makeUser }).click();
      await expect(row).toContainText(t.roles.user);
    } finally {
      await api.dispose();
      appCli(["delete-user", "--email", member.email]);
      appCli(["delete-user", "--email", admin.email]);
    }
  });
});
