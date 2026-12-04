"use client";

import type { Segment } from "@/lib/highlight";
import { useI18n } from "@/lib/i18n";
import { cx } from "./ui";

/**
 * The checked text with numbered marks. Everything is rendered as plain React text: a link
 * inside suspicious content is never turned into a real link.
 * With `idPrefix` each number is a link to the matching row `${idPrefix}-${n}`.
 */
export function AnnotatedText({ segments, idPrefix, className }: { segments: Segment[]; idPrefix?: string; className?: string }) {
  const { d, t } = useI18n();
  return (
    <p className={cx("whitespace-pre-line text-lg leading-[1.9] text-fg [overflow-wrap:anywhere]", className)}>
      {segments.map((s, i) => {
        if (!s.mark) return <span key={i}>{s.text}</span>;
        const { n, tone } = s.mark;
        const delay = { "--mark-delay": `${Math.min(n - 1, 6) * 45}ms` } as React.CSSProperties;
        return (
          <span key={i}>
            <mark className="ss-mark" data-tone={tone} style={delay}>
              {s.text}
            </mark>
            {/* Word joiner: the number stays on the line its mark ends on. */}
            &#8288;
            {idPrefix ? (
              <a
                href={`#${idPrefix}-${n}`}
                aria-label={t(d.result.markLabel, { n })}
                className="relative ml-1 text-sm font-semibold tabular-nums text-fg underline before:absolute before:-inset-x-2 before:-inset-y-2"
              >
                {n}
              </a>
            ) : (
              <span className="ml-1 text-sm font-semibold tabular-nums">{n}</span>
            )}
          </span>
        );
      })}
    </p>
  );
}

/** The number that ties an indicator row to its mark in the text. */
export function MarkNumber({ n, tone }: { n: number; tone: "danger" | "caution" }) {
  return (
    <span
      className="ss-mark !m-0 inline-flex size-7 shrink-0 items-center justify-center !p-0 text-sm font-semibold tabular-nums"
      data-tone={tone}
      aria-hidden
    >
      {n}
    </span>
  );
}
