"use client";

import type { RiskCategory } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { cx } from "./ui";

export const BANDS: { cat: RiskCategory; from: number; to: number }[] = [
  { cat: "low", from: 0, to: 20 },
  { cat: "moderate", from: 21, to: 40 },
  { cat: "suspicious", from: 41, to: 60 },
  { cat: "high", from: 61, to: 80 },
  { cat: "critical", from: 81, to: 100 },
];

export const RISK_BG: Record<RiskCategory, string> = {
  low: "bg-risk-low",
  moderate: "bg-risk-moderate",
  suspicious: "bg-risk-suspicious",
  high: "bg-risk-high",
  critical: "bg-risk-critical",
};
export const RISK_TEXT: Record<RiskCategory, string> = {
  low: "text-risk-low",
  moderate: "text-risk-moderate",
  suspicious: "text-risk-suspicious",
  high: "text-risk-high",
  critical: "text-risk-critical",
};
export const RISK_VAR: Record<RiskCategory, string> = {
  low: "var(--risk-low)",
  moderate: "var(--risk-moderate)",
  suspicious: "var(--risk-suspicious)",
  high: "var(--risk-high)",
  critical: "var(--risk-critical)",
};

export function categoryFor(score: number): RiskCategory {
  return (BANDS.find((b) => score <= b.to) ?? BANDS[BANDS.length - 1]).cat;
}

/** Small pill: coloured dot + category name (+ optional score). */
export function RiskBadge({ category, score, className }: { category: RiskCategory; score?: number; className?: string }) {
  const { d } = useI18n();
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border border-line bg-surface-2 px-2 py-0.5 text-xs font-medium text-fg",
        className,
      )}
    >
      <span className={cx("size-2 rounded-full", RISK_BG[category])} aria-hidden />
      {d.risk.categories[category]}
      {score !== undefined ? <span className="tabular-nums text-muted">{score}</span> : null}
    </span>
  );
}

/**
 * The VerdictScale: a 0–100 bar split into the five risk bands, with a marker that
 * slides to the score. Bands outside the result's band are dimmed so the verdict reads first.
 */
export function VerdictScale({
  score,
  category,
  size = "lg",
  animate = true,
}: {
  score: number | null;
  category?: RiskCategory;
  size?: "sm" | "lg";
  animate?: boolean;
}) {
  const { d } = useI18n();
  const cat = score === null ? null : (category ?? categoryFor(score));
  const pos = score === null ? 0 : Math.min(100, Math.max(0, score));
  const h = size === "lg" ? "h-3" : "h-2";
  return (
    <div className="w-full">
      <div
        className="relative"
        {...(score === null
          ? { role: "img", "aria-label": d.risk.scale }
          : {
              role: "meter",
              "aria-label": d.risk.scale,
              "aria-valuemin": 0,
              "aria-valuemax": 100,
              "aria-valuenow": score,
              "aria-valuetext": cat ? `${score}/100, ${d.risk.categories[cat]}` : undefined,
            })}
      >
        <div className={cx("flex w-full gap-[3px] overflow-hidden rounded-full", h)}>
          {BANDS.map((b) => (
            <div
              key={b.cat}
              className={cx(
                "h-full transition-opacity duration-500",
                RISK_BG[b.cat],
                cat === null ? "opacity-25" : cat === b.cat ? "opacity-100" : "opacity-25",
              )}
              style={{ width: `${b.to - b.from + (b.from === 0 ? 0 : 1)}%` }}
            />
          ))}
        </div>
        {score !== null ? (
          <div
            key={`${score}`}
            className={cx("absolute top-1/2 -translate-x-1/2 -translate-y-1/2", animate && "verdict-marker")}
            style={{ left: `${pos}%` }}
            aria-hidden
          >
            <div
              className={cx(
                "rounded-full border-[3px] border-bg shadow-panel",
                size === "lg" ? "size-6" : "size-4",
              )}
              style={{ background: cat ? RISK_VAR[cat] : undefined }}
            />
          </div>
        ) : null}
      </div>
      {size === "lg" ? (
        <div className="mt-2 grid grid-cols-5 gap-[3px] text-[11px] text-muted">
          {BANDS.map((b) => (
            <span key={b.cat} className={cx("truncate", cat === b.cat && "font-medium text-fg")}>
              {b.from}–{b.to}
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}

/** Big score + verdict heading used at the top of every result. */
export function VerdictHeadline({ score, category }: { score: number; category: RiskCategory }) {
  const { d } = useI18n();
  return (
    <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
      <div className="flex items-baseline gap-1.5">
        <span className={cx("font-display text-6xl font-semibold leading-none tabular-nums", RISK_TEXT[category])}>
          {score}
        </span>
        <span className="text-lg text-muted">/100</span>
      </div>
      <div className="min-w-0 flex-1 pb-1">
        <p className={cx("text-sm font-medium", RISK_TEXT[category])}>
          {d.risk.score}: {d.risk.categories[category]}
        </p>
        <p className="mt-0.5 text-lg font-semibold leading-snug text-fg">{d.risk.verdicts[category]}</p>
      </div>
    </div>
  );
}
