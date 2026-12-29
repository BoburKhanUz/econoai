// IMF World Economic Outlook import block (ADR-021) against the REAL backend and the REAL IMF SDMX API
// (api.imf.org): no request interception. If the IMF cannot be reached from the stack, the test fails with a
// clear message (it never passes on a stale copy or a sample). A few polite requests: the codelists (cached 7 days
// by the backend), the availability list of UZB and one data file.
import type { Page, Response } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { openModelForm, openSource } from "./analysis";
import { expect, test } from "./fixtures";

const t = uz.analysis;
const ti = uz.imf;
/** Real GDP growth, % (the indicator the IMF guide and the demo use). */
const CODE = "NGDP_RPCH";
const COUNTRY = "UZB";
const COLUMN = `imf_${CODE}`;
const LAST_DATASET_KEY = "econoai.analysis.lastDataset";

type Listed = { id: string; title: string; rows: number; source: string };
type Details = {
  name: string;
  stale: boolean;
  request_url: string;
  countries: { iso3: string; first_year: number | null; last_year: number | null; latest_actual: number | null; projection_years: number[]; values: number }[];
};
type Detail = {
  rows: number;
  provenance: {
    source: string;
    via: string;
    is_sample: boolean;
    stale: boolean;
    include_projections: boolean;
    years: [number, number];
    request_urls: string[];
    indicator_meta: Record<string, { column: string; name: string; latest_actual: Record<string, number | null> }>;
  };
};

test.describe.configure({ timeout: 240_000 });

let created: string[] = [];

test.afterEach(async ({ page }) => {
  for (const id of created) {
    const res = await page.request.delete(`/api/datasets/${id}`);
    expect([204, 404]).toContain(res.status());
  }
  created = [];
});

const listDatasets = async (page: Page) => (await (await page.request.get("/api/datasets")).json()) as Listed[];

/** Status and body of an IMF answer, for a failure message that says what the API said (e.g. 502 ConnectError). */
async function describe(res: Response): Promise<string> {
  let body = "";
  try {
    body = (await res.text()).slice(0, 300);
  } catch {
    body = "(no body)";
  }
  return `HTTP ${res.status()} ${new URL(res.url()).pathname}: ${body}`;
}

const unreachable = (what: string, detail: string) =>
  `IMF (api.imf.org) ${what} — the stack must reach the real IMF API for this test (no sample, no stale copy). ${detail}`;

