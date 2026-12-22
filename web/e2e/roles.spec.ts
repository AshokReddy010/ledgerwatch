import { expect, test } from "@playwright/test";
import { asPerson, signIn } from "./helpers";

test("an analyst sees every region with personal data masked", async ({ page }) => {
  await signIn(page, "Jana Novák");
  await expect(page.getByRole("note")).toContainText("All regions.");
  await expect(page.getByRole("link", { name: "Audit trail" })).toHaveCount(0);
  await page.goto("/accounts/9188");
  await expect(page.getByText("Masked for your role")).toBeVisible();
  await expect(page.getByRole("cell", { name: /\*{5}\d{3}/ }).first()).toBeVisible();
});

test("the regional analyst only ever sees south Moravia", async ({ page }) => {
  await signIn(page, "Petr Dvořák");
  await expect(page.getByRole("note")).toContainText("south Moravia only.");
  await page.goto("/alerts?status=all");
  await expect(page.locator("tbody tr").first()).toBeVisible();
  const regions = await page.locator("tbody tr td:nth-child(4)").allInnerTexts();
  expect(regions.length).toBeGreaterThan(0);
  expect(new Set(regions)).toEqual(new Set(["south Moravia"]));
  await page.goto("/accounts/9188"); // east Bohemia
  await expect(page.getByRole("alert")).toContainText("Account not found");
});

test("compliance sees personal data, and the view is logged", async ({ browser }) => {
  const eva = await asPerson(browser, "Eva Svobodová");
  await eva.goto("/accounts/9188");
  await expect(eva.getByText("Masked for your role")).toHaveCount(0);
  await expect(eva.getByRole("definition").filter({ hasText: /^[FM]$/ })).toBeVisible();
  await eva.goto("/audit");
  await eva.getByRole("button", { name: "Personal-data access" }).click();
  await expect(eva.getByRole("cell", { name: "client, account 9188" }).first()).toBeVisible();
});

test("signing out returns to the sign-in page", async ({ page }) => {
  await signIn(page, "Jana Novák");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in as" })).toBeVisible();
  await page.goto("/alerts");
  await expect(page.getByRole("heading", { name: "Sign in as" })).toBeVisible();
});
