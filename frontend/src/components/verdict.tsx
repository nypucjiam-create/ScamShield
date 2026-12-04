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

/** Category name with its colour and, when known, the score. */
export function RiskBadge({ category, score, className }: { category: RiskCategory; score?: number; className?: string }) {
  const { d } = useI18n();
  return (
    <span className={cx("inline-flex items-center gap-2 whitespace-nowrap text-sm font-medium", RISK_TEXT[category], className)}>
      <span className={cx("size-2.5 shrink-0 rounded-[3px]", RISK_BG[category])} aria-hidden />
      {d.risk.categories[category]}
      {score !== undefined ? <span className="tabular-nums">{score}</span> : null}
    </span>
  );
}

/** 0 to 100 in five bands with a pointer at the score. `onBand` draws it in the band's own ink. */
export function VerdictScale({
  score,
  category,
  onBand = false,
}: {
  score: number | null;
  category?: RiskCategory;
  onBand?: boolean;
}) {
  const { d } = useI18n();
  const cat = score === null ? null : (category ?? categoryFor(score));
  const pos = score === null ? 0 : Math.min(100, Math.max(0, score));
  return (
    <div
      className={cx("w-full", onBand ? "text-risk-ink" : "text-fg")}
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
      <div className="relative pt-3" aria-hidden>
        {score !== null ? (
          <svg viewBox="0 0 12 8" className="absolute top-0 h-2 w-3 -translate-x-1/2" style={{ left: `${pos}%` }}>
            <path d="M0 0h12L6 8z" fill="currentColor" />
          </svg>
        ) : null}
        <div className="flex h-1.5 w-full gap-0.5">
          {BANDS.map((b) => (
            <div
              key={b.cat}
              className={cx("h-full", onBand ? "bg-current" : RISK_BG[b.cat])}
              style={{ width: `${b.to - b.from + (b.from === 0 ? 0 : 1)}%`, opacity: cat === null || cat === b.cat ? 1 : 0.35 }}
            />
          ))}
        </div>
        <div className="mt-1 flex justify-between text-sm tabular-nums">
          <span>0</span>
          <span>100</span>
        </div>
      </div>
    </div>
  );
}

/** The verdict: a full band in the risk colour. Says what it is, how bad, and that it is no guarantee. */
export function VerdictBand({
  score,
  category,
  level: H = "h2",
  children,
}: {
  score: number;
  category: RiskCategory;
  level?: "h2" | "p";
  children?: React.ReactNode;
}) {
  const { d } = useI18n();
  return (
    <div className={cx("rounded-lg px-5 py-5 text-risk-ink sm:px-7 sm:py-6", RISK_BG[category])}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-2">
        <H className="min-w-0 max-w-[26ch] text-2xl font-semibold leading-tight tracking-tight sm:text-[2rem]">{d.risk.verdicts[category]}</H>
        <p className="text-lg font-semibold tabular-nums">
          {d.risk.categories[category]}, {score}/100
        </p>
      </div>
      <div className="mt-5">
        <VerdictScale score={score} category={category} onBand />
      </div>
      {children}
      <p className="mt-3 max-w-[70ch] text-sm">{d.risk.notGuarantee}</p>
    </div>
  );
}
