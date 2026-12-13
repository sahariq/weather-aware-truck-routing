import { expect, test, type Page } from "@playwright/test";

import { blockStreetMap, fillTrip, pickPlace, planTrip } from "./helpers";

const TRIP = { from: "chic", to: "denv", load: 35_000, every: 50 } as const;

const compare = (page: Page) => page.getByRole("button", { name: "Compare routes" });

/** Answer the next plan request the way the API reports a failure. */
async function failPlan(page: Page, status: number, message: string, field: string | null = null) {
  await page.route("**/api/plan", (route) =>
    route.fulfill({ status, json: { error: { code: "test", message, field } } }),
  );
  await fillTrip(page, TRIP);
  await compare(page).click();
}

test.beforeEach(async ({ page }) => {
  await blockStreetMap(page);
  await page.goto("/");
});

test("says so when there are fewer than three real routes", async ({ page }) => {
  await page.route("**/api/plan", async (route) => {
    const plan = await (await route.fetch()).json();
    plan.routes = plan.routes.slice(0, 2);
    plan.recommendation.reasons = plan.recommendation.reasons.slice(0, 1);
    await route.fulfill({ json: plan });
  });
  await planTrip(page, TRIP);
  await expect(page.getByText("Only two sensible routes were found")).toBeVisible();
});

test("missing answers are pointed out", async ({ page }, info) => {
  await page.getByRole("button", { name: "Compare routes" }).click();
  await expect(page.getByText("Pick the origin from the list.")).toBeVisible();
  await expect(page.getByText("Enter a whole number from 0 to 200,000.")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Origin" })).toBeFocused();
  await page.screenshot({ path: `e2e/screenshots/${info.project.name}-missing.png` });
});

test("a past departure is explained at the field", async ({ page }) => {
  await fillTrip(page, TRIP);
  await page.getByLabel("Departure, local to origin").fill("2020-01-01T08:00");
  await page.getByRole("button", { name: "Compare routes" }).click();
  await expect(page.getByText(/That departure has passed/)).toBeVisible();
});

test("service failures leave the form ready to try again", async ({ page }) => {
  await pickPlace(page, "Destination", "omaha");
  await page.getByRole("combobox", { name: "Origin" }).fill("fail");
  await expect(page.getByText("Could not reach the place search service.")).toBeVisible();

  await page.route("**/api/plan", (route) => route.abort());
  await fillTrip(page, TRIP);
  await page.getByRole("button", { name: "Compare routes" }).click();
  await expect(page.getByRole("alert")).toContainText("Could not reach the planner");
  await expect(page.getByRole("button", { name: "Compare routes" })).toBeEnabled();
});


test("a departure beyond the forecast is explained at the field", async ({ page }) => {
  await fillTrip(page, TRIP);
  await page.getByLabel("Departure, local to origin").fill("2099-01-01T08:00");
  await compare(page).click();
  await expect(page.getByText(/forecast does not reach far enough.*Leave by/)).toBeVisible();
  await expect(page.getByLabel("Departure, local to origin")).toBeFocused();
});

test("origin and destination must differ", async ({ page }) => {
  await fillTrip(page, { ...TRIP, to: "chic" });
  await compare(page).click();
  await expect(page.getByText("Origin and destination are the same place.")).toBeVisible();
});

test("too many checkpoints is explained at the spacing choice", async ({ page }) => {
  await failPlan(page, 422, "Choose a wider checkpoint spacing.", "interval_miles");
  await expect(page.locator("#interval-note")).toHaveText("Choose a wider checkpoint spacing.");
});

for (const [name, status, message] of [
  ["no road between the places", 422, "No road route was found between these two places."],
  ["the routing service is down", 502, "Could not reach the routing service. Try again shortly."],
  ["the weather service is busy", 502, "The free weather service is busy right now."],
  ["too many requests", 429, "Too many requests. Wait a minute and try again."],
] as const) {
  test(`message when ${name}`, async ({ page }) => {
    await failPlan(page, status, message);
    await expect(page.getByRole("alert")).toHaveText(message);
  });
}

test("an answer that is not ours still gives a readable message", async ({ page }) => {
  await page.route("**/api/plan", (route) => route.fulfill({ status: 504, body: "<html>" }));
  await fillTrip(page, TRIP);
  await compare(page).click();
  await expect(page.getByRole("alert")).toContainText("The planner ran into a problem");
});

test("a search with no matches says so", async ({ page }) => {
  await page.getByRole("combobox", { name: "Origin" }).fill("zzzz");
  await expect(page.getByText("No places found. Try a city and state.")).toBeVisible();
});

test("a failed change keeps the last plan on screen", async ({ page }) => {
  await planTrip(page, TRIP);
  await page.getByRole("button", { name: "Change trip" }).click();
  await page.route("**/api/plan", (route) => route.abort());
  await compare(page).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.locator(".route-table thead button")).toHaveCount(3);
});

test("the routes still work when the street map cannot load", async ({ page }) => {
  await expect(page.getByText("The street map could not load.")).toBeVisible();
  await planTrip(page, TRIP);
  await expect(page.locator(".route-label")).toHaveCount(3);
});
