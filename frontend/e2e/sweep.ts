import type { Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const SIZES = { desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } };

async function audit(page: Page, label: string): Promise<string[]> {
  const problems: string[] = [];
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  if (overflow > 1) problems.push(`${label}: page scrolls sideways by ${overflow}px`);
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  for (const v of axe.violations) problems.push(`${label}: ${v.id} ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
  if (process.env.SHOTS_DIR) await page.screenshot({ path: `${process.env.SHOTS_DIR}/${label.replace(/\W+/g, "-")}.png`, fullPage: true });
  return problems;
}

export async function sweep(page: Page, locale: string, paths: string[]): Promise<string[]> {
  const problems: string[] = [];
  // Entrance animations would be measured half-way through.
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const theme of ["light", "dark"]) {
    await page.evaluate((th) => localStorage.setItem("ss_theme", th), theme);
    for (const [size, viewport] of Object.entries(SIZES)) {
      await page.setViewportSize(viewport);
      for (const p of paths) {
        await page.goto(`/${locale}/${p}`);
        await page.locator("h1").first().waitFor({ timeout: 20_000 });
        await page.waitForLoadState("networkidle");
        problems.push(...(await audit(page, `${locale} ${p || "home"} ${theme} ${size}`)));
      }
    }
  }
  return problems;
}
