import { readFileSync } from "node:fs";

import type { Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { BACKEND } from "./env";
import { expect, test } from "./fixtures";
import { zipText } from "./ooxml";

const t = uz.reports;

// Two real, published works with the metadata a search result carries (the same works scripts/smoke_test.py
// saves). With a DOI the API asks Crossref for full metadata; without network access it keeps these fields
// and says so (basis "search_result" with an enrichment note). Either way the formatting is the server's.
const WORKS = [
  {
    source_id: "e2e-reports-1",
    title: "Remittances and Household Consumption Instability in Developing Countries",
    authors: [{ name: "Jean-Louis Combes" }, { name: "Christian Ebeke" }],
    year: 2011,
    venue: "World Development",
    doi: "10.1016/j.worlddev.2010.10.006",
    type: "journal-article",
    abstract: "This paper studies whether remittances reduce household consumption instability.",
    provenance: { source: "crossref", retrieved_at: "2026-12-19T00:00:00Z" },
  },
  {
    source_id: "e2e-reports-2",
    title: "Panel Data Econometrics",
    authors: [{ name: "Donggyu Sul" }],
    year: 2019,
    doi: "10.4324/9780429423765",
    type: "book",
    abstract: "A textbook on panel data models with common factors.",
    provenance: { source: "crossref", retrieved_at: "2026-12-19T00:00:00Z" },
  },
];

type Saved = { id: string; doi: string | null; formatted: { text: string } };

let savedIds: string[] = [];

test.afterEach(async ({ page }) => {
  // Safety net: library items this test saved and did not remove in the UI.
  for (const id of savedIds) {
    const r = await page.request.delete(`/api/library/${id}`);
    expect([204, 404]).toContain(r.status());
  }
  savedIds = [];
});

/** Formatted reference text per DOI, as the API returns it in the given style. */
async function apiRefs(page: Page, style: "apa" | "gost"): Promise<Map<string, string>> {
  const r = await page.request.get(`/api/library?style=${style}`);
  expect(r.status()).toBe(200);
  const { items } = (await r.json()) as { items: Saved[] };
  return new Map(items.filter((i) => i.doi).map((i) => [i.doi!, i.formatted.text]));
}

// QA-4 (F8): the reports page without a language model — library (APA/GOST), DOI form answers,
// the DOCX builder kept across a reload, and a real .docx download. The AI review needs a model and is not run.
test("hisobot: kutubxona APA/GOST, DOI shakli, DOCX hisobot yuklab olinadi (LLM kerak emas)", async ({ page }) => {
  for (const work of WORKS) {
    const r = await page.request.post("/api/library", { data: { work }, timeout: 60_000 });
    expect([200, 201], await r.text()).toContain(r.status());
    savedIds.push(((await r.json()) as Saved).id);
  }

  const libraryLoaded = (style: string) =>
    page.waitForResponse((r) => {
      const u = new URL(r.url());
      return u.pathname === "/api/library" && r.request().method() === "GET" && u.searchParams.get("style") === style;
    });
  let loaded = libraryLoaded("apa");
  await page.goto("/reports");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);
  expect((await loaded).status()).toBe(200);

  const library = page.getByTestId("library");
  const item = (doi: string) => library.locator("li").filter({ hasText: doi });
  const ref = (doi: string) => item(doi).getByTestId("ref");

  // APA 7 by default: each saved work is shown exactly as the server formatted it.
  const style = (s: "apa" | "gost") => page.getByTestId("style").getByRole("button", { name: t.stylesShort[s] });
  await expect(style("apa")).toHaveAttribute("aria-pressed", "true");
  const apa = await apiRefs(page, "apa");
  for (const w of WORKS) await expect(ref(w.doi)).toHaveText(apa.get(w.doi)!);

  // GOST: the list is formatted again by the server, and differs from APA.
  loaded = libraryLoaded("gost");
  await style("gost").click();
  expect((await loaded).status()).toBe(200);
  const gost = await apiRefs(page, "gost");
  for (const w of WORKS) {
    expect(gost.get(w.doi), `GOST and APA differ for ${w.doi}`).not.toBe(apa.get(w.doi));
    await expect(ref(w.doi)).toHaveText(gost.get(w.doi)!);
  }

  // One reference is copied exactly as it is shown.
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await item(WORKS[0].doi).getByRole("button", { name: t.copy }).click();
  await expect(page.getByText(t.copied, { exact: true })).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(gost.get(WORKS[0].doi));

  // DOI form without any Crossref request: an invalid DOI is refused in Uzbek, a saved one is reported as such.
  const doiInput = page.getByTestId("doi-input");
  await doiInput.fill("bu doi emas");
  await page.getByRole("button", { name: t.add, exact: true }).click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(BACKEND.invalidDoi);
  await doiInput.fill(`https://doi.org/${WORKS[0].doi}`);
  await page.getByRole("button", { name: t.add, exact: true }).click();
  await expect(page.getByText(t.already, { exact: true })).toBeVisible();
  await expect(item(WORKS[0].doi)).toHaveCount(1);

  // Builder: the download needs a title and a section.
  const download = page.getByTestId("download");
  await expect(download).toBeDisabled();
  await expect(page.getByText(t.needTitle)).toBeVisible();
  const title = "E2E sinov hisoboti";
  const body = "Bu bo‘lim brauzer testida yozildi (sinov matni).";
  await page.getByTestId("report-title").fill(title);
  await page.getByRole("button", { name: t.addSection }).click();
  await page.getByRole("button", { name: t.addText }).click();
  const section = page.getByTestId("sections").locator("li");
  await expect(section).toHaveCount(1);
  await section.getByRole("textbox", { name: t.heading }).fill("Kirish");
  await section.getByRole("textbox", { name: t.body }).fill(body);
  for (const w of WORKS) await item(w.doi).getByRole("checkbox").check();
  await expect(page.getByTestId("report-references")).toHaveText(t.references(WORKS.length, t.styles.gost));
  await expect(download).toHaveText(t.download);
  // The review is offered for the ticked works (it needs a language model and is not run here).
  await expect(page.getByTestId("review-open")).toHaveText(t.reviewOpen(WORKS.length));

  // The builder is kept in the browser: a reload restores the title, the section, the style and the choice.
  loaded = libraryLoaded("gost");
  await page.reload();
  expect((await loaded).status()).toBe(200);
  await expect(page.getByTestId("report-title")).toHaveValue(title);
  await section.getByRole("button", { name: "Kirish" }).click(); // sections are folded after a reload
  await expect(section.getByRole("textbox", { name: t.body })).toHaveValue(body);
  await expect(style("gost")).toHaveAttribute("aria-pressed", "true");
  for (const w of WORKS) await expect(item(w.doi).getByRole("checkbox")).toBeChecked();

  // A real .docx from the server (python-docx), downloaded by the browser.
  const docxResponse = page.waitForResponse((r) => new URL(r.url()).pathname === "/api/reports/docx");
  const downloaded = page.waitForEvent("download");
  await download.click();
  expect((await docxResponse).status()).toBe(200);
  const file = await downloaded;
  expect(file.suggestedFilename()).toMatch(/^E2E_sinov_hisoboti_\d{4}-\d{2}-\d{2}\.docx$/);
  const bytes = readFileSync((await file.path())!);
  expect(bytes.length).toBeGreaterThan(0);
  expect(bytes.subarray(0, 2).toString("latin1"), "a zip (OOXML) package").toBe("PK");
  const xml = zipText(bytes, "word/document.xml");
  expect(xml, "word/document.xml in the package").not.toBeNull();
  for (const text of [title, body, BACKEND.reportReferences, ...WORKS.map((w) => w.doi)]) {
    expect(xml, `DOCX contains «${text}»`).toContain(text);
  }
  await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);

  // Removing a work from the library in the UI deletes it on the server.
  const removed = WORKS[1].doi;
  await item(removed).getByRole("button", { name: t.remove, exact: true }).click();
  await expect(item(removed)).toHaveCount(0);
  expect((await apiRefs(page, "apa")).has(removed)).toBe(false);
  await expect(item(WORKS[0].doi)).toHaveCount(1);
});
