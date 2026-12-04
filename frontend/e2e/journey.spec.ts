import { test, expect } from "@playwright/test";
import { register, testUser } from "./helpers";

test.describe.configure({ mode: "serial" });

test("register → URL scan → result → history", async ({ page }) => {
  await register(page, testUser("scan"));
  await page.goto("/en/app/scan/url");
  await page.getByLabel("Link").fill("http://kaspi-bonus-kz.xyz/login");
  await page.getByRole("button", { name: "Check", exact: true }).click();
  const meter = page.getByRole("meter").first();
  await expect(meter).toBeVisible();
  const score = Number(await meter.getAttribute("aria-valuenow"));
  expect(score).toBeGreaterThanOrEqual(61);
  await expect(page.getByText(/Critical|High/).first()).toBeVisible();

  await page.goto("/en/app/scans");
  await expect(page.getByText("kaspi-bonus-kz.xyz").first()).toBeVisible();
});

test("message scan flags an OTP scam in Russian", async ({ page }) => {
  await register(page, testUser("msg"));
  await page.goto("/en/app/scan/message");
  await page
    .getByLabel("Message text")
    .fill("Здравствуйте, это служба безопасности банка. С вашей карты списание. Срочно продиктуйте код из SMS, чтобы отменить операцию.");
  await page.getByRole("button", { name: "Check", exact: true }).click();
  const score = Number(await page.getByRole("meter").first().getAttribute("aria-valuenow"));
  expect(score).toBeGreaterThanOrEqual(61);
});

test("Free → Pro upgrade through the demo checkout", async ({ page }) => {
  test.setTimeout(120_000);
  await register(page, testUser("pay"));
  await page.goto("/en/app/billing");
  await expect(page.getByText(/Checks today: 0 of 5/)).toBeVisible();
  await page.getByRole("button", { name: /Upgrade to Pro/ }).first().click();
  await expect(page).toHaveURL(/\/en\/app\/billing\/checkout\//);
  await expect(page.getByRole("heading", { name: "Demo payment" })).toBeVisible();

  // Card details are checked in the page: too short a number, an expired card, a short CVV.
  await page.getByLabel("Card number").fill("4242 4242 42");
  await page.getByLabel("Expiry date").fill("01/20");
  await page.getByLabel("CVV").fill("12");
  await page.getByRole("button", { name: /^Pay / }).click();
  await expect(page.getByText("A card number has 13 to 19 digits.")).toBeVisible();
  await expect(page.getByText("This card has expired.")).toBeVisible();
  await expect(page.getByText("The CVV has 3 or 4 digits.")).toBeVisible();
  await page.getByLabel("Card number").fill("4242 4242 4242 4242 4242 42");
  await expect(page.getByLabel("Card number")).toHaveValue("4242 4242 4242 4242 424");
  await expect(page.getByText("A card number has at most 19 digits. The extra digits were dropped.")).toBeVisible();

  // The decline test number, then a new attempt by QR.
  await page.getByLabel("Card number").fill("4000 0000 0000 0002");
  await page.getByLabel("Expiry date").fill("12/39");
  await page.getByLabel("CVV").fill("123");
  await page.getByRole("button", { name: /^Pay / }).click();
  const retry = page.getByRole("button", { name: "Try again" });
  await expect(retry).toBeVisible({ timeout: 15_000 });
  await retry.click();
  await page.getByRole("tab", { name: "QR code" }).click();
  await page.getByRole("button", { name: /^Pay / }).click();
  await expect(page.getByText("Payment confirmed")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "Receipt" })).toBeVisible();
  await page.goto("/en/app/billing");
  await expect(page.getByText(/Checks today: 0 of 100/)).toBeVisible();
});

test("create an organization", async ({ page }) => {
  await register(page, testUser("org"));
  await page.goto("/en/app/business");
  await page.getByLabel("Organization name").fill("E2E Test Shop");
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByText("E2E Test Shop").filter({ visible: true }).first()).toBeVisible();
});
