// UX-1 «kam harakat — maksimal natija»: remembered dataset, run card scroll, «Hisobotga qo'shish», example chips,
// Ctrl+Enter and the topic → methodology hand-over. No test here waits for the local model:
// - Ctrl+Enter tests only check that the submit request STARTS; `route.abort()` stops it before the server, so no
//   LLM work is started and no response (real or fake) is shown as a result.
// - The topic → methodology test needs a finished topic proposal, which only the LLM writes. Its SSE response is
//   a test fixture (`route.fulfill`, marked «NAMUNA»), confined to this file — it is never part of the app.
import { readFileSync } from "node:fs";
import path from "node:path";

import type { Page, Request } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { datasetAction, openModelForm, openSource } from "./analysis";
import { appCli } from "./env";
import { expect, test } from "./fixtures";

const t = uz.analysis;
const r = uz.research;
const PANEL_XLSX = path.resolve(__dirname, "../../../demo/data/hududlar_panel_2010_2025.xlsx");
const REPUBLIC_XLSX = path.resolve(__dirname, "../../../demo/data/respublika_2010_2025.xlsx");
const LAST_DATASET_KEY = "econoai.analysis.lastDataset";
const REPORT_KEY = "econoai.report.v1";

type Listed = { id: string; title: string; rows: number };

let created: string[] = [];

test.afterEach(async ({ page }) => {
  // Datasets made by a test are deleted with their runs (also when the test failed half-way).
  for (const id of created) {
    const res = await page.request.delete(`/api/datasets/${id}`);
    expect([204, 404]).toContain(res.status());
  }
  created = [];
});

const listDatasets = async (page: Page) => (await (await page.request.get("/api/datasets")).json()) as Listed[];

/** Uploads through the UI; the new id comes from the API list (the browser does not keep the upload response). */
async function uploadInUi(page: Page, file: string): Promise<Listed> {
  const before = new Set((await listDatasets(page)).map((d) => d.id));
  const uploaded = page.waitForResponse((res) => res.request().method() === "POST" && new URL(res.url()).pathname === "/api/datasets");
  await openSource(page, "upload");
  await page.getByTestId("dataset-upload").setInputFiles(file);
  expect((await uploaded).status()).toBe(201);
  let fresh: Listed | undefined;
  await expect.poll(async () => (fresh = (await listDatasets(page)).find((d) => !before.has(d.id)))).toBeDefined();
  created.push(fresh!.id);
  await expect(page.getByTestId("dataset-detail").getByRole("heading", { level: 2 })).toHaveText(fresh!.title);
  return fresh!;
}

/** Uploads through the API (no UI needed) and returns the dataset id. */
async function uploadViaApi(page: Page, file: string): Promise<string> {
  const res = await page.request.post(`/api/datasets?filename=${encodeURIComponent(path.basename(file))}&confidential=false`, {
    data: readFileSync(file),
    headers: { "content-type": "application/octet-stream" },
  });
  expect(res.status()).toBe(201);
  const id = ((await res.json()) as { id: string }).id;
  created.push(id);
  return id;
}

/** Starts watching for a POST to `pathname` and aborts it before it reaches the server (no LLM work). */
async function abortPost(page: Page, pathname: string): Promise<() => Promise<Request>> {
  await page.route(
    (url) => url.pathname === pathname,
    (route) => (route.request().method() === "POST" ? route.abort() : route.fallback()),
  );
  const seen = page.waitForRequest((req) => req.method() === "POST" && new URL(req.url()).pathname === pathname, { timeout: 10_000 });
  return () => seen;
}

/** Records POSTs to `pathname`, to assert that a chip click or plain Enter sent nothing. */
function countPosts(page: Page, pathname: string): () => number {
  let n = 0;
  page.on("request", (req) => {
    if (req.method() === "POST" && new URL(req.url()).pathname === pathname) n += 1;
  });
  return () => n;
}

