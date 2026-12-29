// Steps every /analysis test repeats: choosing where the data comes from, opening the model form, opening a result's tables.
import type { Locator, Page } from "@playwright/test";

import { expect } from "./fixtures";

/** Opens one source block («Excel yoki CSV», SIAT, ...). With a dataset already open the page goes back to choosing data. */
export async function openSource(page: Page, id: "upload" | "siat" | "worldbank" | "imf") {
  await expect(page.getByTestId("analysis-ask-input")).toBeVisible();
  const restart = page.getByTestId("tool-restart");
  if (await restart.isVisible()) await restart.click();
  const tile = page.getByTestId(`source-${id}`);
  if ((await tile.getAttribute("aria-expanded")) !== "true") await tile.click();
  await expect(tile).toHaveAttribute("aria-expanded", "true");
}

/** «Modelni o‘zim tanlayman»: the form that runs a chosen model without the AI. */
export async function openModelForm(page: Page) {
  await page.getByTestId("manual-open").click();
  await expect(page.getByTestId("tool-select")).toBeVisible();
}

/** «Jadval» on a result: every computed table, the summary numbers and the method notes. */
export async function openTables(run: Locator) {
  const button = run.getByTestId("run-tables");
  await expect(button).toHaveAttribute("aria-expanded", "false");
  await button.click();
  await expect(button).toHaveAttribute("aria-expanded", "true");
}

/** An action in the «…» menu of the open dataset or of a dataset in the list. */
export async function datasetAction(scope: Locator, name: string) {
  await scope.getByTestId("dataset-more").click();
  await scope.getByRole("button", { name, exact: true }).click();
}
