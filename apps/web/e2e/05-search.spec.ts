import { uz } from "../src/i18n/uz";
import { expect, test } from "./fixtures";

const t = uz.search;
const QUERY = "remittances household consumption";
// External outages are accepted (like scripts/smoke_test.py and the live-connectors CI job);
// "error" (a parsing or contract failure) is not.
const ACCEPTED = new Set(["ok", "unavailable", "rate_limited", "not_configured", "unauthorized"]);

type SourceStatus = { source: string; status: string; returned?: number };
type SearchResponse = { sources: SourceStatus[]; works: { work: { doi: string | null; provenance: { source: string } } }[] };

test("ilmiy qidiruv: haqiqiy API natijalari DOI va manba bilan (yoki manba javob bermadi holati)", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/search");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);

  await page.getByTestId("search-input").fill(QUERY);
  await page.getByLabel(t.yearFrom).fill("2015");
  await page.getByLabel(t.yearTo).fill("2022");
  await page.getByLabel(t.limit).selectOption("5");
  const searched = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/search", {
    timeout: 90_000,
  });
  await page.getByTestId("search-submit").click();
  const response = await searched;
  expect(response.status()).toBe(200);
  const result = (await response.json()) as SearchResponse;

  // Source chips show the real status of every source.
  for (const s of result.sources) {
    expect(ACCEPTED.has(s.status), `${s.source}: ${s.status}`).toBe(true);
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

  // Provenance: the first badge of every card names the source the record came from.
  const names = Object.values(t.sourceNames);
  for (const card of (await works.all()).slice(0, 5)) {
    const badge = card.locator(".badge-source");
    await expect(badge).toHaveCount(1);
    expect(names).toContain((await badge.textContent())?.trim());
  }
  // DOI links point to doi.org and carry the DOI as text.
  const withDoi = result.works.filter((w) => w.work.doi);
  expect(withDoi.length, "at least one result has a DOI").toBeGreaterThan(0);
  const doiLinks = page.getByTestId("doi");
  await expect(doiLinks).toHaveCount(withDoi.length);
  const first = doiLinks.first();
  const href = (await first.getAttribute("href")) ?? "";
  expect(href).toMatch(/^https:\/\/doi\.org\/10\./);
  await expect(first).toHaveText(`doi:${href.slice("https://doi.org/".length)}`);
});