test("tahlil: oxirgi ochilgan to‘plam qayta ochiladi, ma’lumot manbalari bittadan ochiladi", async ({ page }) => {
  await page.goto("/analysis");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);
  // The four sources are there from the start, also for a user without data; one opens at a time.
  await openSource(page, "worldbank");
  await expect(page.getByTestId("wb-details")).toBeVisible();
  await openSource(page, "siat");
  await expect(page.getByTestId("siat-details")).toBeVisible();
  await expect(page.getByTestId("wb-details")).toBeHidden();
  const panel = await uploadInUi(page, PANEL_XLSX);
  const republic = await uploadInUi(page, REPUBLIC_XLSX);
  expect(await page.evaluate((k) => localStorage.getItem(k), LAST_DATASET_KEY)).toBe(republic.id);

  // Reload: the last opened dataset is open again without any click; no import block is in the way.
  await page.reload();
  await expect(page.getByTestId("dataset-detail").getByRole("heading", { level: 2 })).toHaveText(republic.title);
  await expect(page.getByTestId("wb-details")).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(`/analysis(\\?dataset=${republic.id})?$`));

  // Open the other one, reload: it is remembered instead.
  await page.getByTestId("dataset-change").click();
  await page.getByTestId("dataset").filter({ hasText: panel.title }).first().getByTestId("dataset-open").click();
  await expect(page.getByTestId("dataset-detail").getByRole("heading", { level: 2 })).toHaveText(panel.title);
  await page.reload();
  await expect(page.getByTestId("dataset-detail").getByRole("heading", { level: 2 })).toHaveText(panel.title);

  // A ?dataset= link wins over the remembered dataset.
  await page.goto(`/analysis?dataset=${republic.id}`);
  await expect(page.getByTestId("dataset-detail").getByRole("heading", { level: 2 })).toHaveText(republic.title);

  // Deleting the remembered dataset clears the key.
  page.once("dialog", (d) => void d.accept());
  await datasetAction(page.getByTestId("dataset-detail"), t.delete);
  await expect(page.getByTestId("dataset-detail")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(t.title);
  expect((await listDatasets(page)).map((d) => d.id)).not.toContain(republic.id);
  expect(await page.evaluate((k) => localStorage.getItem(k), LAST_DATASET_KEY)).toBeNull();
});

test("tahlil: yangi natija kartasi ko‘rinadi, «Hisobotga qo‘shish» → /reports (takrorlanmaydi)", async ({ page }) => {
  await page.goto("/analysis");
  const ds = await uploadInUi(page, REPUBLIC_XLSX);

  // Start from the top of the page; Playwright scrolls the run button only just into view.
  await page.evaluate(() => window.scrollTo(0, 0));
  await openModelForm(page);
  await page.getByTestId("tool-select").selectOption("describe");
  await page.getByTestId("run-tool").click();
  const run = page.getByTestId("run").first();
  await expect(run).toBeVisible({ timeout: 60_000 });
  // The new card was scrolled to the top of the viewport (its CSS scroll-margin-top is at most 80px), not left below
  // the data or behind the field.
  await expect
    .poll(async () => run.evaluate((el) => Math.round(el.getBoundingClientRect().top)), { timeout: 5_000 })
    .toBeLessThanOrEqual(81);
  await expect(run).toBeInViewport();

  const runs = (await (await page.request.get(`/api/analysis/runs?dataset_id=${ds.id}`)).json()) as { id: number }[];
  expect(runs).toHaveLength(1);
  const runId = runs[0].id;

  await run.getByTestId("add-to-report").click();
  await expect(run.getByTestId("report-added")).toContainText(t.addedToReport);
  await expect(run.getByTestId("add-to-report")).toHaveCount(0);
  // After a reload the card knows the run is already in the report (no second copy can be added).
  await page.reload();
  const again = page.getByTestId("run").first();
  await expect(again.getByTestId("report-added")).toContainText(t.alreadyInReport);
  await expect(again.getByTestId("add-to-report")).toHaveCount(0);

  await again.getByTestId("report-link").click();
  await expect(page).toHaveURL(/\/reports$/);
  const sections = page.getByTestId("sections").locator("li");
  await expect(sections).toHaveCount(1);
  await expect(sections.first().locator(".badge")).toHaveText(uz.reports.kind.run);
  await expect(sections.first()).toContainText(`#${runId}`);
  const stored = await page.evaluate((k) => JSON.parse(localStorage.getItem(k) ?? "null"), REPORT_KEY);
  expect(stored.sections.filter((s: { kind: string; run_id: number }) => s.kind === "run" && s.run_id === runId)).toHaveLength(1);
});

