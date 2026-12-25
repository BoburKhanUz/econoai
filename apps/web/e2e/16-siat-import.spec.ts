// SIAT import block (ADR-019) against the REAL backend and the REAL SIAT portal (api.siat.stat.uz): no request
// interception. A few polite requests: the catalogue (~3 MB, cached 24 h by the backend) and the data files of the
// indicators that are ticked. Opt out with E2E_SIAT_LIVE=0 (e.g. a stack without outbound network).
import type { Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { expect, test } from "./fixtures";

const t = uz.analysis;
const LIVE = process.env.E2E_SIAT_LIVE !== "0";
const LAST_DATASET_KEY = "econoai.analysis.lastDataset";
const SIAT_OPEN_KEY = "econoai.analysis.siatOpen";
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
  // The main source: open by default, above the World Bank block; nothing is listed before a search.
  await expect(block).toHaveAttribute("open", "");
  const boxes = await Promise.all([block.boundingBox(), page.getByTestId("wb-details").boundingBox()]);
  expect(boxes[0]!.y).toBeLessThan(boxes[1]!.y);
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
  await expect(page.getByTestId("siat-picked")).toHaveCount(0);
  await expect(page.getByTestId("siat-search")).toHaveValue("");
  await expect(page.getByTestId("siat-results")).toHaveCount(0);
  const item = page.locator('[data-testid="dataset"].active');
  await expect(item).toContainText(fresh!.title);
  await expect(item.locator(".badge", { hasText: t.sources.siat })).toBeVisible();
  expect(await page.evaluate((k) => localStorage.getItem(k), LAST_DATASET_KEY)).toBe(fresh!.id);

  // Provenance of a connector import: CC BY 4.0, SIAT link, request URL; no «declared in sheet» text.
  const prov = detail.getByTestId("provenance");
  await expect(prov).toHaveAttribute("data-source", "siat");
  await expect(prov).toHaveAttribute("data-via", "siat_api");
  await expect(prov).toContainText("Statistika agentligi");
  await expect(prov).toContainText(t.siatViaApi);
  await expect(prov).not.toContainText("varag‘iga ko‘ra");
  await expect(prov.getByRole("link", { name: "SIAT portali" })).toHaveAttribute("href", "https://siat.stat.uz");
  await expect(prov.getByRole("link", { name: "CC BY 4.0" })).toHaveAttribute("href", "https://creativecommons.org/licenses/by/4.0/");
  await prov.getByText(t.requestUrls(1)).click();
  await expect(prov.getByRole("link", { name: new RegExp(`sdmx_data_${POPULATION}\\.json$`) })).toHaveAttribute(
    "href",
    `https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_${POPULATION}.json`,
  );
  await expect(detail.getByTestId("preview")).toContainText("Hudud");

  // The column is `siat_246`: pickers and the run card show its meaning from the stored SIAT metadata.
  const column = `siat_${POPULATION}`;
  const meta = (await (await page.request.get(`/api/datasets/${fresh!.id}`)).json()) as {
    provenance: { indicator_meta: Record<string, { column: string; name: string }> };
  };
  const name = meta.provenance.indicator_meta[String(POPULATION)].name;
  expect(meta.provenance.indicator_meta[String(POPULATION)].column).toBe(column);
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
});

test("SIAT: tez qidiruv chipi faqat haqiqiy qidiruvni boshlaydi; turli davriylik ogohlantiriladi; blok holati eslab qolinadi", async ({
  page,
}) => {
  await page.goto("/analysis");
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

  // Closing the block is remembered in this browser; reopening too.
  await page.getByTestId("siat-details").locator("summary").first().click();
  await expect(page.getByTestId("siat-details")).not.toHaveAttribute("open", "");
  // "toggle" fires as a separate task (see below): wait until "closed" is stored, or the reload can come first
  // and the block opens again (seen once on the CPU regression stack, 2026-12-25).
  await expect.poll(() => page.evaluate((k) => localStorage.getItem(k), SIAT_OPEN_KEY)).toBe("0");
  await page.reload();
  await expect(page.getByTestId("siat-details")).not.toHaveAttribute("open", "");
  await page.getByTestId("siat-details").locator("summary").first().click();
  await expect(page.getByTestId("siat-details")).toHaveAttribute("open", "");
  // The browser fires <details> "toggle" as a separate task after `open` changes, so the remembered value is
  // written a moment after the attribute: poll instead of reading once (CI saw "0" on a single read).
  await expect.poll(() => page.evaluate((k) => localStorage.getItem(k), SIAT_OPEN_KEY)).toBe("1");
});
