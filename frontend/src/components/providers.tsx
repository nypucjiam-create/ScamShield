"use client";

import { I18nProvider } from "@/lib/i18n";
import type { Locale } from "@/lib/locales";
import { SessionProvider } from "@/lib/session";

export function Providers({ locale, children }: { locale: Locale; children: React.ReactNode }) {
  return (
    <I18nProvider locale={locale}>
      <SessionProvider>{children}</SessionProvider>
    </I18nProvider>
  );
}
