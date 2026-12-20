import { uz } from "../src/i18n/uz";
import { BACKEND, credentials } from "./env";
import { expect, test } from "./fixtures";

// Fresh browser without the stored session: the login form itself is under test.
test.use({ storageState: { cookies: [], origins: [] } });

test("kirish: noto‘g‘ri parol o‘zbekcha xato, to‘g‘ri parol bilan kirish va chiqish", async ({ page }) => {
  const { email, password } = credentials();
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: uz.auth.loginTitle })).toBeVisible();

  await page.getByLabel(uz.auth.email, { exact: true }).fill(email);
  await page.getByLabel(uz.auth.password, { exact: true }).fill(`noto-gri-${password}`);
  await page.getByRole("button", { name: uz.auth.submitLogin }).click();
  // Scoped to the page content: Next.js also renders an empty route-announcer alert.
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(BACKEND.wrongPassword);
  await expect(page).toHaveURL(/\/login$/);

  await page.getByLabel(uz.auth.password, { exact: true }).fill(password);
  await page.getByRole("button", { name: uz.auth.submitLogin }).click();
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByRole("heading", { level: 1, name: uz.chat.newChat })).toBeVisible();
  await expect(page.locator(".sidebar-user")).toContainText(email);

  await page.getByRole("button", { name: uz.nav.logout }).click();
  await expect(page).toHaveURL(/\/login$/);
  // The session is revoked on the server: a protected page sends the browser back to the login form.
  await page.goto("/analysis");
  await expect(page).toHaveURL(/\/login$/);
});
