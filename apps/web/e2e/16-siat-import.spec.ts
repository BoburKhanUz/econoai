// SIAT import block (ADR-019) against the REAL backend and the REAL SIAT portal (api.siat.stat.uz): no request
// interception. A few polite requests: the catalogue (~3 MB, cached 24 h by the backend) and the data files of the
// indicators that are ticked. Opt out with E2E_SIAT_LIVE=0 (e.g. a stack without outbound network).
import type { Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { openModelForm, openSource } from "./analysis";
import { expect, test } from "./fixtures";

const t = uz.analysis;
const LIVE = process.env.E2E_SIAT_LIVE !== "0";
const LAST_DATASET_KEY = "econoai.analysis.lastDataset";
/** «Doimiy aholi soni (jami)» — annual, 14 regions + the Republic (the indicator ADR-019 verified). */
const POPULATION = 246;
/** «Yalpi ichki (hududiy) mahsulot hajmi (choraklik)» — quarterly. */
const GRP_QUARTERLY = 1582;

type Listed = { id: string; title: string; rows: number; source: string };

test.skip(!LIVE, "E2E_SIAT_LIVE=0: SIAT portal is not reachable from this stack");
test.describe.configure({ timeout: 180_000 });

let created: string[] = [];

test.afterEach(async ({ page }) => {
  for (const id of created) {
    const res = await page.request.delete(`/api/datasets/${id}`);
    expect([204, 404]).toContain(res.status());
  }
  created = [];
});

const listDatasets = async (page: Page) => (await (await page.request.get("/api/datasets")).json()) as Listed[];

const isSearch = (q: string) => (r: { url(): string; request(): { method(): string } }) => {
  const url = new URL(r.url());
  return r.request().method() === "GET" && url.pathname === "/api/datasets/siat/indicators" && url.searchParams.get("q") === q;
};

test("SIAT: qidiruv → belgilash → yillar → import; to‘plam tanlanadi, 84 qator, SIAT belgisi va manba", async ({ page }) => {
  const before = new Set((await listDatasets(page)).map((d) => d.id));
  await page.goto("/analysis");
  const block = page.getByTestId("siat-details");
  // The main official source stands before World Bank; nothing is listed before a search.
  await openSource(page, "siat");
  await expect(block).toBeVisible();
  const boxes = await Promise.all([page.getByTestId("source-siat").boundingBox(), page.getByTestId("source-worldbank").boundingBox()]);
  expect(boxes[0]!.x).toBeLessThan(boxes[1]!.x);
  await expect(page.getByTestId("siat-results")).toHaveCount(0);
  await expect(page.getByTestId("siat-attribution").getByRole("link", { name: t.siatPortal })).toHaveAttribute("href", "https://siat.stat.uz");
  await expect(page.getByTestId("siat-attribution").getByRole("link", { name: "CC BY 4.0" })).toHaveAttribute(
    "href",
    "https://creativecommons.org/licenses/by/4.0/",
  );

  // 1) search
  const searched = page.waitForResponse(isSearch("aholi"), { timeout: 90_000 });
  await page.getByTestId("siat-search").fill("aholi");
  expect((await searched).status()).toBe(200);
  const row = page.locator(`[data-testid="siat-result"][data-id="${POPULATION}"]`);
  await expect(row).toContainText("Doimiy aholi soni (jami)");
  await expect(row.getByRole("link", { name: new RegExp(t.siatPage) })).toHaveAttribute("href", `https://siat.stat.uz/data/${POPULATION}/`);
  await expect(page.getByTestId("siat-found")).toContainText("ta ko‘rsatkich topildi");

  // 2) tick: the tag shows the indicator card (regions) read from SIAT
  await row.getByRole("checkbox").check();
  const tag = page.getByTestId("siat-picked").locator(`li[data-id="${POPULATION}"]`);
  await expect(tag).toContainText(t.siatRegionsCount(14), { timeout: 90_000 });
  await expect(page.getByTestId("siat-import-submit")).toHaveText(t.siatImport(1));

  // optional filters: collapsed, defaults in the summary; years 2015–2020
  const filters = page.getByTestId("siat-filters");
  await expect(filters).not.toHaveAttribute("open", "");
  await expect(filters.locator("summary")).toContainText(`${t.siatYearsAll} · ${t.siatRegionsDefaultShort}`);
  await filters.locator("summary").click();
  await page.getByTestId("siat-year-from").fill("2015");
  await page.getByTestId("siat-year-to").fill("2020");
  await expect(filters.locator("summary")).toContainText(t.siatYearsRange("2015", "2020"));

  // 3) import
  const posted = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/datasets/siat", {
    timeout: 120_000,
  });
  await page.getByTestId("siat-import-submit").click();
  const res = await posted;
  expect(res.status()).toBe(201);
  // Defaults are not sent: the server takes the 14 regions without the Republic row.
  expect(JSON.parse(res.request().postData() ?? "{}")).toEqual({ indicators: [POPULATION], year_from: 2015, year_to: 2020 });

  let fresh: Listed | undefined;
  await expect.poll(async () => (fresh = (await listDatasets(page)).find((d) => !before.has(d.id)))).toBeDefined();
  created.push(fresh!.id);
  expect(fresh!.source).toBe("siat");
  expect(fresh!.rows).toBe(84); // 14 regions × 6 years

  // The new dataset is the current one (and remembered, UX-1); the selection is cleared.
  const detail = page.getByTestId("dataset-detail");
  await expect(detail.getByRole("heading", { level: 2 })).toHaveText(fresh!.title);
  await expect(detail).toContainText(t.rows(84));
  await expect(detail).toContainText(t.sources.siat);
  await expect(page.getByTestId("siat-imported")).toContainText(t.siatImported(fresh!.title));
  await expect(page.getByTestId("dataset-chip")).toContainText(fresh!.title);
  expect(await page.evaluate((k) => localStorage.getItem(k), LAST_DATASET_KEY)).toBe(fresh!.id);

  // Provenance of a connector import: CC BY 4.0, SIAT link, request URL; no «declared in sheet» text.
  const prov = detail.getByTestId("provenance");
  await expect(prov).toHaveAttribute("data-source", "siat");
  await expect(prov).toHaveAttribute("data-via", "siat_api");
  await expect(prov).toContainText("Statistika agentligi");
  await expect(prov).not.toContainText("varag‘iga ko‘ra");
  await expect(prov.getByRole("link", { name: "SIAT portali" })).toHaveAttribute("href", "https://siat.stat.uz");
  await expect(prov.getByRole("link", { name: "CC BY 4.0" })).toHaveAttribute("href", "https://creativecommons.org/licenses/by/4.0/");
  // The request itself is and how the data came are behind «Manba».
  await detail.getByTestId("dataset-source").click();
  const details = detail.getByTestId("provenance-details");
  await expect(details).toContainText(t.siatViaApi);
  await details.getByText(t.requestUrls(1)).click();
  await expect(details.getByRole("link", { name: new RegExp(`sdmx_data_${POPULATION}\\.json$`) })).toHaveAttribute(
    "href",
    `https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_${POPULATION}.json`,
  );
  await detail.getByTestId("dataset-table").click();
  await expect(detail.getByTestId("preview")).toContainText("Hudud");

  // The column is `siat_246`: pickers and the run card show its meaning from the stored SIAT metadata.
  const column = `siat_${POPULATION}`;
  const meta = (await (await page.request.get(`/api/datasets/${fresh!.id}`)).json()) as {
    provenance: { indicator_meta: Record<string, { column: string; name: string }> };
  };
  const name = meta.provenance.indicator_meta[String(POPULATION)].name;
  expect(meta.provenance.indicator_meta[String(POPULATION)].column).toBe(column);
  await openModelForm(page);
  await page.getByTestId("tool-select").selectOption("forecast");
  // The year column is numeric too, but it is never the default measure.
  await expect(page.getByTestId("value-select")).toHaveValue(column);
  await expect(page.getByTestId("value-select").locator(`option[value="${column}"]`)).toContainText(`${name}`);
  await expect(page.getByTestId("value-select").locator(`option[value="${column}"]`)).toContainText(`(${column})`);
  await page.getByTestId("tool-select").selectOption("describe");
  await page.locator(".tool-form .check", { hasText: `(${column})` }).getByRole("checkbox").check();
  await page.getByTestId("run-tool").click();
  const legend = page.getByTestId("run").first().getByTestId("column-meaning");
  await expect(legend).toContainText(column);
  await expect(legend).toContainText(name);

  // Back to choosing data: the import form is empty again and the list shows the new dataset with its source.
  await openSource(page, "siat");
  await expect(page.getByTestId("siat-picked")).toHaveCount(0);
  await expect(page.getByTestId("siat-search")).toHaveValue("");
  await expect(page.getByTestId("siat-results")).toHaveCount(0);
  const item = page.getByTestId("dataset").first();
  await expect(item).toContainText(fresh!.title);
  await expect(item).toContainText(t.sources.siat);
});

