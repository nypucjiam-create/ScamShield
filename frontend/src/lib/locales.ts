// Server-safe locale helpers (no "use client"), shared by layouts, metadata and the client i18n provider.
import en, { type Dict } from "@/messages/en";
import ru from "@/messages/ru";
import kk from "@/messages/kk";

export const LOCALES = ["kk", "ru", "en"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "ru";

const DICTS: Record<Locale, Dict> = { en, ru, kk };

export function isLocale(v: string | undefined | null): v is Locale {
  return !!v && (LOCALES as readonly string[]).includes(v);
}

export function getDict(locale: Locale): Dict {
  return DICTS[locale] ?? DICTS[DEFAULT_LOCALE];
}
