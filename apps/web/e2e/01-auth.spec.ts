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
  await expect(page.getByRole("heading", { level: 1, name: uz.chat.emptyTitle })).toBeVisible();

  // Who is logged in and the way out are in the user menu.
  await page.getByTestId("user-menu").click();
  const menu = page.locator(".sidebar-user");
  await expect(menu).toContainText(email);
  await expect(menu.getByRole("link", { name: uz.account.title })).toHaveAttribute("href", "/account");
  await menu.getByRole("button", { name: uz.nav.logout }).click();
  await expect(page).toHaveURL(/\/login$/);
  // The session is revoked on the server: a protected page sends the browser back to the login form, with the
  // way back (FE-5).
  await page.goto("/analysis");
  await expect(page).toHaveURL(/\/login\?next=%2Fanalysis$/);
  await expect(page.getByTestId("login-required")).toHaveText(uz.auth.loginRequired);
});

test("himoyalangan sahifa: kirmagan foydalanuvchi /login?next= ga, kirgach o‘sha sahifa (hash bilan) ochiladi", async ({
  page,
}) => {
  const { email, password } = credentials();

  // Every protected page keeps its own path as `next` (no "session expired" note: there was no session).
  for (const path of ["/chat", "/search", "/documents", "/reports", "/analysis", "/admin", "/account"]) {
    await page.goto(path);
    await expect(page).toHaveURL(new RegExp(`/login\\?next=${encodeURIComponent(path)}$`));
    await expect(page.getByTestId("login-required")).toHaveText(uz.auth.loginRequired);
    await expect(page.getByTestId("session-expired")).toHaveCount(0);
  }

  // A link to one research tool: the hash survives the login.
  await page.goto("/research#chuqur");
  await expect(page).toHaveURL(/\/login\?next=%2Fresearch%23chuqur$/);
  await page.getByLabel(uz.auth.email, { exact: true }).fill(email);
  await page.getByLabel(uz.auth.password, { exact: true }).fill(password);
  await page.getByRole("button", { name: uz.auth.submitLogin }).click();
  await expect(page).toHaveURL(/\/research#chuqur$/);
  await expect(page.getByRole("heading", { level: 1, name: uz.research.heads.deep })).toBeVisible();
});

test("kirish: tashqi yoki noto‘g‘ri `next` e’tiborsiz qoldiriladi (ochiq yo‘naltirish yo‘q)", async ({ page }) => {
  const { email, password } = credentials();
  await page.goto(`/login?next=${encodeURIComponent("//example.org/analysis")}`);
  await page.getByLabel(uz.auth.email, { exact: true }).fill(email);
  await page.getByLabel(uz.auth.password, { exact: true }).fill(password);
  await page.getByRole("button", { name: uz.auth.submitLogin }).click();
  await expect(page).toHaveURL(/\/chat$/);
  expect(new URL(page.url()).host).toBe(new URL(test.info().project.use.baseURL ?? "http://localhost:3000").host);
});
