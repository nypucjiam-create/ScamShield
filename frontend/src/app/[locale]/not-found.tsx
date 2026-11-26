"use client";

import { LinkButton } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

export default function NotFound() {
  const { d, href } = useI18n();
  return (
    <main id="main" className="mx-auto flex min-h-[60dvh] max-w-lg flex-col items-center justify-center gap-4 px-4 text-center">
      <p className="font-display text-5xl font-semibold text-accent">404</p>
      <h1 className="font-display text-2xl font-semibold text-fg">{d.common.notFoundTitle}</h1>
      <p className="text-muted">{d.common.notFoundText}</p>
      <LinkButton href={href("/")}>{d.common.goHome}</LinkButton>
    </main>
  );
}
