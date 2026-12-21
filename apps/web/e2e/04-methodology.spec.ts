import { uz } from "../src/i18n/uz";
import { EXPECT_LLM } from "./env";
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

// R-1: the plan streams (SSE), so a slow CPU model is not cut by the proxy's 300 s header timeout. Structure only:
// the stream starts, progress is shown, and it ends with the result cards or an Uzbek error — quality is not judged.
test("metodologiya: reja oqim (SSE) bilan keladi va natija yoki o‘zbekcha xato bilan tugaydi (LLM)", async ({ page }) => {
  test.setTimeout(12 * 60_000);
  await page.goto("/research#metodologiya");
  const panel = page.getByRole("tabpanel", { name: uz.research.tabs.methodology });
  await panel.getByTestId("method-question").fill("Investitsiyalar hududlarda iqtisodiy o‘sishga qanday ta’sir qiladi?");
  const streamed = page.waitForResponse(
    (r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/research/methodology/stream",
  );
  await panel.getByTestId("method-run").click();
  const response = await streamed;
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toMatch(/^text\/event-stream/);
  await expect(panel.getByRole("button", { name: uz.research.stop })).toBeVisible();
  await expect(panel.getByRole("status").first()).toBeVisible();

  const result = page.getByTestId("method-result");
  const failure = panel.getByTestId("method-error");
  await expect(result.or(failure).first()).toBeVisible({ timeout: 11 * 60_000 });
  await expect(panel.getByTestId("method-run")).toBeVisible();
  if (await result.count()) {
    await expect(page.getByTestId("hypotheses").or(page.getByText(t.noHypotheses)).first()).toBeVisible();
  } else {
    const message = (await failure.textContent()) ?? "";
    // A tiny CI model may fail to produce usable JSON after the repair round: reported, not a failure.
    if (EXPECT_LLM) expect(message).toMatch(/^Model javobidan metodologiya rejasini ajratib bo‘lmadi/);
    test.info().annotations.push({ type: "warning", description: `methodology without result: ${message}` });
  }
});
