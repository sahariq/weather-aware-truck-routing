import { expect, test } from "@playwright/test";

import { blockStreetMap, fillTrip, planTrip } from "./helpers";

const TRIP = { from: "chic", to: "denv", load: 35_000, every: 50 } as const;

let problems: string[];

test.beforeEach(async ({ page }) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    // The one expected error is the street map, which these tests block on purpose.
    const blocked = message.location().url.startsWith("https://tiles.openfreemap.org");
    if (message.type() === "error" && !blocked) problems.push(message.text());
  });
  await blockStreetMap(page);
  await page.goto("/");
});

test.afterEach(() => expect(problems).toEqual([]));

test("plans a trip and explains the recommendation", async ({ page }, info) => {
  await planTrip(page, TRIP);

  const table = page.locator(".route-table");
  await expect(table.locator("thead button")).toHaveCount(3);
  await expect(table.getByText(/ beats /).first()).toBeVisible();
  await expect(page.getByText(/^Beats Route/).first()).toBeVisible();

  // The recommended route comes first and is the one shown.
  const recommended = (await page.getByRole("heading", { name: /^Take Route/ }).innerText()).slice(-1);
  await expect(table.locator("thead button").first()).toContainText(`Route ${recommended}`);
  await expect(page.getByRole("heading", { name: `Route ${recommended} checkpoints` })).toBeVisible();

  // ETAs switch from Central to Mountain time along the way.
  const checkpoints = page.locator(".checkpoint-table tbody tr");
  await expect(checkpoints.first()).toContainText("CST");
  await expect(checkpoints.last()).toContainText("MST");
  await page.screenshot({ path: `e2e/screenshots/${info.project.name}-plan.png`, fullPage: true });
});

test("nothing overflows sideways", async ({ page }) => {
  await planTrip(page, { ...TRIP, every: 10 });
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(extra).toBe(0);
});

test("switching route and opening a checkpoint", async ({ page }) => {
  await planTrip(page, TRIP);
  const second = page.locator(".route-table thead button").nth(1);
  await second.click();
  await expect(second).toHaveAttribute("aria-pressed", "true");
  const name = (await second.locator("strong").innerText()).trim();
  await expect(page.getByRole("heading", { name: `${name} checkpoints` })).toBeVisible();

  await page.getByRole("button", { name: "Show mile 100 on the map" }).click();
  await expect(page.locator(".details")).toContainText("Mile 100");
  await expect(page.locator(".details")).toContainText("Truck arrives");
  await expect(page.locator(".details")).toBeInViewport({ ratio: 1 });
  await page.getByRole("button", { name: "Close popup" }).click();
  await expect(page.locator(".details")).toHaveCount(0);
});

test("the whole trip can be planned with a keyboard", async ({ page }) => {
  const origin = page.getByRole("combobox", { name: "Origin" });
  await origin.focus();
  await page.keyboard.type("i");
  await page.keyboard.type("o");
  await expect(page.getByRole("option")).toHaveCount(1);
  await page.keyboard.press("Enter");
  await expect(origin).toHaveValue("Des Moines, Iowa");
  await page.keyboard.press("Tab");
  await page.keyboard.type("neb");
  await expect(page.getByRole("option")).toHaveCount(1);
  await page.keyboard.press("Enter");
  await page.getByLabel("Load weight (lb)").focus();
  await page.keyboard.type("20000");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: /^Take Route/ })).toBeVisible();

  const slider = page.getByRole("slider");
  await slider.focus();
  await page.keyboard.press("ArrowRight");
  await expect(slider).toHaveAttribute("aria-valuetext", /^1 hours after departure/);
  await page.keyboard.press("End");
  await expect(page.locator(".timeline output")).toHaveText("+48 h");
});

test("a heavier load raises the risk", async ({ page }) => {
  await planTrip(page, TRIP);
  const average = page.getByRole("row", { name: /^Average risk/ });
  const light = await average.innerText();
  await page.getByRole("button", { name: "Change trip" }).click();
  await page.getByLabel("Load weight (lb)").fill("45000");
  await page.getByRole("button", { name: "Compare routes" }).click();
  await expect(page.locator(".trip-summary")).toContainText("45,000 lb");
  expect(await average.innerText()).not.toBe(light);
  await page.locator(".route-table thead button", { hasText: "Route A" }).click();
  await expect(page.getByText("Wind risk raised one level because of the load weight")).toBeVisible();
});

test("says do not travel when every route crosses No Travel weather", async ({ page }, info) => {
  await planTrip(page, { ...TRIP, to: "dall" });
  await expect(page.getByRole("heading", { name: "Do not travel" })).toBeVisible();
  await page.screenshot({ path: `e2e/screenshots/${info.project.name}-no-travel.png` });
});

test("shows that it is working while planning", async ({ page }) => {
  await page.route("**/api/plan", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 800));
    await route.continue();
  });
  await fillTrip(page, TRIP);
  await page.getByRole("button", { name: "Compare routes" }).click();
  await expect(page.getByRole("button", { name: "Planning..." })).toBeDisabled();
  await expect(page.getByText("Finding three routes")).toBeVisible();
  await expect(page.getByRole("heading", { name: /^Take Route/ })).toBeVisible();
});

test("changing the checkpoint spacing changes the checkpoints", async ({ page }) => {
  await planTrip(page, TRIP);
  const rows = page.locator(".checkpoint-table tbody tr");
  const miles = () => rows.locator("button").allInnerTexts();
  expect((await miles()).slice(0, 3)).toEqual(["0", "50", "100"]);
  for (const [spacing, start] of [
    [25, ["0", "25", "50"]],
    [10, ["0", "10", "20"]],
  ] as const) {
    await page.getByRole("button", { name: "Change trip" }).click();
    await page.getByText(`${spacing} miles`, { exact: true }).click();
    await page.getByRole("button", { name: "Compare routes" }).click();
    await expect(page.locator(".trip-summary")).toContainText(`every ${spacing} miles`);
    expect((await miles()).slice(0, 3)).toEqual(start);
  }
  // Replanning replaces the old drawing instead of stacking on top of it.
  await expect(page.locator(".route-label")).toHaveCount(3);
  await expect(page.locator(".pin")).toHaveCount(2);
  await expect(page.locator(".truck")).toHaveCount(1);
});