test("tahlil: namuna savollar maydonni to‘ldiradi (yubormaydi), Shift+Enter — yangi qator, Enter — yuboradi", async ({ page }) => {
  await page.goto("/analysis");
  await uploadInUi(page, REPUBLIC_XLSX);
  const posts = countPosts(page, "/api/analysis/ask");
  const chips = page.getByTestId("analysis-examples").getByRole("button");
  await expect(chips).toHaveCount(3);
  const first = (await chips.first().textContent()) ?? "";
  await chips.first().click();
  const input = page.getByTestId("analysis-ask-input");
  await expect(input).toHaveValue(first);
  await expect(input).toBeFocused();

  await input.press("End");
  await input.press("Shift+Enter");
  await expect(input).toHaveValue(`${first}\n`);
  expect(posts()).toBe(0);

  // Enter sends, as in the chat; the question moves above the field as a bubble.
  const sent = await abortPost(page, "/api/analysis/ask");
  await input.press("Enter");
  const req = await sent();
  expect(req.postDataJSON()).toMatchObject({ question: first });
  const state = page.getByTestId("ask-state");
  await expect(state.locator(".asked")).toHaveText(first);
  await expect(input).toHaveValue("");

  // «Qayta urinish» sends the same question again, unchanged.
  const again = await abortPost(page, "/api/analysis/ask");
  await state.getByRole("button", { name: uz.stream.retry }).click();
  expect((await again()).postDataJSON()).toMatchObject({ question: first });

  // Ctrl+Enter still sends too.
  const third = await abortPost(page, "/api/analysis/ask");
  await input.fill("Ikkinchi savol");
  await input.press("Control+Enter");
  expect((await third()).postDataJSON()).toMatchObject({ question: "Ikkinchi savol" });
});

test("tahlil: ma’lumotsiz yozilgan savol to‘plam tanlangach o‘zi yuboriladi", async ({ page }) => {
  await page.goto("/analysis");
  const field = page.getByTestId("analysis-ask-input");
  await expect(field).toBeVisible();
  if (await page.getByTestId("tool-restart").isVisible()) await page.getByTestId("tool-restart").click();
  const sent = await abortPost(page, "/api/analysis/ask");
  const posts = countPosts(page, "/api/analysis/ask");
  await field.fill("Investitsiya o‘sdimi?");
  await field.press("Enter");
  await expect(page.getByTestId("pending-note")).toHaveText(t.pendingAsk);
  expect(posts()).toBe(0);
  const ds = await uploadInUi(page, REPUBLIC_XLSX);
  expect((await sent()).postDataJSON()).toEqual({ dataset_id: ds.id, question: "Investitsiya o‘sdimi?" });
});

test("tadqiqot: namunalar va Ctrl+Enter (mavzu, metodologiya, chuqur tadqiqot)", async ({ page }) => {
  const cases = [
    { hash: "mavzu", chips: "topic-examples", input: "topic-area", examples: r.topics.examples, post: "/api/research/topics" },
    { hash: "metodologiya", chips: "method-examples", input: "method-question", examples: r.methodology.examples, post: "/api/research/methodology/stream" },
    { hash: "chuqur", chips: "deep-examples", input: "deep-question", examples: r.deep.examples, post: "/api/research/deep" },
  ];
  for (const c of cases) {
    await page.goto(`/research#${c.hash}`);
    const posts = countPosts(page, c.post);
    const chips = page.getByTestId(c.chips).getByRole("button");
    await expect(chips).toHaveCount(c.examples.length);
    await chips.nth(1).click();
    const input = page.getByTestId(c.input);
    await expect(input).toHaveValue(c.examples[1]);
    await expect(input).toBeFocused();
    expect(posts(), `${c.hash}: a chip click sends nothing`).toBe(0);

    const sent = await abortPost(page, c.post);
    await input.press("Control+Enter");
    const req = await sent();
    expect(JSON.stringify(req.postDataJSON())).toContain(c.examples[1]);
    await page.unrouteAll({ behavior: "ignoreErrors" });
  }
});

