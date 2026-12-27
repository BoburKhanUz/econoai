import { randomBytes } from "node:crypto";
import path from "node:path";

import { uz } from "../src/i18n/uz";
import { appCli } from "./env";
import { expect, test } from "./fixtures";

const h = uz.home;
const t = uz.analysis;

test.describe("bosh sahifa: tizim holati faqat administratorga", () => {
  test.describe("kirmagan foydalanuvchi", () => {
    test.use({ storageState: { cookies: [], origins: [] } });

    test("tizim holati, LLM va worker panellari ko‘rinmaydi", async ({ page }) => {
      await page.goto("/");
      await expect(page.getByRole("heading", { level: 1, name: "EconoAI" })).toBeVisible();
      await expect(page.getByTestId("home-system")).toHaveCount(0);
      await expect(page.getByTestId("worker-check-result")).toHaveCount(0);
    });
  });

  test("oddiy foydalanuvchi: tizim holati bo‘limi yo‘q", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator(".sidebar-user")).toBeVisible();
    await expect(page.getByTestId("home-system")).toHaveCount(0);
    await expect(page.getByText(h.systemTitle, { exact: true })).toHaveCount(0);
  });

  test.describe("administrator", () => {
    test.use({ storageState: { cookies: [], origins: [] } });

    test("tizim holati, LLM va worker tekshiruvi ko‘rinadi", async ({ page }) => {
      const admin = {
        email: `e2e-home-admin-${randomBytes(4).toString("hex")}@example.invalid`,
        password: randomBytes(18).toString("base64url"),
      };
      appCli(
        ["create-user", "--email", admin.email, "--name", "E2E Admin", "--admin", "--password-stdin"],
        `${admin.password}\n`,
      );
      expect((await page.request.post("/api/auth/login", { data: admin })).status()).toBe(200);
      await page.goto("/");
      const system = page.getByTestId("home-system");
      await expect(system).toBeVisible();
      await expect(system.locator("#system-title")).toHaveText(h.systemTitle);
      await expect(system.getByRole("heading", { name: uz.workerCheck.title })).toBeVisible();
      await expect(system.getByText(h.systemIntro)).toBeVisible();
    });
  });
});

// R-5: the repository's SIAT demo workbook (real SIAT data, CC BY 4.0) declares its source in a «Manba» sheet;
// the dataset view shows the source, the licence link and the sheet it was read from.
const DEMO_XLSX = path.join(__dirname, "../../../demo/data/respublika_2010_2025.xlsx");

test("SIAT demo fayli: manba, litsenziya havolasi va «Manba» varag‘i ko‘rsatiladi", async ({ page }) => {
  type Listed = { id: string; title: string };
  const listIds = async () => ((await (await page.request.get("/api/datasets")).json()) as Listed[]).map((d) => d.id);
  const before = new Set(await listIds());
  await page.goto("/analysis");
  const uploaded = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/datasets");
  await page.getByTestId("dataset-upload").setInputFiles(DEMO_XLSX);
  expect((await uploaded).status()).toBe(201);
  // The response body is not read here: the page re-renders and the browser may already have dropped it.
  const fresh = (await listIds()).filter((i) => !before.has(i));
  expect(fresh, "exactly one new dataset after the upload").toHaveLength(1);
  const id = fresh[0];
  try {
    const prov = page.getByTestId("dataset-detail").getByTestId("provenance");
    await expect(prov).toHaveAttribute("data-source", "siat");
    await expect(prov).toContainText("Statistika agentligi");
    await expect(prov).toContainText(t.siatDeclaredIn("Manba"));
    await expect(prov.getByRole("link", { name: "SIAT portali" })).toHaveAttribute("href", "https://siat.stat.uz");
    await expect(prov.getByRole("link", { name: "CC BY 4.0" })).toHaveAttribute(
      "href",
      "https://creativecommons.org/licenses/by/4.0/",
    );
  } finally {
    const r = await page.request.delete(`/api/datasets/${id}`);
    expect([204, 404]).toContain(r.status());
  }
});
