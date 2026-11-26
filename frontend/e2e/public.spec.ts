import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

for (const locale of ["kk", "ru", "en"] as const) {
  test(`landing renders in ${locale}`, async ({ page }) => {
    const res = await page.goto(`/${locale}`);
    expect(res?.status()).toBe(200);
    await expect(page.locator("html")).toHaveAttribute("lang", locale);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });
}

test("unknown locale returns 404", async ({ page }) => {
  const res = await page.goto("/de");
  expect(res?.status()).toBe(404);
});

test("protected app route sends a guest to login", async ({ page }) => {
  await page.goto("/en/app/scans");
  await expect(page).toHaveURL(/\/en\/login\?next=/);
});

test("pricing page shows KZT plans", async ({ page }) => {
  await page.goto("/en/pricing");
  await expect(page.getByText(/\b2[,\s  ]?990\b/).first()).toBeVisible();
  await expect(page.getByText(/19[,\s  ]?990/).first()).toBeVisible();
});

for (const path of ["/en", "/en/pricing", "/en/login", "/en/register"]) {
  test(`no serious axe violations on ${path}`, async ({ page }) => {
    await page.goto(path);
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(800); // let entrance transitions settle before measuring contrast
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    const bad = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    expect(bad.map((v) => `${v.id}: ${v.nodes.length}`)).toEqual([]);
  });
}
