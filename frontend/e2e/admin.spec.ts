import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { test, expect } from "@playwright/test";
import { sweep } from "./sweep";

// Admin screens, with the local demo admin. The password lives only in the gitignored backend/.env.dev-seed.
const TABS = ["overview", "users", "orgs", "subscriptions", "payments", "audit", "indicators", "settings", "models", "plans"];
const EMAIL = "admin@demo.example.com";

function seedPassword(): string | null {
  try {
    const seed = readFileSync(resolve(process.cwd(), "../backend/.env.dev-seed"), "utf8");
    return seed.split(/\r?\n/).find((l) => l.startsWith(`${EMAIL}=`))?.slice(EMAIL.length + 1).trim() ?? null;
  } catch {
    return null;
  }
}

test("admin pages hold up in both themes and sizes", async ({ page }) => {
  test.setTimeout(900_000);
  const password = seedPassword();
  test.skip(!password, "no local demo admin: run the backend seed first");
  await page.goto("/en/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/en\/(app|admin)/);
  expect(await sweep(page, "ru", TABS.map((t) => `admin?t=${t}#${t}`))).toEqual([]);
});
