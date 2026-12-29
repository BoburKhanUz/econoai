import path from "node:path";

import { uz } from "../src/i18n/uz";
import { openModelForm, openSource, openTables } from "./analysis";
import { expect, test } from "./fixtures";

const t = uz.analysis;
const v = uz.analysisVar;
// Real official statistics (SIAT, CC BY 4.0): Republic of Uzbekistan, 16 years. See demo/README.md.
const REPUBLIC_XLSX = path.resolve(__dirname, "../../../demo/data/respublika_2010_2025.xlsx");

let datasetId: string | null = null;

test.afterEach(async ({ page }) => {
  if (datasetId) {
    const r = await page.request.delete(`/api/datasets/${datasetId}`);
    expect([204, 404]).toContain(r.status());
    datasetId = null;
  }
});

test("VAR, impuls javoblari (grafik bilan) va Johansen: respublika qatorlari, statsmodels natijasi (LLM kerak emas)", async ({ page }) => {
  await page.goto("/analysis");
  const uploaded = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/datasets");
  await openSource(page, "upload");
  await page.getByTestId("dataset-upload").setInputFiles(REPUBLIC_XLSX);
  expect((await uploaded).status()).toBe(201);
  const detail = page.getByTestId("dataset-detail");
  await expect(detail).toContainText(t.rows(16));
  const list = (await (await page.request.get("/api/datasets")).json()) as { id: string; title: string; rows: number }[];
  const title = (await detail.getByRole("heading", { level: 2 }).textContent()) ?? "";
  const ds = list.find((d) => d.title === title && d.rows === 16);
  expect(ds, `uploaded dataset «${title}» is listed by the API`).toBeDefined();
  datasetId = ds!.id;

  // IRF on first differences of ln(GDP per capita) and ln(investment); the year is the time column.
  await openModelForm(page);
  await page.getByTestId("tool-select").selectOption("irf");
  const checks = page.getByTestId("var-checks");
  await expect(checks.getByLabel("Yil", { exact: true })).toHaveCount(0);
  const ticked = checks.getByRole("checkbox", { checked: true });
  while ((await ticked.count()) > 0) await ticked.first().uncheck();
  await checks.getByLabel("ln_Investitsiya", { exact: true }).check();
  await checks.getByLabel("ln_YHM", { exact: true }).check();
  await page.getByLabel(v.fields.differences).check();
  await page.getByLabel(v.fields.horizon).fill("6");
  await page.getByTestId("run-tool").click();
  await expect(page.getByTestId("run-error")).toHaveCount(0);
  const run = page.getByTestId("run");
  await expect(run).toHaveCount(1, { timeout: 60_000 });
  const irf = run.first();
  await expect(irf.locator(".run-title")).toContainText(t.tools.irf);
  await openTables(irf);
  await expect(irf.getByTestId("summary-series")).toHaveText("1-farq");
  await expect(irf.getByTestId("summary-ordering")).toHaveText("ln_Investitsiya → ln_YHM");
  await expect(irf.getByTestId("chart")).toBeVisible();
  const summary = irf.getByRole("table", { name: t.tableNames.irf_summary });
  await expect(summary.getByRole("columnheader", { name: t.columnNames.significant_steps })).toBeVisible();
  await expect(summary.getByRole("row")).toHaveCount(5); // header + 2 × 2 pairs
  // 4 pairs × 7 steps = 28 rows: the step table is folded, its band columns carry the level.
  const folded = irf.getByTestId("folded-irf");
  await expect(folded).toContainText(v.showRows(28));
  await folded.locator("summary").click();
  await expect(folded.getByRole("columnheader", { name: t.boundWithLevel(t.columnNames.lower, 0.95) })).toBeVisible();

  // VAR on the same differences: lag table, stability and coefficients.
  await page.getByTestId("tool-select").selectOption("var");
  await page.getByTestId("run-tool").click();
  await expect(run).toHaveCount(2, { timeout: 60_000 });
  const vr = run.last();
  await expect(vr.locator(".run-title")).toContainText(t.tools.var);
  await openTables(vr);
  for (const name of [t.tableNames.lag_selection, t.tableNames.var_coefficients, t.tableNames.var_stability]) {
    await expect(vr.getByRole("table", { name })).toBeVisible();
  }
  await expect(vr.getByTestId("summary-stability")).toHaveText(/^barqaror/);
  await expect(vr.getByTestId("chart")).toHaveCount(0);

  // Johansen needs at least 17 observations for 2 series: the 16-year series is refused in Uzbek.
  await page.getByTestId("tool-select").selectOption("cointegration");
  await page.getByTestId("run-tool").click();
  await expect(page.getByTestId("run-error")).toContainText("Johansen testi uchun qator juda qisqa");
  await expect(run).toHaveCount(2);
});
