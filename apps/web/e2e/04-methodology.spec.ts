import { uz } from "../src/i18n/uz";
import { expect, test } from "./fixtures";

const t = uz.research.methodology;

test("metodologiya: usullar katalogi — 8 ta usul, har biri DOI havolasi bilan (LLM kerak emas)", async ({ page }) => {
  await page.goto("/research#metodologiya");
  await expect(page.getByRole("tab", { name: uz.research.tabs.methodology, exact: true })).toHaveAttribute("aria-selected", "true");
  const panel = page.getByRole("tabpanel", { name: uz.research.tabs.methodology });
  await expect(panel.getByRole("heading", { name: t.title })).toBeVisible();

  const catalog = panel.locator("details.catalog");
  await catalog.getByText(t.catalogTitle(8), { exact: true }).click();
  await expect(catalog).toHaveAttribute("open", "");
  await expect(catalog.getByText(t.catalogIntro)).toBeVisible();

  const methods = catalog.getByTestId("method");
  await expect(methods).toHaveCount(8);
  for (const method of await methods.all()) {
    await expect(method.getByRole("heading", { level: 4 })).not.toBeEmpty();
    await expect(method.getByTestId(/^method-(available|unavailable)$/)).toHaveCount(1);
    const dois = method.locator('a[href^="https://doi.org/10."]');
    expect(await dois.count(), `${await method.getByRole("heading").textContent()}: DOI links`).toBeGreaterThan(0);
    for (const a of await dois.all()) {
      const href = (await a.getAttribute("href")) ?? "";
      await expect(a).toHaveText(`doi:${href.slice("https://doi.org/".length)}`);
    }
  }
  // At least one method is computed inside EconoAI (OLS / panel).
  await expect(catalog.getByTestId("method-available").first()).toBeVisible();
});
