import { uz } from "../src/i18n/uz";
import { credentials } from "./env";
import { expect, test } from "./fixtures";

// Own browser session (logged in through the form), so ending it does not touch the stored session of other tests.
test.use({ storageState: { cookies: [], origins: [] } });

test("seans tugasa: so‘rov kirish sahifasiga yo‘naltiradi, qayta kirgach o‘sha sahifaga qaytadi", async ({ page }) => {
  const { email, password } = credentials();
  const login = async () => {
    await page.getByLabel(uz.auth.email, { exact: true }).fill(email);
    await page.getByLabel(uz.auth.password, { exact: true }).fill(password);
    await page.getByRole("button", { name: uz.auth.submitLogin }).click();
  };

  await page.goto("/login");
  await login();
  await expect(page).toHaveURL(/\/chat$/);

  await page.goto("/search");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(uz.search.title);

  // The session ends while the page stays open (here: logout from the same browser context).
  expect((await page.request.post("/api/auth/logout")).status()).toBe(204);

  // The next protected request gets 401 before any external source is queried, and the page goes to the login form.
  await page.getByTestId("search-input").fill("inflation");
  await page.getByTestId("search-submit").click();
  await expect(page).toHaveURL(/\/login\?next=%2Fsearch$/);
  await expect(page.getByTestId("session-expired")).toHaveText(uz.auth.sessionExpired);

  await login();
  await expect(page).toHaveURL(/\/search$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(uz.search.title);
});
