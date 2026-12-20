import path from "node:path";

import { uz } from "../src/i18n/uz";
import { acceptNextDialog, expect, test } from "./fixtures";

const t = uz.analysis;
// Real official statistics (SIAT, CC BY 4.0): 14 regions × 16 years. See demo/README.md.
const PANEL_XLSX = path.resolve(__dirname, "../../../demo/data/hududlar_panel_2010_2025.xlsx");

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

  await page.getByTestId("tool-select").selectOption("panel");
  await page.getByTestId("y-select").selectOption("ln_YHM");
  await page.getByTestId("x-checks").getByLabel("ln_Investitsiya", { exact: true }).check();
  await page.getByLabel(labelled(t.fields.entity)).selectOption("Hudud");
  await page.getByLabel(labelled(t.fields.time)).selectOption("Yil");
  await page.getByLabel(labelled(t.fields.model)).selectOption("compare");
  await page.getByTestId("run-tool").click();
  await expect(page.getByTestId("run-error")).toHaveCount(0);

  const run = page.getByTestId("run");
  await expect(run).toHaveCount(1, { timeout: 60_000 });
  await expect(run.locator(".run-title")).toContainText(t.tools.panel);
  const computed = run.getByRole("region", { name: uz.ai.computed });
  await expect(computed.locator(".computed-title")).toHaveText(uz.ai.computed);
  await expect(computed).toContainText(t.obs(224));

  // Coefficients computed by linearmodels: the FE table has a numeric coefficient for the regressor.
  const fe = computed.getByRole("table", { name: t.tableNames.coefficients_fe });
  await expect(fe.getByRole("columnheader", { name: t.columnNames.coef })).toBeVisible();
  const row = fe.getByRole("row").filter({ has: page.getByRole("cell", { name: "ln_Investitsiya", exact: true }) });
  await expect(row).toHaveCount(1);
  const coef = Number(await row.getByRole("cell").nth(1).textContent());
  expect(Number.isFinite(coef) && coef !== 0, `FE coefficient is a number: ${coef}`).toBe(true);
  await expect(computed.getByRole("table", { name: t.tableNames.coefficients_re })).toBeVisible();
  await expect(computed.getByRole("table", { name: t.tableNames.hausman })).toBeVisible();
  await expect(computed.getByTestId("summary-hausman_p")).toHaveText(/^\d/);
  // No AI interpretation was requested: nothing AI-written is on the card.
  await expect(run.getByTestId("interpretation")).toHaveCount(0);

  // Delete the dataset (and its run) through the UI.
  const item = page.getByTestId("dataset").filter({ hasText: title });
  const confirmed = acceptNextDialog(page);
  await item.getByRole("button", { name: t.delete, exact: true }).click();
  expect(await confirmed).toBe(t.confirmDelete);
  await expect(item).toHaveCount(0);
  await expect(page.getByTestId("dataset-detail")).toHaveCount(0);
  expect((await page.request.get(`/api/datasets/${ds!.id}`)).status()).toBe(404);
});
