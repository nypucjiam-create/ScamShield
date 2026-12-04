import { test, expect } from "@playwright/test";

test.use({ colorScheme: "light" });

test("day and night switch by click and by arrow keys and are remembered", async ({ page }) => {
  await page.goto("/en/login");
  const html = page.locator("html");
  const moods = page.getByRole("radiogroup", { name: "Theme" });
  await expect(moods.getByRole("radio")).toHaveCount(2);
  await expect(html).toHaveAttribute("data-theme", "light");
  await moods.getByRole("radio", { name: "Dark" }).click();
  await expect(html).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", "dark");
  await expect(moods.getByRole("radio", { name: "Dark" })).toBeChecked();
  await moods.getByRole("radio", { name: "Dark" }).focus();
  await page.keyboard.press("ArrowLeft");
  await expect(html).toHaveAttribute("data-theme", "light");
  await expect(moods.getByRole("radio", { name: "Light" })).toBeFocused();
});

test("a change of language keeps the theme and logs no errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !m.text().includes("Failed to load resource")) errors.push(m.text());
  });
  await page.goto("/en/login");
  await page.getByRole("radio", { name: "Dark" }).click();
  await page.getByLabel("Language").selectOption("ru");
  await expect(page).toHaveURL(/\/ru\/login/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Вход");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("lang", "ru");
  expect(errors).toEqual([]);
});

test("a removed theme saved earlier falls back to the system one", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("ss_theme", "dusk"));
  await page.goto("/en/login");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});
