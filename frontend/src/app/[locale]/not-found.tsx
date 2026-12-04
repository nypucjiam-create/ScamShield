"use client";

import { LinkButton } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

export default function NotFound() {
  const { d, href } = useI18n();
  return (
    <main id="main" className="mx-auto flex min-h-[70dvh] max-w-xl flex-col items-start justify-center gap-4 px-5">
      <h1 className="text-3xl font-semibold text-fg">{d.common.notFoundTitle}</h1>
      <p className="text-muted">{d.common.notFoundText}</p>
      <LinkButton href={href("/")} className="mt-2">
        {d.common.goHome}
      </LinkButton>
    </main>
  );
}
