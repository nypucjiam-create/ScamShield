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

test("Free → Pro upgrade through the sandbox checkout", async ({ page }) => {
  await register(page, testUser("pay"));
  await page.goto("/en/app/billing");
  await expect(page.getByText(/Checks today: 0 of 5/)).toBeVisible();
  await page.getByRole("button", { name: /Upgrade to Pro/ }).first().click();
  await expect(page).toHaveURL(/\/en\/app\/billing\/checkout\//);
  await expect(page.getByText("Sandbox payment").first()).toBeVisible();
  await page.getByRole("button", { name: "Simulate successful payment" }).click();
  await expect(page.getByText("Payment confirmed")).toBeVisible();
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
