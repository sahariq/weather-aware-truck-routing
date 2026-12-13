import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { blockStreetMap, planTrip } from "./helpers";

/** Includes colour contrast, form labels, names and roles. */
async function problems(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  return violations.map(({ id, nodes }) => `${id}: ${nodes.map((n) => n.target).join(", ")}`);
}

test("no automatic accessibility failures at any step", async ({ page }) => {
  await blockStreetMap(page);
  await page.goto("/");
  expect(await problems(page)).toEqual([]);

  await page.getByRole("button", { name: "Compare routes" }).click();
  await expect(page.getByText("Pick the origin from the list.")).toBeVisible();
  expect(await problems(page)).toEqual([]);

  await planTrip(page, { from: "chic", to: "denv", load: 45_000, every: 50 });
  await page.getByRole("button", { name: "Show mile 100 on the map" }).click();
  await expect(page.locator(".details")).toBeVisible();
  await page.waitForTimeout(600); // let the map finish gliding to the checkpoint
  expect(await problems(page)).toEqual([]);
});

test("keyboard focus is visible on every kind of control", async ({ page }) => {
  await blockStreetMap(page);
  await page.goto("/");
  await planTrip(page, { from: "chic", to: "denv", load: 35_000, every: 50 });
  for (const control of [
    page.getByRole("button", { name: "Change trip" }),
    page.locator(".route-table thead button").first(),
    page.locator(".checkpoint-table button").first(),
    page.getByRole("slider"),
  ]) {
    await control.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab");
    await expect(control).toBeFocused();
    const outline = await control.evaluate((element) => getComputedStyle(element).outlineStyle);
    expect(outline).toBe("solid");
  }
});
