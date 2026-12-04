"use client";

import { useLayoutEffect } from "react";

/** Stored choice, else OS preference, else light. Self-contained: its source is also the inline script. */
function applyTheme() {
  let theme: string | null = "light";
  try {
    theme = localStorage.getItem("ss_theme");
    if (theme !== "light" && theme !== "dark") theme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  } catch {
    /* private mode */
  }
  document.documentElement.dataset.theme = theme ?? "light";
}

const SCRIPT = `(${applyTheme.toString()})()`;

/**
 * The script runs before the first paint. The effect covers a change of language: the root layout is mounted anew and
 * React puts the server's data-theme back on <html>. React warns about scripts it renders in the browser, hence the type.
 */
export function ThemeInit() {
  useLayoutEffect(applyTheme, []);
  return <script type={typeof window === "undefined" ? "text/javascript" : "text/plain"} suppressHydrationWarning dangerouslySetInnerHTML={{ __html: SCRIPT }} />;
}