test("SIAT: tez qidiruv chipi faqat haqiqiy qidiruvni boshlaydi; turli davriylik ogohlantiriladi; tanlov boshqa manbaga o‘tganda saqlanadi", async ({
  page,
}) => {
  await page.goto("/analysis");
  await openSource(page, "siat");
  const chip = t.siatSuggestions.find((s) => s.query === "aholi soni")!;
  const searched = page.waitForResponse(isSearch(chip.query), { timeout: 90_000 });
  await page.getByTestId("siat-suggestions").getByRole("button", { name: chip.label }).click();
  await expect(page.getByTestId("siat-search")).toHaveValue(chip.query);
  expect((await searched).status()).toBe(200);
  // Results come from the API answer (nothing is listed before it).
  await page.locator(`[data-testid="siat-result"][data-id="${POPULATION}"]`).getByRole("checkbox").check();

  // A number finds the indicator by id; annual + quarterly → inline warning, import disabled.
  await page.getByTestId("siat-search").fill(String(GRP_QUARTERLY));
  const quarterly = page.locator(`[data-testid="siat-result"][data-id="${GRP_QUARTERLY}"]`);
  await expect(quarterly).toBeVisible({ timeout: 90_000 });
  await quarterly.getByRole("checkbox").check();
  await expect(page.getByTestId("siat-conflict")).toContainText(t.siatFreqConflict(`${t.siatFreq.A}, ${t.siatFreq.Q}`));
  await expect(page.getByTestId("siat-import-submit")).toBeDisabled();

  // Removing the tag clears the warning.
  const quarterlyName = await quarterly.locator(".siat-name").innerText();
  await page.getByRole("button", { name: t.siatRemove(quarterlyName) }).click();
  await expect(page.getByTestId("siat-conflict")).toHaveCount(0);
  await expect(page.getByTestId("siat-import-submit")).toBeEnabled();

  // Reversed years: inline error, import disabled.
  await page.getByTestId("siat-filters").locator("summary").click();
  await page.getByTestId("siat-year-from").fill("2021");
  await page.getByTestId("siat-year-to").fill("2015");
  await expect(page.getByTestId("siat-filters")).toContainText(t.siatYearOrder);
  await expect(page.getByTestId("siat-import-submit")).toBeDisabled();

  // Another source is opened and closed again: the half-made choice is kept.
  await openSource(page, "worldbank");
  await expect(page.getByTestId("siat-details")).toBeHidden();
  await openSource(page, "siat");
  await expect(page.getByTestId("siat-search")).toHaveValue(String(GRP_QUARTERLY));
  await expect(page.getByTestId("siat-year-from")).toHaveValue("2021");
  await expect(page.getByTestId("siat-picked").locator(`li[data-id="${POPULATION}"]`)).toBeVisible();

  // The tile closes the block too.
  await page.getByTestId("source-siat").click();
  await expect(page.getByTestId("source-siat")).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByTestId("siat-details")).toBeHidden();
});
