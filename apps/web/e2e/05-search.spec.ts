import { uz } from "../src/i18n/uz";
import { expect, test } from "./fixtures";

const t = uz.search;
const QUERY = "remittances household consumption";
// External outages are accepted (like scripts/smoke_test.py and the live-connectors CI job);
// "error" (a parsing or contract failure) is not.
const ACCEPTED = new Set(["ok", "unavailable", "rate_limited", "not_configured", "unauthorized"]);

type SourceStatus = { source: string; status: string; returned?: number; stale?: boolean };
type SearchResponse = { sources: SourceStatus[]; works: { work: { doi: string | null; provenance: { source: string } } }[] };

test("ilmiy qidiruv: haqiqiy API natijalari DOI va manba bilan (yoki manba javob bermadi holati)", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/search");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);

  await page.getByTestId("search-input").fill(QUERY);
  const years = page.getByTestId("year-menu");
  await years.click();
  await page.getByLabel(t.yearFrom).fill("2015");
  await page.getByLabel(t.yearTo).fill("2022");
  await page.keyboard.press("Escape");
  await expect(years).toHaveText("2015–2022");
  await page.getByTestId("sources-menu").click();
  await page.getByLabel(t.limit).selectOption("5");
  await page.keyboard.press("Escape");
  await expect(page.getByLabel(t.limit)).toHaveCount(0);
  const searched = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/search", {
    timeout: 90_000,
  });
  await page.getByTestId("search-submit").click();
  const response = await searched;
  expect(response.status()).toBe(200);
  expect(response.request().postDataJSON()).toEqual({ text: QUERY, limit: 5, year_from: 2015, year_to: 2022 });
  const result = (await response.json()) as SearchResponse;

  // A database that failed or answered from an old copy is named without a click; one that is not set up is not a failure.
  const failed = result.sources.filter((s) => s.stale || (s.status !== "ok" && s.status !== "not_configured"));
  const problems = page.getByTestId("source-problems");
  await expect(problems).toHaveCount(failed.length ? 1 : 0);
  for (const s of failed) await expect(problems).toContainText(t.sourceNames[s.source]);

  // The line with the number of works opens to the real status of every source.
  const report = page.getByTestId("source-report");
  await report.locator("summary").click();
  for (const s of result.sources) {
    expect(ACCEPTED.has(s.status), `${s.source}: ${s.status}`).toBe(true);
    await expect(page.getByTestId(`source-${s.source}`)).toBeVisible();
    await expect(page.getByTestId(`source-${s.source}`)).toContainText(`${t.sourceNames[s.source]}: ${t.sourceStates[s.status]}`);
  }
  // Scopus is never called without an API key and an institutional subscription (ADR-006).
  expect(result.sources.find((s) => s.source === "scopus")?.status ?? "not_configured").toBe("not_configured");

  const answered = result.sources.filter((s) => s.status === "ok" && (s.returned ?? 0) > 0);
  const works = page.getByTestId("work");
  if (answered.length === 0) {
    // No source reachable from this environment: the Uzbek "did not answer" state is shown instead.
    const states = result.sources.map((s) => `${s.source}=${s.status}`).join(", ");
    expect(
      result.sources.some((s) => s.status === "unavailable" || s.status === "rate_limited"),
      `a fixed common query found nothing although the sources answered (${states})`,
    ).toBe(true);
    test.info().annotations.push({ type: "warning", description: `no academic source answered: ${states}` });
    await expect(works).toHaveCount(0);
    await expect(page.getByText(t.noResults)).toBeVisible();
    return;
  }

  await expect(page.getByText(t.found(result.works.length))).toBeVisible();
  await expect(works).toHaveCount(result.works.length);
  for (const s of answered) await expect(page.getByTestId(`source-${s.source}`)).toContainText(t.sourceStates.ok);

  // Provenance: the first database of every card names the source the record came from.
  const names = Object.values(t.sourceNames);
  for (const card of (await works.all()).slice(0, 5)) {
    const badge = card.locator(".badge-source");
    await expect(badge).toHaveCount(1);
    expect(names).toContain((await badge.textContent())?.trim());
  }
  // DOI links point to doi.org and are named after the DOI.
  const withDoi = result.works.filter((w) => w.work.doi);
  expect(withDoi.length, "at least one result has a DOI").toBeGreaterThan(0);
  const doiLinks = page.getByTestId("doi");
  await expect(doiLinks).toHaveCount(withDoi.length);
  const first = doiLinks.first();
  const href = (await first.getAttribute("href")) ?? "";
  expect(href).toMatch(/^https:\/\/doi\.org\/10\./);
  await expect(first).toHaveAccessibleName(`${t.doi}: ${href.slice("https://doi.org/".length)}`);
});

test("ilmiy qidiruv: tanlangan bazalar so‘raladi, noto‘g‘ri yil bilan qidirilmaydi, ish kutubxonaga saqlanadi", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/search");
  const input = page.getByTestId("search-input");
  let sent = 0;
  page.on("request", (r) => {
    if (r.method() === "POST" && new URL(r.url()).pathname === "/api/search") sent += 1;
  });

  // An example only fills the field; a reversed range of years is refused before anything is sent.
  await page.getByTestId("search-examples").getByRole("button").first().click();
  await expect(input).toHaveValue(t.examples[0]);
  await page.getByTestId("year-menu").click();
  await page.getByLabel(t.yearFrom).fill("2022");
  await page.getByLabel(t.yearTo).fill("2015");
  await page.keyboard.press("Escape");
  await page.getByTestId("search-submit").click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(t.yearProblems.order);
  await page.getByTestId("year-menu").click();
  await page.getByRole("button", { name: t.yearAll }).click();
  await expect(page.getByTestId("year-menu")).toHaveText(t.year);

  // Only the ticked databases are asked.
  await page.getByTestId("sources-menu").click();
  const boxes = page.getByRole("listitem").getByRole("checkbox");
  for (const box of await boxes.all()) if (await box.isEnabled()) await box.uncheck();
  await page.keyboard.press("Escape");
  await input.fill(QUERY);
  await page.getByTestId("search-submit").click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(t.sourcesNone);
  expect(sent).toBe(0);
  await page.getByTestId("sources-menu").click();
  await page.getByRole("checkbox", { name: t.sourceNames.openalex, exact: true }).check();
  await page.getByRole("checkbox", { name: t.sourceNames.crossref, exact: true }).check();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("sources-menu")).toHaveText(t.sourcesChosen(2));
  const searched = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/search", { timeout: 90_000 });
  await input.press("Enter");
  const result = (await (await searched).json()) as SearchResponse;
  expect(result.sources.map((s) => s.source).sort()).toEqual(["crossref", "openalex"]);

  if (result.works.length === 0) {
    test.info().annotations.push({ type: "warning", description: "no work was found, saving is not checked" });
    return;
  }
  const card = page.getByTestId("work").first();
  await card.getByTestId("save-work").click();
  await expect(card.getByTestId("saved")).toHaveText(t.saved);
  const library = (await (await page.request.get("/api/library")).json()) as { items: { id: string }[] };
  expect(library.items).toHaveLength(1);
  expect((await page.request.delete(`/api/library/${library.items[0].id}`)).ok()).toBe(true);
});
