import { NextResponse, type NextRequest } from "next/server";

const LOCALES = ["kk", "ru", "en"] as const;
const DEFAULT_LOCALE = "ru";

function pickLocale(req: NextRequest): string {
  const saved = req.cookies.get("ss_locale")?.value;
  if (saved && (LOCALES as readonly string[]).includes(saved)) return saved;
  const header = req.headers.get("accept-language") ?? "";
  for (const part of header.split(",")) {
    const tag = part.split(";")[0].trim().slice(0, 2).toLowerCase();
    if ((LOCALES as readonly string[]).includes(tag)) return tag;
  }
  return DEFAULT_LOCALE;
}

/** Redirect locale-less paths ("/pricing") to a localized one ("/ru/pricing"). */
export function proxy(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  const first = pathname.split("/")[1];
  if ((LOCALES as readonly string[]).includes(first)) return NextResponse.next();
  const url = req.nextUrl.clone();
  url.pathname = `/${pickLocale(req)}${pathname === "/" ? "" : pathname}`;
  url.search = search;
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!api|_next|favicon.ico|.*\.[a-zA-Z0-9]+$).*)"],
};
