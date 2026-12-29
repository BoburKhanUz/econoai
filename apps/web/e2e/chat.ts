// Steps shared by the chat specs (06, 19, 20, 21).
import type { Page } from "@playwright/test";

import { uz } from "../src/i18n/uz";
import { acceptNextDialog, expect } from "./fixtures";

/** Deletes the open conversation from its «…» menu; a new, empty one is shown after that. */
export async function deleteConversation(page: Page): Promise<void> {
  await page.getByTestId("chat-menu").click();
  const confirmed = acceptNextDialog(page);
  await page.getByRole("button", { name: uz.chat.delete, exact: true }).click();
  expect(await confirmed).toBe(uz.chat.confirmDelete);
  await expect(page.getByTestId("msg-user")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(uz.chat.emptyTitle);
}

/** Opens the newest conversation of the list on a freshly loaded page. */
export async function reopenLatest(page: Page): Promise<void> {
  await page.goto("/chat");
  await page.locator(".conv").first().click();
  await expect(page.getByTestId("msg-user").first()).toBeVisible();
}
