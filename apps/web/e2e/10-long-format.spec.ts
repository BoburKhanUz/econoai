import type { Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { openSource } from "./analysis";
import { BACKEND } from "./env";
import { expect, test } from "./fixtures";
import { xlsx } from "./xlsx";

const t = uz.analysis;

// D-03: a SIAT-style export (title row, regions as rows, years as columns) is stored in long format when the
// «Uzun formatga o‘tkazish» box is ticked. The workbook is written in the test (no binary fixture in the repository);
// its values are made up for the test and never shown outside it.
const YEARS = [2019, 2020, 2021, 2022, 2023];
const REGIONS: [string, (number | null)[]][] = [
  ["Andijon viloyati", [10.5, 11.25, 12.5, 13.75, 15]],
  ["Buxoro viloyati", [8.5, 9, null, 10.25, 11.5]],
  ["Namangan viloyati", [9.25, 9.75, 10.5, 11, 12.25]],
  ["Toshkent shahri", [50, 54.5, 61.25, 66, 72.5]],
];
const FILE = {
  name: "siat_keng_jadval_e2e.xlsx",
  mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  buffer: xlsx(
    [
      ["Hududlar bo‘yicha ko‘rsatkich (test uchun yaratilgan jadval)"],
      ["Hudud", ...YEARS],
      ...REGIONS.map(([name, values]) => [name, ...values]),
    ],
    "SIAT",
  ),
};
const TITLE = "siat_keng_jadval_e2e";

const created: string[] = [];

test.afterEach(async ({ page }) => {
  // Datasets of this test are deleted through the API (the UI delete flow is covered in 03-analysis).
  for (const id of created.splice(0)) {
    const r = await page.request.delete(`/api/datasets/${id}`);
    expect([204, 404]).toContain(r.status());
  }
});

async function upload(page: Page, longFormat: boolean, rows: number) {
  await openSource(page, "upload");
  const box = page.getByLabel(t.longFormat);
  if (longFormat) await box.check();
  else await box.uncheck();
  const uploaded = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/datasets");
  await page.getByTestId("dataset-upload").setInputFiles(FILE);
  const res = await uploaded;
  expect(res.status()).toBe(201);
  // The parameter is sent only when the box is ticked.
  expect(new URL(res.url()).searchParams.get("long_format")).toBe(longFormat ? "true" : null);
  const detail = page.getByTestId("dataset-detail");
  await expect(detail).toContainText(t.rows(rows));
  const list = (await (await page.request.get("/api/datasets")).json()) as { id: string; title: string; rows: number }[];
  const ds = list.find((d) => d.title === TITLE && d.rows === rows && !created.includes(d.id));
  expect(ds, `uploaded dataset «${TITLE}» (${rows} rows) is listed by the API`).toBeDefined();
  created.push(ds!.id);
  // The first rows and the cleaning report are behind «Jadval».
  await detail.getByTestId("dataset-table").click();
  await expect(detail.getByTestId("report")).toBeVisible();
  return detail;
}

test("uzun format: SIAT ko‘rinishidagi XLSX (yillar ustunlarda) katakcha bilan Hudud/Yil/Qiymat bo‘lib o‘qiladi", async ({ page }) => {
  await page.goto("/analysis");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);
  // The options of an upload appear with the upload step, not before.
  const box = page.getByTestId("dataset-long-format");
  await expect(box).toBeHidden();
  await openSource(page, "upload");
  await expect(box).toBeVisible();
  await expect(box).not.toBeChecked();
  await expect(box).toHaveAccessibleDescription(t.longFormatHint);

  // Without the box: the wide table as it is (one row per region, one column per year).
  const wide = await upload(page, false, REGIONS.length);
  await expect(wide).toContainText(t.cols(1 + YEARS.length));
  await expect(wide.getByTestId("report")).not.toContainText(BACKEND.longFormatReport);

  // With the box: one row per region and year; the year headers become «Yil», the cells «Qiymat».
  const long = await upload(page, true, REGIONS.length * YEARS.length);
  await expect(long).toContainText(t.cols(3));
  await expect(long.getByTestId("report")).toContainText(BACKEND.longFormatReport);
  const preview = long.getByTestId("preview");
  await expect(preview.getByRole("columnheader")).toHaveText(["Hudud", "Yil", "Qiymat"]);
  const rows = preview.locator("tbody tr");
  await expect(rows).toHaveCount(REGIONS.length * YEARS.length);
  await expect(rows.nth(0).getByRole("cell")).toHaveText(["Andijon viloyati", "2019", "10.5"]);
  await expect(rows.nth(4).getByRole("cell")).toHaveText(["Andijon viloyati", "2023", "15"]);
  // An empty source cell stays empty (values are moved, never invented).
  await expect(rows.nth(7).getByRole("cell")).toHaveText(["Buxoro viloyati", "2021", "—"]);
});
