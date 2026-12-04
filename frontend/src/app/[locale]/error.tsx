"use client";

import { Button, LinkButton } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

export default function ErrorPage({ retry }: { error: Error & { digest?: string }; retry: () => void }) {
  const { d, href } = useI18n();
  return (
    <main id="main" className="mx-auto flex min-h-[70dvh] max-w-xl flex-col items-start justify-center gap-4 px-5">
      <h1 className="text-3xl font-semibold text-fg">{d.common.errorTitle}</h1>
      <p className="text-muted">{d.errors.generic}</p>
      <div className="mt-2 flex flex-wrap gap-3">
        <Button onClick={() => retry()}>{d.common.retry}</Button>
        <LinkButton href={href("/")} variant="secondary">
          {d.common.goHome}
        </LinkButton>
      </div>
    </main>
  );
}
