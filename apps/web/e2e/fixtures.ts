// Test fixtures: every test fails on an uncaught page error or a 5xx /api response.
import { test as base, expect, type Page } from "@playwright/test";

/** Accepts the next window.confirm() and returns its message. */
export function acceptNextDialog(page: Page): Promise<string> {
  return new Promise((resolve) => {
    page.once("dialog", (d) => {
      const message = d.message();
      void d.accept().then(() => resolve(message));
    });
  });
}

export const test = base.extend<{ guard: void }>({
  guard: [
    async ({ page }, provide) => {
      const problems: string[] = [];
      page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
      page.on("response", (r) => {
        const url = new URL(r.url());
        // A 502 from the web proxy means the backend is down.
        if (url.pathname.startsWith("/api/") && r.status() >= 500) {
          problems.push(`${r.status()} ${r.request().method()} ${url.pathname}`);
        }
      });
      await provide();
      expect(problems, "page errors or 5xx /api responses").toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };
