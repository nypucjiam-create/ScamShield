import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { test, expect, type Page } from "@playwright/test";
import { register, testUser } from "./helpers";

// The demo admin's password lives only in the gitignored backend/.env.dev-seed.
const ADMIN = "admin@demo.example.com";

function seedPassword(): string | null {
  try {
    const seed = readFileSync(resolve(process.cwd(), "../backend/.env.dev-seed"), "utf8");
    return seed.split(/\r?\n/).find((l) => l.startsWith(`${ADMIN}=`))?.slice(ADMIN.length + 1).trim() ?? null;
  } catch {
    return null;
  }
}

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/en/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

test("sign-in card slides to sign-up and back, keeping the email", async ({ page }) => {
  await page.goto("/en/login?next=%2Fen%2Fapp%2Fscans");
  await page.getByLabel("Email").fill("typed@example.com");
  await page.getByRole("link", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/en\/register\?next=/);
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await expect(page.getByLabel("Email")).toHaveValue("typed@example.com");
  await page.getByRole("link", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/en\/login\?next=/);
  await expect(page.getByLabel("Full name")).toHaveCount(0);
  await expect(page.getByLabel("Email")).toHaveValue("typed@example.com");
});

test("a wrong password is reported on the card", async ({ page }) => {
  await signIn(page, testUser("nobody").email, "not-a-real-password");
  await expect(page.locator(".nd-pane").getByRole("alert")).toBeVisible();
  await expect(page).toHaveURL(/\/en\/login/);
});

test("an ordinary user cannot open the admin panel", async ({ page }) => {
  await register(page, testUser("role"));
  await page.goto("/en/admin");
  await expect(page.getByRole("heading", { name: "You don't have permission for this." })).toBeVisible();
});

test("an administrator grants and removes the admin role", async ({ browser }) => {
  test.setTimeout(120_000);
  const password = seedPassword();
  test.skip(!password, "no local demo admin: run the backend seed first");
  const u = testUser("promote");
  const theirs = await (await browser.newContext()).newPage();
  await register(theirs, u);

  const page = await (await browser.newContext()).newPage();
  await signIn(page, ADMIN, password!);
  await expect(page).toHaveURL(/\/en\/admin/);
  await page.getByRole("button", { name: "Users", exact: true }).click();
  await page.getByPlaceholder("Email").fill(u.email);
  await page.getByRole("button", { name: "Apply" }).click();
  const role = page.getByLabel(`Role: ${u.email}`);

  await role.selectOption("admin");
  await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();
  await expect(role).toHaveValue("user");

  await role.selectOption("admin");
  await page.getByRole("dialog").getByRole("button", { name: "Grant admin" }).click();
  await expect(role).toHaveValue("admin");
  await theirs.goto("/en/admin");
  await expect(theirs.getByRole("heading", { level: 1 })).toContainText("Hello");

  await role.selectOption("user");
  await page.getByRole("dialog").getByRole("button", { name: "Remove admin" }).click();
  await expect(role).toHaveValue("user");
  await theirs.goto("/en/admin");
  await expect(theirs.getByRole("heading", { name: "You don't have permission for this." })).toBeVisible();
});
