import path from "node:path";

import { uz } from "../src/i18n/uz";
import { datasetAction, openModelForm, openSource, openTables } from "./analysis";
import { acceptNextDialog, expect, test } from "./fixtures";

const t = uz.analysis;
// Real official statistics (SIAT, CC BY 4.0): 14 regions × 16 years. See demo/README.md.
const PANEL_XLSX = path.resolve(__dirname, "../../../demo/data/hududlar_panel_2010_2025.xlsx");
const REPUBLIC_XLSX = path.resolve(__dirname, "../../../demo/data/respublika_2010_2025.xlsx");

/** A <select> inside a <label> is named "label + selected option", so match the label text at the start. */
const labelled = (text: string) => new RegExp(`^${text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`);

let datasetId: string | null = null;

test.afterEach(async ({ page }) => {
  // Safety net if the test failed before deleting the dataset in the UI (runs are deleted with it).
  if (datasetId) {
    const r = await page.request.delete(`/api/datasets/${datasetId}`);
    expect([204, 404]).toContain(r.status());
    datasetId = null;
  }
});

test("panel regressiya: XLSX yuklash, FE/RE hisoblash, «Hisoblangan natija» kartasi (LLM kerak emas)", async ({ page }) => {
  await page.goto("/analysis");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);

  const uploaded = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/datasets");
  await openSource(page, "upload");
  await page.getByTestId("dataset-upload").setInputFiles(PANEL_XLSX);
  expect((await uploaded).status()).toBe(201);
  const detail = page.getByTestId("dataset-detail");
  await expect(detail).toContainText(t.rows(224));
  // The upload response body is not kept by the browser (large raw request), so the id comes from the list.
  const list = (await (await page.request.get("/api/datasets")).json()) as { id: string; title: string; rows: number }[];
  const title = (await detail.getByRole("heading", { level: 2 }).textContent()) ?? "";
  const ds = list.find((d) => d.title === title && d.rows === 224);
  expect(ds, `uploaded dataset «${title}» is listed by the API`).toBeDefined();
  datasetId = ds!.id;

  await openModelForm(page);
  await page.getByTestId("tool-select").selectOption("panel");
  await page.getByTestId("y-select").selectOption("ln_YHM");
  await page.getByTestId("x-checks").getByLabel("ln_Investitsiya", { exact: true }).check();
  await page.getByLabel(labelled(t.fields.entity)).selectOption("Hudud");
  await page.getByLabel(labelled(t.fields.time)).selectOption("Yil");
  await page.getByRole("combobox", { name: labelled(t.fields.model) }).selectOption("compare");
  await page.getByTestId("run-tool").click();
  await expect(page.getByTestId("run-error")).toHaveCount(0);

  const run = page.getByTestId("run");
  await expect(run).toHaveCount(1, { timeout: 60_000 });
  await expect(run.locator(".run-title")).toContainText(t.tools.panel);
  const computed = run.getByRole("region", { name: uz.ai.computed });
  await expect(computed.locator(".computed-title")).toHaveText(uz.ai.computed);
  await expect(computed).toContainText(t.obs(224));
  // Every computed table opens with one click.
  await openTables(run);

  // Coefficients computed by linearmodels: the FE table has a numeric coefficient for the regressor.
  const fe = run.getByRole("table", { name: t.tableNames.coefficients_fe });
  await expect(fe.getByRole("columnheader", { name: t.columnNames.coef })).toBeVisible();
  const row = fe.getByRole("row").filter({ has: page.getByRole("cell", { name: "ln_Investitsiya", exact: true }) });
  await expect(row).toHaveCount(1);
  const coef = Number(await row.getByRole("cell").nth(1).textContent());
  expect(Number.isFinite(coef) && coef !== 0, `FE coefficient is a number: ${coef}`).toBe(true);
  await expect(run.getByRole("table", { name: t.tableNames.coefficients_re })).toBeVisible();
  await expect(run.getByRole("table", { name: t.tableNames.hausman })).toBeVisible();
  await expect(run.getByTestId("summary-hausman_p")).toHaveText(/^\d/);
  // No AI interpretation was requested: nothing AI-written is on the card.
  await expect(run.getByTestId("interpretation")).toHaveCount(0);

  // Delete the dataset (and its run) through the UI: from the list, where every dataset has its own actions.
  await page.getByTestId("dataset-change").click();
  const item = page.getByTestId("dataset").filter({ hasText: title });
  const confirmed = acceptNextDialog(page);
  await datasetAction(item, t.delete);
  expect(await confirmed).toBe(t.confirmDelete);
  await expect(item).toHaveCount(0);
  await expect(page.getByTestId("dataset-detail")).toHaveCount(0);
  expect((await page.request.get(`/api/datasets/${ds!.id}`)).status()).toBe(404);
});

test("statsionarlik (ADF) va Granger testlari: respublika qatorlari, statsmodels natijasi (LLM kerak emas)", async ({ page }) => {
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

  // ADF: the year column is offered as time (pre-selected) and not as a series to test.
  await openModelForm(page);
  await page.getByTestId("tool-select").selectOption("unit_root");
  await expect(page.getByLabel(labelled(t.fields.timeOptional))).toHaveValue("Yil");
  const checks = page.getByTestId("adf-checks");
  await expect(checks.getByLabel("Yil", { exact: true })).toHaveCount(0);
  await checks.getByLabel("ln_YHM", { exact: true }).check();
  await page.getByTestId("run-tool").click();
  await expect(page.getByTestId("run-error")).toHaveCount(0);
  const run = page.getByTestId("run");
  await expect(run).toHaveCount(1, { timeout: 60_000 });
  await expect(run.first().locator(".run-title")).toContainText(t.tools.unit_root);
  await openTables(run.first());
  const adf = run.first().getByRole("table", { name: t.tableNames.adf });
  await expect(adf.getByRole("columnheader", { name: t.columnNames.crit_5 })).toBeVisible();
  await expect(adf.getByRole("row")).toHaveCount(3); // header + level + first difference
  // ln(GDP per capita) 2010–2025: unit root not rejected in levels, rejected in differences → I(1).
  const order = run.first().getByRole("table", { name: t.tableNames.integration_order });
  await expect(order.getByRole("row").filter({ hasText: "ln_YHM" })).toContainText("I(1)");

  // Granger in first differences, both directions.
  await page.getByTestId("tool-select").selectOption("granger");
  await page.getByTestId("granger-y").selectOption("ln_YHM");
  await page.getByTestId("granger-x").selectOption("ln_Investitsiya");
  await page.getByLabel(labelled(t.fields.grangerLag)).fill("1");
  await page.getByLabel(t.fields.grangerDifferences).check();
  await page.getByTestId("run-tool").click();
  await expect(run).toHaveCount(2, { timeout: 60_000 });
  // The newest result is the last one, as in the chat.
  const g = run.last();
  await expect(g.locator(".run-title")).toContainText(t.tools.granger);
  await openTables(g);
  for (const name of [t.tableNames.granger, t.tableNames.granger_reverse, t.tableNames.stationarity]) {
    await expect(g.getByRole("table", { name })).toBeVisible();
  }
  const f = Number(await g.getByRole("table", { name: t.tableNames.granger }).getByRole("row").nth(1).getByRole("cell").nth(1).textContent());
  expect(Number.isFinite(f) && f >= 0, `Granger F is a number: ${f}`).toBe(true);
  await expect(g.getByTestId("summary-series")).toHaveText("1-farq");
});
