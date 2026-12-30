import { uz } from "../src/i18n/uz";
import { deleteConversation, reopenLatest } from "./chat";
import { expect, test } from "./fixtures";

const m = uz.chat.market;

// No language model: the program reads the formulas and solves the problem itself (ADR-035).
test("talab va taklif masalasi: dastur yechadi, grafik chiqadi, davomi ham hisoblanadi", async ({ page }) => {
  await page.goto("/chat");
  await page.getByTestId("composer").fill(
    "Talab: Qd = 100 - 4P\nTaklif: Qs = 10 + 5P\nMuvozanat narxi va miqdorini toping. " +
      "Davlat narxni 15 pul birligi etib belgilasa, ortiqcha talab yoki ortiqcha taklif bo‘ladimi?",
  );
  await page.getByTestId("send").click();

  const answer = page.getByTestId("msg-assistant").first();
  await expect(answer).toContainText("Muvozanat narxi: P = 10");
  await expect(answer).toContainText("Muvozanat miqdori: Q = 60");
  await expect(answer.getByTestId("steps-summary")).toHaveText(uz.chat.steps.marketBrief);

  const chart = answer.getByTestId("market-chart");
  const plot = chart.getByRole("img", { name: m.label("100 − 4P", "10 + 5P") });
  await expect(plot).toBeVisible();
  await expect(chart).toContainText("P = 10, Q = 60");
  await expect(chart).toContainText(`${m.surplus} 45`);
  await plot.focus();
  await page.keyboard.press("ArrowUp");
  await expect(chart.getByRole("status")).toContainText(m.demand);

  await page.getByTestId("composer").fill("Narx 5 bo‘lsa-chi?");
  await page.getByTestId("send").click();
  const second = page.getByTestId("msg-assistant").nth(1);
  await expect(second.getByTestId("market-chart")).toContainText(`${m.shortage} 45`);

  // The stored answer looks the same.
  await reopenLatest(page);
  await expect(page.getByTestId("market-chart")).toHaveCount(2);
  // Only the messages scroll; a long conversation must not stretch the page itself.
  const height = await page.evaluate(() => {
    const list = document.querySelector(".messages")!;
    return { longer: list.scrollHeight > list.clientHeight, extra: document.documentElement.scrollHeight - innerHeight };
  });
  expect(height).toEqual({ longer: true, extra: 0 });
  await deleteConversation(page);
});

test("formulasiz masala: dastur formulalarni so‘raydi, grafik ham, raqam ham o‘ylab topilmaydi", async ({ page }) => {
  await page.goto("/chat");
  await page.getByTestId("composer").fill("Masala: talab va taklif funksiyalari berilgan. Bozor muvozanat narxi va miqdorini hisoblang.");
  await page.getByTestId("send").click();
  await expect(page.getByTestId("msg-assistant")).toContainText("Qd = 100 - 4P");
  await expect(page.getByTestId("market-chart")).toHaveCount(0);
  await deleteConversation(page);
});
