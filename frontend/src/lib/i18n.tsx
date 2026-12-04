"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { usePathname, useRouter } from "next/navigation";
import type { Dict } from "@/messages/en";
import { DEFAULT_LOCALE, getDict, isLocale, LOCALES, type Locale } from "./locales";

export { DEFAULT_LOCALE, getDict, isLocale, LOCALES, type Locale };
export const LOCALE_LABELS: Record<Locale, string> = { kk: "Қазақша", ru: "Русский", en: "English" };

/** Replace `{name}` placeholders. Unknown placeholders are left as-is. */
export function fmt(template: string, params?: Record<string, string | number | null | undefined>): string {
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (m, k: string) => {
    const v = params[k];
    return v === undefined || v === null ? m : String(v);
  });
}

/** Resolve a dotted key such as "notifications.payment_succeeded" against the dictionary. */
export function lookup(d: Dict, key: string): string | undefined {
  let cur: unknown = d;
  for (const part of key.split(".")) {
    if (cur && typeof cur === "object" && part in (cur as Record<string, unknown>)) {
      cur = (cur as Record<string, unknown>)[part];
    } else {
      return undefined;
    }
  }
  return typeof cur === "string" ? cur : undefined;
}

const LOCALE_TAG: Record<Locale, string> = { kk: "kk-KZ", ru: "ru-RU", en: "en-GB" };

type I18n = {
  locale: Locale;
  d: Dict;
  t: typeof fmt;
  /** Path inside the current locale, e.g. href("/app") -> "/ru/app". */
  href: (path: string) => string;
  setLocale: (l: Locale) => void;
  date: (v: string | number | Date | null | undefined, withTime?: boolean) => string;
  num: (v: number) => string;
  kzt: (v: number) => string;
};

const Ctx = createContext<I18n | null>(null);

export function I18nProvider({ locale, children }: { locale: Locale; children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();

  const setLocale = useCallback(
    (l: Locale) => {
      document.cookie = `ss_locale=${l}; path=/; max-age=31536000; samesite=lax`;
      const rest = (pathname || "/").replace(/^\/(kk|ru|en)(?=\/|$)/, "");
      router.push(`/${l}${rest || ""}${typeof window !== "undefined" ? window.location.search : ""}`);
    },
    [pathname, router],
  );

  const value = useMemo<I18n>(() => {
    const tag = LOCALE_TAG[locale];
    const nf = new Intl.NumberFormat(tag);
    return {
      locale,
      d: getDict(locale),
      t: fmt,
      href: (p: string) => `/${locale}${p === "/" ? "" : p}`,
      setLocale,
      date: (v, withTime = false) => {
        if (v === null || v === undefined || v === "") return "—";
        const dt = v instanceof Date ? v : new Date(v);
        if (Number.isNaN(dt.getTime())) return "—";
        return dateFormat(locale, {
          day: "numeric",
          month: "short",
          year: "numeric",
          ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
        })(dt);
      },
      num: (v) => nf.format(v),
      kzt: (v) => `${nf.format(v)} ₸`,
    };
  }, [locale, setLocale]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/* Chromium builds without full ICU know no Kazakh month names and print "2026 M12 3",
   so Kazakh dates are put together here from numeric parts and our own names. */
const KK_MONTHS = ["қаңтар", "ақпан", "наурыз", "сәуір", "мамыр", "маусым", "шілде", "тамыз", "қыркүйек", "қазан", "қараша", "желтоқсан"];
const KK_MONTHS_SHORT = ["қаң.", "ақп.", "нау.", "сәу.", "мам.", "мау.", "шіл.", "там.", "қыр.", "қаз.", "қар.", "жел."];
const KK_WEEKDAYS = ["Жс", "Дс", "Сс", "Ср", "Бс", "Жм", "Сб"];

export function dateFormat(locale: Locale, o: Intl.DateTimeFormatOptions): (d: Date) => string {
  if (locale !== "kk") {
    const f = new Intl.DateTimeFormat(LOCALE_TAG[locale], o);
    return (d) => f.format(d);
  }
  const f = new Intl.DateTimeFormat("en-GB", {
    timeZone: o.timeZone,
    year: "numeric",
    month: "numeric",
    day: "numeric",
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  return (d) => {
    const p = Object.fromEntries(f.formatToParts(d).map((x) => [x.type, x.value]));
    const m = Number(p.month) - 1;
    if (o.weekday && !o.day) {
      const wd = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(p.weekday);
      return KK_WEEKDAYS[wd] ?? p.weekday;
    }
    const month = o.month === "long" ? KK_MONTHS[m] : o.month ? KK_MONTHS_SHORT[m] : "";
    const date = o.day ? [String(Number(p.day)), month, o.year ? p.year : ""].filter(Boolean).join(" ") : [month, o.year ? p.year : ""].filter(Boolean).join(" ");
    return o.hour ? `${date}, ${p.hour}:${p.minute}` : date;
  };
}

export function useI18n(): I18n {
  const v = useContext(Ctx);
  if (!v) throw new Error("useI18n must be used inside <I18nProvider>");
  return v;
}
