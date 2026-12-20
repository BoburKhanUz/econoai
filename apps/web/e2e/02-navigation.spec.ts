import { uz } from "../src/i18n/uz";
import { expect, test } from "./fixtures";

const s = uz.shell;

/** Sidebar item: link text, URL after the click, page heading (h1) and, for /research, the tab that must open. */
type Item = { label: string; path: RegExp; h1: string; tab?: string };

/** Sidebar groups and items in order. */
const GROUPS: { title: string; items: Item[] }[] = [
  {
    title: s.general,
    items: [
      { label: s.home, path: /\/$/, h1: uz.appName },
      { label: s.chat, path: /\/chat$/, h1: uz.chat.newChat },
    ],
  },
  {
    title: s.moduleA,
    items: [
      { label: s.researchAssistant, path: /\/research#mavzu$/, h1: uz.research.title, tab: uz.research.tabs.topics },
      { label: s.search, path: /\/search$/, h1: uz.search.title },
      { label: s.documents, path: /\/documents$/, h1: uz.documents.title },
      { label: s.reports, path: /\/reports$/, h1: uz.reports.title },
    ],
  },
  {
    title: s.moduleB,
    items: [
      { label: s.analysis, path: /\/analysis$/, h1: uz.analysis.title },
      { label: s.hypotheses, path: /\/research#metodologiya$/, h1: uz.research.title, tab: uz.research.tabs.methodology },
      { label: s.recommendations, path: /\/research#tavsiyalar$/, h1: uz.research.title, tab: uz.research.tabs.recommendations },
    ],
  },
];

const MAIN_PAGES = ["/", "/chat", "/research", "/search", "/documents", "/reports", "/analysis"];

test("yon panel: uchta guruh va har bir sahifa xatosiz ochiladi", async ({ page }) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: s.navLabel });
  // Group titles: "Umumiy", then the module letter + name ("A" Ilmiy tadqiqot AI, "B" Iqtisodiy tahlil AI).
  const titles = nav.getByRole("heading", { level: 2 });
  await expect(titles).toHaveCount(3);
  await expect(titles).toContainText([s.general, s.moduleA, s.moduleB]);
  await expect(titles.nth(1).locator(".module-letter")).toHaveText("A");
  await expect(titles.nth(2).locator(".module-letter")).toHaveText("B");

  for (const group of GROUPS) {
    const list = nav.getByRole("list", { name: group.title });
    await expect(list.getByRole("link")).toHaveText(group.items.map((i) => i.label));
    for (const item of group.items) {
      await test.step(item.label, async () => {
        const link = list.getByRole("link", { name: item.label, exact: true });
        await link.click();
        await expect(page).toHaveURL(item.path);
        await expect(page.getByRole("heading", { level: 1 })).toHaveText(item.h1);
        await expect(link).toHaveAttribute("aria-current", "page");
        if (item.tab) {
          await expect(page.getByRole("tab", { name: item.tab, exact: true })).toHaveAttribute("aria-selected", "true");
        }
        // Lets the page finish its /api calls, so a 5xx or a page error is caught by the guard fixture.
        await page.waitForLoadState("networkidle");
      });
    }
  }
});

test.describe("telefon ekrani (390px)", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("asosiy sahifalarda gorizontal siljish yo‘q", async ({ page }) => {
    for (const path of MAIN_PAGES) {
      await test.step(path, async () => {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        await page.waitForLoadState("networkidle");
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(overflow, `${path}: page is wider than the 390px viewport`).toBeLessThanOrEqual(0);
      });
    }
  });

  test("menyu tortmasi ochiladi va yopiladi", async ({ page }) => {
    await page.goto("/analysis");
    const nav = page.getByRole("navigation", { name: s.navLabel });
    await page.getByRole("button", { name: s.menu }).click();
    await expect(nav.getByRole("link", { name: s.search, exact: true })).toBeInViewport();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("button", { name: s.menu })).toHaveAttribute("aria-expanded", "false");
    await page.getByRole("button", { name: s.menu }).click();
    await nav.getByRole("link", { name: s.search, exact: true }).click();
    await expect(page).toHaveURL(/\/search$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(uz.search.title);
  });
});
