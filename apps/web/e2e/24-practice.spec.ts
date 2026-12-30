import { uz } from "../src/i18n/uz";
import { deleteConversation, reopenLatest } from "./chat";
import { expect, test } from "./fixtures";

// No language model: the program makes the problems on this topic and solves them (ADR-041).
test("amaliy mashg‘ulot uchun masalalar: shartlar jadvalda, yechimlar oxirida, «yana» boshqalarini beradi", async ({ page }) => {
  await page.goto("/chat");
  await page.getByTestId("composer").fill("Amaliy mashg‘ulot uchun «Mahsulot tannarxi» mavzusida 3 ta misol kerak");
  await page.getByTestId("send").click();
  const answer = page.getByTestId("msg-assistant").first();
  await expect(answer.getByTestId("steps-summary")).toHaveText(uz.chat.steps.practiceBrief(3));
  await expect(answer.getByRole("table")).toHaveCount(3);
  await expect(answer.getByRole("row", { name: /Don hosildorligi s\/ga \d+/ })).toBeVisible();
  await expect(answer).toContainText("3-masala yechimi");
  await expect(answer.getByRole("link", { name: "1458" })).toHaveAttribute("href", "https://siat.stat.uz/data/1458/");
  await expect(answer).not.toContainText("|---");

  await page.getByTestId("composer").fill("yana 2 ta");
  await page.getByTestId("send").click();
  await expect(page.getByTestId("msg-assistant").nth(1)).toContainText("Kartoshka");

  await reopenLatest(page);
  await expect(page.getByRole("table")).toHaveCount(5);

  // a tax problem names the article of the law it rests on
  await page.getByTestId("composer").fill("Foyda solig‘i mavzusida 2 ta masala tuz");
  await page.getByTestId("send").click();
  const tax = page.getByTestId("msg-assistant").nth(2);
  await expect(tax.getByRole("table")).toHaveCount(2);
  await expect(tax.getByRole("link", { name: "Soliq kodeksi, 337-modda" })).toHaveAttribute(
    "href",
    "https://lex.uz/docs/-4674902",
  );
  await deleteConversation(page);
});
