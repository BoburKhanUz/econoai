import path from "node:path";

import { uz } from "../src/i18n/uz";
import { expect, test } from "./fixtures";

const h = uz.home;
const t = uz.analysis;

test.describe("bosh sahifa: tizim holati", () => {
  test.describe("kirmagan foydalanuvchi", () => {
    test.use({ storageState: { cookies: [], origins: [] } });

    test("o‘ng ustun bo‘sh emas: LLM/worker o‘rniga kirish taklifi", async ({ page }) => {
      await page.goto("/");
      const hint = page.getByTestId("system-login-hint");
      await expect(hint).toBeVisible();
      await expect(hint).toContainText(h.systemMoreText);
      await expect(page.getByText(h.systemIntroAnon)).toBeVisible();
      // QA-1: these panels call endpoints that need a session, so they are not rendered at all.
      await expect(page.getByTestId("worker-check-result")).toHaveCount(0);
      await hint.getByRole("link", { name: h.ctaLogin }).click();
      await expect(page).toHaveURL(/\/login$/);
    });
  });

  test("kirgan foydalanuvchi: kirish taklifi yo‘q, to‘liq matn", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText(h.systemIntro)).toBeVisible();
    await expect(page.getByTestId("system-login-hint")).toHaveCount(0);
  });
});

// R-5: the repository's SIAT demo workbook (real SIAT data, CC BY 4.0) declares its source in a «Manba» sheet;
// the dataset view shows the source, the licence link and the sheet it was read from.
const DEMO_XLSX = path.join(__dirname, "../../../demo/data/respublika_2010_2025.xlsx");

test("SIAT demo fayli: manba, litsenziya havolasi va «Manba» varag‘i ko‘rsatiladi", async ({ page }) => {
  await page.goto("/analysis");
  const uploaded = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/datasets");
  await page.getByTestId("dataset-upload").setInputFiles(DEMO_XLSX);
  const res = await uploaded;
  expect(res.status()).toBe(201);
  const id = ((await res.json()) as { id: string }).id;
  try {
    const prov = page.getByTestId("dataset-detail").getByTestId("provenance");
    await expect(prov).toHaveAttribute("data-source", "siat");
    await expect(prov).toContainText("Statistika agentligi");
    await expect(prov).toContainText(t.siatDeclaredIn("Manba"));
    await expect(prov.getByRole("link", { name: "SIAT portali" })).toHaveAttribute("href", "https://siat.stat.uz");
    await expect(prov.getByRole("link", { name: "CC BY 4.0" })).toHaveAttribute(
      "href",
      "https://creativecommons.org/licenses/by/4.0/",
    );
  } finally {
    const r = await page.request.delete(`/api/datasets/${id}`);
    expect([204, 404]).toContain(r.status());
  }
});
