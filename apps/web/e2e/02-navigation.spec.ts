import type { Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { expect, test } from "./fixtures";

const s = uz.shell;
const heads = uz.research.heads;

/** Tool on «Vositalar»: name, URL after the click and the page heading (h1). */
type Item = { name: string; path: RegExp; h1: string };

const TOOLS: { title: string; items: Item[] }[] = [
  {
    title: s.moduleA,
    items: [
      { name: s.topics, path: /\/research#mavzu$/, h1: heads.topics },
      { name: s.search, path: /\/search$/, h1: uz.search.title },
      { name: s.documents, path: /\/documents$/, h1: uz.documents.title },
      { name: s.deepResearch, path: /\/research#chuqur$/, h1: heads.deep },
    ],
  },
  {
    title: s.moduleB,
    items: [
      { name: s.analysis, path: /\/analysis$/, h1: uz.analysis.title },
      { name: s.hypotheses, path: /\/research#metodologiya$/, h1: heads.methodology },
      { name: s.recommendations, path: /\/research#tavsiyalar$/, h1: heads.recommendations },
    ],
  },
];

const MAIN_PAGES = [
  "/chat",
  "/tools",
  "/search",
  "/documents",
  "/analysis",
  "/research#mavzu",
  "/research#metodologiya",
  "/research#tavsiyalar",
  "/research#chuqur",
  "/reports",
  "/account",
];

const h1 = (page: Page) => page.getByRole("heading", { level: 1 });

test("kirgan foydalanuvchi: bosh sahifa o‘rniga suhbat ochiladi", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/chat$/);
  await expect(h1(page)).toHaveText(uz.chat.emptyTitle);
});

test("yon panel va «Vositalar»: har bir sahifa xatosiz ochiladi", async ({ page }) => {
  await page.goto("/chat");
  const nav = page.getByRole("navigation", { name: s.navLabel });
  await expect(nav.getByRole("link")).toHaveText([uz.chat.newChat, s.reports, s.tools]);
  await expect(nav.getByRole("link", { name: uz.chat.newChat })).toHaveAttribute("aria-current", "page");

  await nav.getByRole("link", { name: s.reports }).click();
  await expect(page).toHaveURL(/\/reports$/);
  await expect(h1(page)).toHaveText(uz.reports.title);
  await expect(nav.getByRole("link", { name: s.reports })).toHaveAttribute("aria-current", "page");

  const tools = nav.getByRole("link", { name: s.tools });
  await tools.click();
  await expect(h1(page)).toHaveText(s.tools);
  await expect(tools).toHaveAttribute("aria-current", "page");
  for (const group of TOOLS) {
    const list = page.getByRole("list", { name: uz.home.toolsLabel(group.title) });
    await expect(list.getByRole("link").locator("strong")).toHaveText(group.items.map((i) => i.name));
    for (const item of group.items) {
      await test.step(item.name, async () => {
        await list.getByRole("link", { name: item.name }).click();
        await expect(page).toHaveURL(item.path);
        await expect(h1(page)).toHaveText(item.h1);
        // the tool belongs to «Vositalar»: it stays marked, and the page leads back to it
        await expect(tools).toHaveAttribute("aria-current", "true");
        // Lets the page finish its /api calls, so a 5xx or a page error is caught by the guard fixture.
        await page.waitForLoadState("networkidle");
        await page.getByRole("main").getByRole("link", { name: s.tools, exact: true }).click();
        await expect(h1(page)).toHaveText(s.tools);
      });
    }
  }
});

test("suhbatlar: manzilda turadi, ro‘yxatdan ochiladi, nomi bo‘yicha topiladi", async ({ page }) => {
  const created: string[] = [];
  const titles: string[] = [];
  for (let i = 0; i < 2; i++) {
    const res = await page.request.post("/api/chat/conversations", { data: { local_only: true } });
    expect(res.status()).toBe(201);
    created.push(((await res.json()) as { id: string }).id);
    titles.push(`E2E O‘zbek suhbati ${created[i].slice(0, 8)}`);
    expect((await page.request.patch(`/api/chat/conversations/${created[i]}`, { data: { title: titles[i] } })).status()).toBe(200);
  }
  try {
    await page.goto("/chat");
    const chats = page.getByRole("region", { name: uz.chat.conversations });
    await chats.getByRole("link", { name: titles[0] }).click();
    await expect(page).toHaveURL(new RegExp(`/chat#${created[0]}$`));
    await expect(h1(page)).toHaveText(titles[0]);
    await expect(chats.getByRole("link", { name: titles[0] })).toHaveAttribute("aria-current", "page");

    // The address is enough to open it again; from another page the list opens it too.
    await page.reload();
    await expect(h1(page)).toHaveText(titles[0]);
    await page.goto("/tools");
    await chats.getByRole("link", { name: titles[1] }).click();
    await expect(page).toHaveURL(new RegExp(`/chat#${created[1]}$`));
    await expect(h1(page)).toHaveText(titles[1]);
    await page.goBack();
    await expect(h1(page)).toHaveText(s.tools);

    // Search in the titles: another kind of apostrophe finds the same.
    await page.getByTestId("conv-search-toggle").click();
    await page.getByTestId("conv-search").fill(`o'zbek ${created[0].slice(0, 8)}`);
    await expect(chats.getByRole("link")).toHaveCount(1);
    await expect(chats.getByRole("link")).toHaveAccessibleName(new RegExp(created[0].slice(0, 8)));
    await page.getByTestId("conv-search").fill("bunday-suhbat-yoq");
    await expect(chats).toContainText(s.findChatNone);
    await page.getByTestId("conv-search").press("Escape");
    await expect(chats.getByRole("link", { name: titles[1] })).toBeVisible();
  } finally {
    for (const id of created) await page.request.delete(`/api/chat/conversations/${id}`);
  }
});

test.describe("telefon ekrani (390px)", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test("asosiy sahifalarda gorizontal siljish yo‘q", async ({ page }) => {
    for (const path of MAIN_PAGES) {
      await test.step(path, async () => {
        await page.goto(path);
        await expect(h1(page)).toBeVisible();
        await page.waitForLoadState("networkidle");
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(overflow, `${path}: page is wider than the 390px viewport`).toBeLessThanOrEqual(0);
      });
    }
  });

  test("tor telefon (360px), fayl hali yo‘q: metodologiya maydonining tugmalari ichida qoladi", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 780 });
    await page.route("**/api/datasets", (route) => route.fulfill({ json: [] }));
    await page.goto("/research#metodologiya");
    await expect(page.getByTestId("method-catalog-open")).toBeVisible();
    const box = (await page.locator(".prompt-box").boundingBox())!;
    const send = (await page.getByTestId("method-run").boundingBox())!;
    expect(send.x + send.width).toBeLessThanOrEqual(box.x + box.width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  });

  test("suhbat tugmalari yuqori panelda, maydonlar bosilganda sahifa kattalashmaydi", async ({ page }) => {
    await page.goto("/chat");
    const toggle = page.locator(".chat-top label");
    await expect(toggle).toBeVisible();
    const bar = (await page.locator(".topbar").boundingBox())!;
    const box = (await toggle.boundingBox())!;
    expect(box.y + box.height).toBeLessThanOrEqual(bar.y + bar.height);
    const brand = (await page.locator(".topbar .brand").boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(brand.x + brand.width);
    // A checkbox does not take the keyboard, so its size does not matter.
    for (const path of ["/chat", "/research#mavzu", "/reports", "/account"]) {
      await page.goto(path);
      await expect(h1(page)).toBeVisible();
      const small = await page
        .locator("input:visible:not([type=checkbox], [type=radio], [type=file]), textarea:visible, select:visible")
        .evaluateAll((els) => els.filter((e) => parseFloat(getComputedStyle(e).fontSize) < 16).map((e) => e.outerHTML.slice(0, 80)));
      expect(small, path).toEqual([]);
    }
  });

  test("noto‘g‘ri manzil: o‘zbekcha sahifa va suhbatga qaytish", async ({ page }) => {
    const response = await page.goto("/bunday-sahifa-yoq");
    expect(response?.status()).toBe(404);
    await expect(h1(page)).toHaveText(uz.shell.notFoundTitle);
    await page.getByRole("link", { name: uz.shell.notFoundBack }).click();
    await expect(page).toHaveURL(/\/chat$/);
  });

  test("menyu tortmasi ochiladi va yopiladi", async ({ page }) => {
    await page.goto("/analysis");
    const nav = page.getByRole("navigation", { name: s.navLabel });
    const menu = page.getByRole("button", { name: s.menu });
    await menu.click();
    await expect(nav.getByRole("link", { name: s.tools })).toBeInViewport();
    await page.keyboard.press("Escape");
    await expect(menu).toHaveAttribute("aria-expanded", "false");
    await expect(menu).toBeFocused();
    await menu.click();
    await nav.getByRole("link", { name: s.tools }).click();
    await expect(page).toHaveURL(/\/tools$/);
    await expect(h1(page)).toHaveText(s.tools);
    await expect(menu).toHaveAttribute("aria-expanded", "false");
  });
});
