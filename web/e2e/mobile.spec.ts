import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

// Account 173 is in south Moravia, so the regional analyst can open it.
for (const path of ["/", "/alerts", "/reconciliation", "/credit", "/accounts/173"]) {
  test(`${path} fits a phone without sideways scrolling`, async ({ page }) => {
    await signIn(page, "Petr Dvořák");
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });
}