test("tavsiyalar: eng yangi tahlil natijasi oldindan tanlanadi; Ctrl+Enter yuboradi", async ({ page }) => {
  const id = await uploadViaApi(page, REPUBLIC_XLSX);
  const make = async () => {
    const res = await page.request.post("/api/analysis/runs", { data: { dataset_id: id, tool: "describe", params: {} } });
    expect(res.status()).toBeLessThan(300);
    return ((await res.json()) as { id: number }).id;
  };
  await make();
  const newest = await make();

  await page.goto("/research#tavsiyalar");
  await expect(page.getByTestId("rec-run")).toHaveValue(String(newest));
  const sent = await abortPost(page, "/api/research/recommendations");
  await page.getByTestId("rec-question").fill("Investitsiyani qanday oshirish mumkin?");
  await page.getByTestId("rec-question").press("Control+Enter");
  const req = await sent();
  expect(req.postDataJSON()).toMatchObject({ run_id: newest });
});

test("mavzu → metodologiya: taklif qilingan mavzu bir bosishda savol maydoniga o‘tadi (SSE — test namunasi)", async ({ page }) => {
  // NAMUNA (test fixture, not a real result): a finished topic proposal in the shape research/topics.py streams.
  const titles = ["Namuna mavzu: kichik biznes krediti va bandlik", "Namuna mavzu: raqamli to‘lovlar va iste’mol"];
  const text = `## Dolzarb muammolar\nNamuna matn.\n\n## 1. ${titles[0]}\nNamuna xatboshi.\n\n## 2. **${titles[1]}**\nNamuna xatboshi.`;
  const done = {
    text,
    check: {
      sources: 0,
      cited: [],
      uncited_sources: [],
      invalid_markers: [],
      paragraphs_without_citation: [],
      numbers: { checked: 0, verified: [], unverified: [] },
      no_citations: true,
      ok: false,
    },
    llm: { provider: null, model: null, locality: null },
    latency_ms: 1,
    first_check: null,
    rewrites: 0,
    rewrite_kept: null,
    rewrite_error: null,
  };
  await page.route(
    (url) => url.pathname === "/api/research/topics",
    (route) =>
      route.fulfill({ status: 200, contentType: "text/event-stream", body: `event: done\ndata: ${JSON.stringify(done)}\n\n` }),
  );

  await page.goto("/research#mavzu");
  await page.getByTestId("topic-area").fill("Namuna yo‘nalish");
  await page.getByTestId("topic-run").click();
  const next = page.getByTestId("topic-next");
  await expect(next.getByTestId("topic-to-methodology")).toHaveCount(2);
  await next.getByRole("button", { name: r.topics.toMethodologyLabel(titles[1]) }).click();

  await expect(page).toHaveURL(/#metodologiya$/);
  await expect(page.getByRole("heading", { level: 1, name: r.heads.methodology, exact: true })).toBeVisible();
  const question = page.getByTestId("method-question");
  await expect(question).toHaveValue(titles[1]);
  await expect(question).toBeFocused();
  await expect(page.getByTestId("method-run")).toBeEnabled();

  // «Back» returns to the proposal: the other tool kept its state.
  await page.goBack();
  await expect(page).toHaveURL(/#mavzu$/);
  await expect(page.getByTestId("topic-to-methodology")).toHaveCount(2);
});

test("mavzu: «To‘xtatish» javobni to‘xtatadi, matnni maydonga qaytaradi va qayta yubormaydi", async ({ page }) => {
  // The request is held in the browser and never reaches the server, so no LLM work is started.
  await page.route(
    (url) => url.pathname === "/api/research/topics",
    () => undefined,
  );
  const posts = countPosts(page, "/api/research/topics");
  await page.goto("/research#mavzu");
  await page.getByTestId("topic-area").fill("Namuna yo‘nalish");
  await page.getByTestId("topic-run").click();
  await page.getByTestId("stop").click();
  await expect(page.getByTestId("topic-error")).toContainText(r.stopped);
  await expect(page.getByTestId("topic-area")).toHaveValue("Namuna yo‘nalish");
  await expect(page.getByTestId("topic-run")).toBeEnabled();
  expect(posts()).toBe(1);
});

/** NAMUNA (test fixture, not a real source). */
const sampleWork = (n: number) => ({
  title: `Namuna manba ${n}`,
  authors: [{ name: "Namuna Muallif" }],
  year: 2024,
  venue: "Namuna jurnali",
  doi: null,
  url: null,
  abstract: null,
  cited_by: 1,
  source_id: `namuna-${n}`,
  provenance: { source: "openalex", retrieved_at: "2026-01-01T00:00:00Z", request_url: null, is_sample: true },
});
const samplePart = (key: string, kind: string, heading: string, text: string) => ({
  key,
  kind,
  heading,
  text,
  sources: [1, 2, 3, 4, 5],
  revisions: 0,
  check: {
    sources: 5,
    cited: [5],
    uncited_sources: [],
    invalid_markers: [],
    paragraphs_without_citation: [],
    numbers: { checked: 0, verified: [], unverified: [] },
    no_citations: false,
    ok: true,
  },
});

test("chuqur tadqiqot: tayyor hisobot o‘qiladi, [n] manbaga olib boradi va sahifa almashmaydi (test namunasi)", async ({ page }) => {
  // NAMUNA: a finished run in the shape of GET /api/research/deep; it exists only in this test.
  const id = "00000000-0000-4000-8000-000000000015";
  const summary = { id, question: "Namuna savol: investitsiya o‘sishga qanday ta’sir qiladi?", status: "done", created_at: "2026-01-01T00:00:00Z" };
  const works = [1, 2, 3, 4, 5].map((n) => ({ n, work: sampleWork(n), sub_questions: [0] }));
  const run = {
    ...summary,
    updated_at: "2026-01-01T00:30:00Z",
    error: null,
    progress: { node: "assemble", next: null, completed: ["plan", "search", "write", "synthesize", "check", "assemble"], sources: 5, sections: 1 },
    result: {
      question: summary.question,
      sub_questions: [{ question: "Namuna kichik savol?", search_text: "sample" }],
      parts: [
        samplePart("intro", "intro", "Namuna kirish", "Namuna xatboshi [5]."),
        samplePart("s1", "section", "Namuna bo‘lim", "Namuna xatboshi [1]."),
      ],
      sources: works,
      text: "",
      check: {
        ok: false,
        failed_parts: ["Namuna bo‘lim"],
        revision_rounds: 1,
        invalid_markers: [],
        unverified_numbers: ["12,5%"],
        uncited_sources: [],
      },
      searches: [],
      warnings: ["Namuna ogohlantirish"],
      statistics: {
        publisher: "Namuna qo‘mita",
        license: "CC BY 4.0",
        license_url: "https://example.org/license",
        regions: ["Namuna viloyati"],
        retrieved_at: "2026-01-01T00:00:00Z",
        table: {
          header: ["Ko‘rsatkich", "Yil", "Namuna viloyati", "O‘zbekiston"],
          rows: [{ url: "https://example.org/1", cells: ["Namuna ko‘rsatkich, foizda", "2025", "30 (14 hudud ichida 2-o‘rin)", "40"] }],
        },
        notes: ["Namuna izoh"],
      },
      llm: [],
    },
  };
  await page.route(
    (url) => url.pathname.startsWith("/api/research/deep"),
    (route) => route.fulfill({ json: route.request().url().endsWith(id) ? run : [summary] }),
  );

  await page.goto("/research#chuqur");
  await page.getByRole("button", { name: r.deep.openRun(summary.question) }).click();
  await expect(page).toHaveURL(new RegExp(`#chuqur/${id}$`));
  await expect(page.getByRole("heading", { level: 1, name: summary.question })).toBeVisible();
  await expect(page.getByTestId("deep-part")).toHaveCount(2);

  // A failed check and the program's warnings are in sight, not folded away.
  await expect(page.getByTestId("deep-check")).toHaveAttribute("data-ok", "false");
  await expect(page.getByText(r.deep.checkNumbers("12,5%"))).toBeVisible();
  await expect(page.getByText("Namuna ogohlantirish")).toBeVisible();

  // Official figures of the region: a table above the text, each indicator linked to its page.
  const figures = page.getByTestId("deep-figures");
  await expect(figures.getByRole("link", { name: "Namuna ko‘rsatkich, foizda" })).toHaveAttribute("href", "https://example.org/1");
  await expect(figures.getByRole("cell", { name: "30 (14 hudud ichida 2-o‘rin)" })).toBeVisible();
  await expect(figures.getByText("Namuna izoh")).toBeVisible();

  // Only three sources are shown as cards: a mark of another one opens the list and goes to it.
  const last = page.getByTestId("deep-source").filter({ hasText: "Namuna manba 5" });
  await expect(last).toHaveCount(0);
  await page.getByTestId("deep-part").first().getByRole("link", { name: "5", exact: true }).click();
  await expect(last).toBeFocused();
  await expect(page).toHaveURL(new RegExp(`#chuqur/${id}$`));

  await expect(page.getByTestId("deep-add-report")).toHaveAttribute("href", `/reports?research=${id}`);
  await page.getByRole("link", { name: r.deep.allRuns }).click();
  await expect(page.getByRole("heading", { level: 1, name: r.heads.deep, exact: true })).toBeVisible();
});

test("bosh sahifa: ichki bosqich qatori yo‘q; LLM paneli va .env maslahatlari faqat administratorga", async ({ page, browser, baseURL }) => {
  // A visitor gets the landing page; somebody with a session goes straight to the chat.
  const guest = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } });
  const landing = await guest.newPage();
  await landing.goto("/");
  await expect(landing.getByRole("heading", { level: 1, name: uz.home.title })).toBeVisible();
  await expect(landing.getByText("5-bosqich")).toHaveCount(0);
  await expect(landing.locator('[data-testid^="llm-"]')).toHaveCount(0);
  await guest.close();
  await page.goto("/");
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByRole("heading", { level: 1, name: uz.chat.emptyTitle })).toBeVisible();
  await expect(page.getByText("5-bosqich")).toHaveCount(0);
  // An ordinary user sees no LLM panel at all (it lives in the admin panel now).
  await expect(page.locator('[data-testid^="llm-"]')).toHaveCount(0);

  const admin = { email: `e2e-admin-ux-${Date.now()}@example.invalid`, password: `Ux-${Date.now()}-parol` };
  appCli(["create-user", "--email", admin.email, "--name", "E2E Admin UX", "--admin", "--password-stdin"], `${admin.password}\n`);
  const ctx = await browser.newContext({ baseURL, storageState: { cookies: [], origins: [] } });
  try {
    expect((await ctx.request.post("/api/auth/login", { data: admin })).status()).toBe(200);
    const adminPage = await ctx.newPage();
    await adminPage.goto("/admin#tizim");
    await expect(adminPage.locator('[data-testid^="llm-"]').first()).toBeVisible();
    // Rows that need set-up carry the .env hint for the administrator (only if this stack has such a provider).
    const rows = adminPage.locator('[data-testid^="llm-"][data-state="not_configured"], [data-testid^="llm-"][data-state="disabled"]');
    if ((await rows.count()) > 0) await expect(rows.first()).toContainText("LLM_");
  } finally {
    await ctx.close();
    appCli(["delete-user", "--email", admin.email]);
  }
});