test("IMF WEO: qidiruv → NGDP_RPCH (UZB) → import; haqiqiy ma’lumot, manba, tahlilda ochiladi", async ({ page }) => {
  const before = new Set((await listDatasets(page)).map((d) => d.id));
  await page.goto("/analysis");
  const block = page.getByTestId("imf-details");
  // Closed until its tile is chosen; nothing is listed before a search.
  await expect(block).toBeHidden();
  await openSource(page, "imf");
  await expect(block).toBeVisible();
  await expect(page.getByTestId("imf-results")).toHaveCount(0);
  await expect(page.getByTestId("imf-countries")).toHaveValue(COUNTRY);
  await expect(page.getByTestId("imf-import-submit")).toBeDisabled();
  const attribution = page.getByTestId("imf-attribution");
  await expect(attribution).toContainText(ti.publisher);
  await expect(attribution.getByRole("link", { name: ti.database })).toHaveAttribute("href", "https://data.imf.org/en/datasets/IMF.RES:WEO");
  await expect(attribution.getByRole("link", { name: ti.terms })).toHaveAttribute("href", "https://www.imf.org/en/about/copyright-and-terms");

  // 1) search by code: the catalogue and the UZB availability list come from the real API (or its fresh cache)
  const searched = page.waitForResponse(
    (r) => {
      const url = new URL(r.url());
      return r.request().method() === "GET" && url.pathname === "/api/datasets/imf/indicators" && url.searchParams.get("q") === CODE;
    },
    { timeout: 120_000 },
  );
  await page.getByTestId("imf-search").fill(CODE);
  const searchRes = await searched;
  expect(searchRes.status(), unreachable("search failed", await describe(searchRes))).toBe(200);
  const search = (await searchRes.json()) as { catalog: { stale: boolean; retrieved_at: string }; availability: { stale: boolean } | null };
  expect(search.catalog.stale, unreachable("did not answer: the catalogue is a stale copy", search.catalog.retrieved_at)).toBe(false);
  expect(search.availability?.stale, unreachable("did not answer: the availability list is stale or missing", JSON.stringify(search.availability))).toBe(
    false,
  );
  await expect(page.getByTestId("imf-stale")).toHaveCount(0);
  await expect(page.getByTestId("imf-found")).toContainText("ta ko‘rsatkich topildi");
  const row = page.locator(`[data-testid="imf-result"][data-code="${CODE}"]`);
  await expect(row).toContainText(ti.available(COUNTRY));

  // 2) tick: the tag shows the UZB years read from the IMF data file (the same cache entry the import reads)
  const detailed = page.waitForResponse(
    (r) => {
      const url = new URL(r.url());
      return url.pathname === `/api/datasets/imf/indicators/${CODE}` && url.searchParams.get("countries") === COUNTRY;
    },
    { timeout: 120_000 },
  );
  await row.getByRole("checkbox").check();
  const detailsRes = await detailed;
  expect(detailsRes.status(), unreachable("data request failed", await describe(detailsRes))).toBe(200);
  const details = (await detailsRes.json()) as Details;
  expect(details.stale, unreachable("did not answer: the data file is a stale copy", details.request_url)).toBe(false);
  const uzb = details.countries.find((c) => c.iso3 === COUNTRY)!;
  expect(uzb.first_year, "IMF publishes UZB real GDP growth").not.toBeNull();
  expect(uzb.latest_actual, "IMF marks the last actual year of UZB").not.toBeNull();
  const tag = page.getByTestId("imf-picked").locator(`li[data-code="${CODE}"]`);
  await expect(tag).toContainText(details.name);
  await expect(tag).toContainText(ti.countryYears(COUNTRY, uzb.first_year, uzb.last_year, uzb.latest_actual));
  await expect(page.getByTestId("imf-import-submit")).toHaveText(ti.import(1));
  await expect(page.getByTestId("imf-projections")).not.toBeChecked();

  // 3) import: only the indicator and the country are sent (no years, projections off = server default)
  const posted = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/datasets/imf", {
    timeout: 150_000,
  });
  await page.getByTestId("imf-import-submit").click();
  const res = await posted;
  expect(res.status(), unreachable("import failed", await describe(res))).toBe(201);
  expect(JSON.parse(res.request().postData() ?? "{}")).toEqual({ indicators: [CODE], countries: [COUNTRY] });

  let fresh: Listed | undefined;
  await expect.poll(async () => (fresh = (await listDatasets(page)).find((d) => !before.has(d.id)))).toBeDefined();
  created.push(fresh!.id);
  expect(fresh!.source).toBe("imf");
  const meta = (await (await page.request.get(`/api/datasets/${fresh!.id}`)).json()) as Detail;
  const prov = meta.provenance;
  // A real API result, not a sample and not a stale copy; actual years only (up to the last actual year).
  expect(prov.is_sample).toBe(false);
  expect(prov.stale).toBe(false);
  expect(prov.via).toBe("imf_sdmx_api");
  expect(prov.include_projections).toBe(false);
  expect(prov.years).toEqual([uzb.first_year, uzb.latest_actual]);
  expect(prov.indicator_meta[CODE].column).toBe(COLUMN);
  expect(prov.indicator_meta[CODE].latest_actual[COUNTRY]).toBe(uzb.latest_actual);
  // One row per actual year with a value (projection years dropped, nothing filled in).
  const actualRows = uzb.values - uzb.projection_years.length;
  expect(fresh!.rows).toBe(actualRows);
  expect(meta.rows).toBe(actualRows);
  expect(prov.request_urls).toHaveLength(1);
  expect(new URL(prov.request_urls[0]).hostname).toBe("api.imf.org");

  // The new dataset is the current one (and remembered); the selection is cleared.
  const detail = page.getByTestId("dataset-detail");
  await expect(detail.getByRole("heading", { level: 2 })).toHaveText(fresh!.title);
  await expect(detail).toContainText(t.rows(actualRows));
  await expect(detail).toContainText(ti.sourceLabel);
  await expect(page.getByTestId("imf-imported")).toContainText(ti.imported(fresh!.title));
  await expect(page.getByTestId("dataset-chip")).toContainText(fresh!.title);
  expect(await page.evaluate((k) => localStorage.getItem(k), LAST_DATASET_KEY)).toBe(fresh!.id);

  // Provenance as shown: IMF, WEO link, terms, «via API», actual data only, no stale warning, the request URL.
  const shown = detail.getByTestId("provenance");
  await expect(shown).toHaveAttribute("data-source", "imf");
  await expect(shown).toContainText(ti.publisher);
  await expect(shown.getByRole("link", { name: ti.terms })).toHaveAttribute("href", "https://www.imf.org/en/about/copyright-and-terms");
  await expect(shown.getByTestId("provenance-stale")).toHaveCount(0);
  // The rest of the provenance is behind «Manba».
  await detail.getByTestId("dataset-source").click();
  const more = detail.getByTestId("provenance-details");
  await expect(more).toContainText(ti.viaApi);
  await expect(more.getByTestId("provenance-projections")).toHaveText(ti.projectionsExcluded);
  await more.getByText(t.requestUrls(1)).click();
  await expect(more.getByRole("link", { name: /api\.imf\.org/ })).toHaveAttribute("href", prov.request_urls[0]);
  await detail.getByTestId("dataset-table").click();
  await expect(detail.getByTestId("preview")).toContainText(COUNTRY);
  // The preview shows the first rows: the first published year.
  await expect(detail.getByTestId("preview")).toContainText(String(uzb.first_year));

  // Opens in analysis: the IMF column is the default measure; a describe run shows its meaning from the provenance.
  const name = prov.indicator_meta[CODE].name;
  await openModelForm(page);
  await page.getByTestId("tool-select").selectOption("forecast");
  await expect(page.getByTestId("value-select")).toHaveValue(COLUMN);
  await expect(page.getByTestId("value-select").locator(`option[value="${COLUMN}"]`)).toContainText(name);
  await page.getByTestId("tool-select").selectOption("describe");
  await page.locator(".tool-form .check", { hasText: `(${COLUMN})` }).getByRole("checkbox").check();
  const ran = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/analysis/runs", {
    timeout: 60_000,
  });
  await page.getByTestId("run-tool").click();
  const runRes = await ran;
  expect(runRes.status()).toBe(201);
  // The server computed on the imported rows: every actual year counted, none missing.
  const result = (await runRes.json()) as { result: { tables: { name: string; columns: string[]; rows: unknown[][] }[] } };
  const numeric = result.result.tables.find((tb) => tb.name === "numeric")!;
  const stats = numeric.rows.find((r) => r[0] === COLUMN)!;
  expect(stats[numeric.columns.indexOf("count")]).toBe(actualRows);
  expect(stats[numeric.columns.indexOf("missing")]).toBe(0);
  const run = page.getByTestId("run").first();
  await expect(run.getByTestId("column-meaning")).toContainText(COLUMN);
  await expect(run.getByTestId("column-meaning")).toContainText(name);

  // Back to choosing data: the import form is empty again and the list shows the new dataset with its source.
  await openSource(page, "imf");
  await expect(page.getByTestId("imf-picked")).toHaveCount(0);
  await expect(page.getByTestId("imf-search")).toHaveValue("");
  const item = page.getByTestId("dataset").first();
  await expect(item).toContainText(fresh!.title);
  await expect(item).toContainText(ti.sourceLabel);
});
