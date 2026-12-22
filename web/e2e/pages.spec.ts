import { expect, test } from "@playwright/test";
import { expectAccessible, signIn } from "./helpers";

test("sign-in page is accessible", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in as" })).toBeVisible();
  await expectAccessible(page);
});

const PAGES: [string, RegExp][] = [
  ["/", /Good to see you/],
  ["/alerts", /Alert queue/],
  ["/reconciliation", /Reconciliation/],
  ["/accounts/9188", /Account 9188/],
  ["/credit", /Loan book/],
  ["/credit/score", /Score an application/],
];

for (const [path, heading] of PAGES) {
  test(`${path} loads and is accessible`, async ({ page }) => {
    await signIn(page, "Jana Novák");
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expectAccessible(page);
  });
}

test("a loan explains its score", async ({ page }) => {
  await signIn(page, "Jana Novák");
  await page.goto("/credit?band=D");
  await page.locator("tbody tr").first().click();
  await expect(page.getByRole("heading", { name: "Why it scored this way" })).toBeVisible();
  await expect(page.getByRole("table", { name: "What moved this score" })).toContainText("Days the account closed overdrawn");
  await expectAccessible(page);
});

test("scoring flags an input outside the training range", async ({ page }) => {
  await signIn(page, "Jana Novák");
  await page.goto("/credit/score");
  await page.getByLabel("Days the account closed overdrawn (days)").fill("120");
  await page.getByRole("button", { name: "Score", exact: true }).click();
  await expect(page.getByText(/you entered 120; capped/)).toBeVisible();
  await page.getByLabel("Days the account closed overdrawn (days)").fill("");
  await page.getByLabel("Share of spending taken in cash (0 to 1)").fill("3");
  await page.getByRole("button", { name: "Score", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("cash share of debits");
});

test("an unknown page says so", async ({ page }) => {
  await signIn(page, "Jana Novák");
  await page.goto("/nowhere");
  await expect(page.getByRole("heading", { name: "Nothing here" })).toBeVisible();
});

test("dark theme keeps contrast", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await signIn(page, "Jana Novák");
  await page.goto("/reconciliation");
  await page.waitForLoadState("networkidle");
  await expectAccessible(page);
});
