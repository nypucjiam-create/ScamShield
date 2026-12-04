"use client";

import { useState } from "react";
import type { RiskCategory } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { RISK_BG } from "./verdict";
import { cx } from "./ui";

/** Daily activity: total scans as columns, high-risk portion overlaid. Hover/focus shows the exact values. */
export function ActivityChart({ series }: { series: { date: string; scans: number; high_risk?: number }[] }) {
  const { d, date } = useI18n();
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...series.map((s) => s.scans));
  const W = 640;
  const H = 160;
  const gap = 3;
  const bw = series.length ? (W - gap * (series.length - 1)) / series.length : W;
  const active = hover !== null ? series[hover] : null;
  return (
    <div>
      <div className="mb-3 flex min-h-6 flex-wrap items-center gap-x-4 text-sm text-muted">
        {active ? (
          <span className="tabular-nums text-fg">
            {date(active.date)}: {active.scans}, {d.dashboard.highRisk.toLowerCase()} {active.high_risk ?? 0}
          </span>
        ) : (
          <>
            <span className="inline-flex items-center gap-1.5">
              <span className="size-2 rounded-sm bg-accent/50" aria-hidden />
              {d.dashboard.scans}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="size-2 rounded-sm bg-risk-high" aria-hidden />
              {d.dashboard.highRisk}
            </span>
          </>
        )}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-40 w-full" preserveAspectRatio="none" role="img" aria-label={d.dashboard.activity}>
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1={0} x2={W} y1={H * f} y2={H * f} stroke="var(--border)" strokeWidth={1} vectorEffect="non-scaling-stroke" />
        ))}
        {series.map((s, i) => {
          const h = (s.scans / max) * (H - 4);
          const hr = ((s.high_risk ?? 0) / max) * (H - 4);
          const x = i * (bw + gap);
          return (
            <g key={s.date} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <rect x={x} y={0} width={bw} height={H} fill="transparent" />
              <rect className="ss-grow-y" style={{ "--i": i } as React.CSSProperties} x={x} y={H - h} width={bw} height={h} rx={2} fill="var(--accent)" opacity={hover === i ? 0.75 : 0.45} />
              {hr > 0 ? <rect className="ss-grow-y" style={{ "--i": i + 8 } as React.CSSProperties} x={x} y={H - hr} width={bw} height={hr} rx={2} fill="var(--risk-high)" /> : null}
            </g>
          );
        })}
      </svg>
      <ul className="sr-only">
        {series
          .filter((s) => s.scans > 0)
          .map((s) => (
            <li key={s.date}>
              {date(s.date)}: {s.scans}, {d.dashboard.highRisk.toLowerCase()} {s.high_risk ?? 0}
            </li>
          ))}
      </ul>
      <div className="mt-1.5 flex justify-between text-sm text-muted">
        <span>{series[0] ? date(series[0].date) : ""}</span>
        <span>{series.length ? date(series[series.length - 1].date) : ""}</span>
      </div>
    </div>
  );
}

/** One horizontal stacked bar for the risk category mix, with a stacked legend (count and share) underneath. */
export function CategoryMix({ counts }: { counts: Record<RiskCategory, number> }) {
  const { d } = useI18n();
  const cats = Object.keys(d.risk.categories) as RiskCategory[];
  const total = cats.reduce((a, c) => a + (counts[c] ?? 0), 0);
  return (
    <div>
      <div className="ss-grow-x flex h-3 w-full gap-[2px] overflow-hidden rounded-full bg-surface-2">
        {total
          ? cats.map((c) =>
              counts[c] ? <div key={c} className={RISK_BG[c]} style={{ width: `${(counts[c] / total) * 100}%` }} title={`${d.risk.categories[c]}: ${counts[c]}`} /> : null,
            )
          : null}
      </div>
      <ul className="mt-4 space-y-2 text-sm">
        {cats.map((c) => {
          const n = counts[c] ?? 0;
          return (
            <li key={c} className="grid grid-cols-[0.75rem_1fr_auto_3rem] items-center gap-2.5">
              <span className={cx("size-3 rounded-sm", RISK_BG[c])} aria-hidden />
              <span className="text-muted">{d.risk.categories[c]}</span>
              <span className="tabular-nums text-fg">{n}</span>
              <span className="text-right tabular-nums text-muted">{total ? Math.round((n / total) * 100) : 0}%</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Simple labelled horizontal bars (by scan type, top indicators). */
export function HBars({ rows }: { rows: { label: string; value: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-2.5">
      {rows.map((r, i) => (
        <li key={r.label} className="grid grid-cols-[minmax(0,9rem)_1fr_2.5rem] items-center gap-3 text-sm">
          <span className="truncate text-muted" title={r.label}>
            {r.label}
          </span>
          <span className="h-2 overflow-hidden rounded-full bg-surface-2">
            <span className="ss-grow-x block h-full rounded-full bg-accent" style={{ width: `${(r.value / max) * 100}%`, "--i": i } as React.CSSProperties} />
          </span>
          <span className="text-right tabular-nums text-fg">{r.value}</span>
        </li>
      ))}
    </ul>
  );
}
