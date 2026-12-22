import { expect, test } from "@playwright/test";
import { asPerson } from "./helpers";

test("an escalated case needs a second compliance officer to report it", async ({ browser }) => {
  const jana = await asPerson(browser, "Jana Novák");
  await jana.goto("/alerts?scenario=structuring");
  await jana.locator("tbody tr").first().click();
  await expect(jana.getByRole("heading", { name: /^Structuring on account/ })).toBeVisible();
  const url = jana.url();

  await jana.getByRole("button", { name: "Claim" }).click();
  await expect(jana.getByRole("status")).toHaveText("Case claimed.");
  await jana.getByRole("button", { name: "Escalate to compliance" }).click();
  await jana.locator("textarea").fill("short");
  await expect(jana.getByRole("button", { name: "Escalate to compliance" })).toBeDisabled();
  await jana.locator("textarea").fill("Three cash deposits just under 50,000 CZK in one week; no business on file.");
  await jana.getByRole("button", { name: "Escalate to compliance" }).click();
  await expect(jana.getByRole("status")).toHaveText("Case escalated.");

  const eva = await asPerson(browser, "Eva Svobodová");
  await expect(eva.getByRole("link", { name: /Escalations awaiting your decision\s*1/ })).toBeVisible();
  await eva.goto(url);
  await expect(eva.getByRole("button", { name: "File suspicious activity report" })).toBeVisible();

  const tomas = await asPerson(browser, "Tomáš Černý");
  await tomas.goto(url);
  await tomas.getByRole("button", { name: "File suspicious activity report" }).click();
  await tomas.locator("textarea").fill("Consistent with structuring below the cash reporting line; reported to the FAU.");
  await tomas.getByRole("button", { name: "File suspicious activity report" }).click();
  await expect(tomas.getByRole("status")).toHaveText("Case reported.");
  await expect(tomas.getByRole("list").filter({ hasText: "claimed it" })).toContainText("Tomáš Černý reported it");

  await eva.goto("/audit");
  await expect(eva.getByRole("row").filter({ hasText: "Tomáš Černý" })).toContainText("reported");
});

test("two analysts cannot both take the same alert", async ({ browser }) => {
  const jana = await asPerson(browser, "Jana Novák");
  const petr = await asPerson(browser, "Petr Dvořák");
  await petr.goto("/alerts?status=open");
  await petr.locator("tbody tr").first().click();
  const url = petr.url();
  await jana.goto(url); // both have it open as unclaimed
  await expect(jana.getByRole("button", { name: "Claim" })).toBeVisible();
  await petr.getByRole("button", { name: "Claim" }).click();
  await expect(petr.getByRole("status")).toHaveText("Case claimed.");
  await jana.getByRole("button", { name: "Claim" }).click();
  await expect(jana.getByRole("alert")).toContainText("Someone else changed this case");
  await expect(jana.getByText("Petr Dvořák is working this case.")).toBeVisible();
});
