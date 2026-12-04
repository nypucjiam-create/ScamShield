import { expect, type Page } from "@playwright/test";

/** A fresh, unique test account per call. Values are throwaway test data, never real credentials. */
export function testUser(tag: string) {
  const id = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  return { email: `e2e-${tag}-${id}@example.com`, password: `E2e-test-${id}-Pw!`, name: `E2E ${tag}` };
}

export async function register(page: Page, u: ReturnType<typeof testUser>) {
  await page.goto("/en/register");
  await page.getByLabel("Full name").fill(u.name);
  await page.getByLabel("Email").fill(u.email);
  await page.getByLabel("Password", { exact: true }).fill(u.password);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();
  // The first sign-up of a run lands on /en/app while the dev server is still compiling it: allow for that.
  await expect(page).toHaveURL(/\/en\/app(\/|$|\?)/, { timeout: 30_000 });
}
