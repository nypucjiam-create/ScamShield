import type { Metadata, Viewport } from "next";
import { notFound } from "next/navigation";
import { Golos_Text } from "next/font/google";
import { Providers } from "@/components/providers";
import { ThemeInit } from "@/components/theme-init";
import { getDict, isLocale, LOCALES } from "@/lib/locales";
import "../globals.css";

// cyrillic-ext carries the Kazakh letters. Self-hosted by next/font, so the CSP stays 'self'.
const golos = Golos_Text({ subsets: ["latin", "latin-ext", "cyrillic", "cyrillic-ext"], variable: "--font-golos", display: "swap" });

export function generateStaticParams() {
  return LOCALES.map((locale) => ({ locale }));
}

export const dynamicParams = false;

export async function generateMetadata({ params }: LayoutProps<"/[locale]">): Promise<Metadata> {
  const { locale } = await params;
  if (!isLocale(locale)) return {};
  const d = getDict(locale);
  return {
    title: { default: d.meta.title, template: `%s | ${d.common.appName}` },
    description: d.meta.description,
    applicationName: d.common.appName,
    alternates: { languages: Object.fromEntries(LOCALES.map((l) => [l, `/${l}`])) },
  };
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#081210" },
    { media: "(prefers-color-scheme: light)", color: "#e8eeec" },
  ],
};

export default async function LocaleLayout({ children, params }: LayoutProps<"/[locale]">) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return (
    <html lang={locale} data-theme="light" suppressHydrationWarning className={golos.variable}>
      <head>
        <ThemeInit />
      </head>
      <body className="min-h-dvh antialiased" suppressHydrationWarning>
        <Providers locale={locale}>{children}</Providers>
      </body>
    </html>
  );
}
