import { test, expect } from "@playwright/test";
import { register, testUser } from "./helpers";
import { sweep } from "./sweep";

// Every screen of the site, in both themes, on desktop and phone: no WCAG A/AA violations, no sideways page scroll.
// Set SHOTS_DIR to also save full-page screenshots for a visual review.

const PUBLIC = ["", "features", "tools", "pricing", "about", "contact", "help", "privacy", "terms", "login", "register", "forgot-password"];
const APP = [
  "app",
  "app/scan/url",
  "app/scan/message",
  "app/scan/file",
  "app/scans",
  "app/reports",
  "app/assistant",
  "app/notifications",
  "app/settings",
  "app/billing",
  "app/business",
  "app/business/team",
  "app/business/api",
];

for (const locale of ["ru", "kk"]) {
  test(`public pages hold up in both themes and sizes: ${locale}`, async ({ page }) => {
    test.setTimeout(600_000);
    await page.goto(`/${locale}`);
    expect(await sweep(page, locale, PUBLIC)).toEqual([]);
  });
}

test("cabinet pages hold up in both themes and sizes", async ({ page }) => {
  test.setTimeout(900_000);
  await register(page, testUser("sweep"));
  await page.goto("/en/app/business");
  await page.getByLabel("Organization name").fill("Sweep Test Shop");
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByText("Sweep Test Shop").filter({ visible: true }).first()).toBeVisible();

  await page.goto("/en/app/scan/message");
  await page
    .getByLabel("Message text")
    .fill("Здравствуйте, это служба безопасности банка. С вашей карты списание. Срочно продиктуйте код из SMS, чтобы отменить операцию.");
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await expect(page.getByRole("meter").first()).toBeVisible();
  await page.goto("/en/app/scans");
  const detail = await page.getByRole("link", { name: /служба безопасности/ }).first().getAttribute("href");
  const detailPath = (detail ?? "").replace(/^\/en\//, "");

  expect(await sweep(page, "ru", [...APP, detailPath])).toEqual([]);
});
