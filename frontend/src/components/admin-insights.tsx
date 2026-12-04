"use client";

import { useState } from "react";
import { Building2 } from "lucide-react";
import { dateFormat, LOCALE_LABELS, useI18n, type Locale } from "@/lib/i18n";
import { ErrorBox, LoadingBlock } from "./ui";

export type Insights = {
  audience: {
    total: number;
    active_7d: number;
    active_30d: number;
    verified: number;
    disabled: number;
    demo: number;
    never_signed_in: number;
  };
  locales: Record<string, number>;
  plans: Record<string, number>;
  growth: {
    month: string;
    registrations: number;
    users: number;
    scans: number;
    revenue_kzt: number;
  }[];
  heatmap: number[][];
  scan_types: { type: string; total: number; high: number }[];
  top_orgs: {
    id: string;
    name: string;
    industry: string | null;
    is_demo: boolean;
    members: number;
    scans: number;
    plan: string;
  }[];
};

const idx = (i: number) => ({ "--i": i }) as React.CSSProperties;
const utc = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`);

/* ------------------------------------------------------------------ growth */

type Metric = "users" | "scans" | "revenue_kzt";
const W = 640;
const H = 220;
const PAD = { l: 8, r: 8, t: 16, b: 28 };

function Growth({ rows }: { rows: Insights["growth"] }) {
  const { d, locale, num, kzt } = useI18n();
  const [metric, setMetric] = useState<Metric>("users");
  const [hover, setHover] = useState<number | null>(null);
  const month = dateFormat(locale, { month: "short", timeZone: "UTC" });
  const monthLong = dateFormat(locale, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
  const fmt = metric === "revenue_kzt" ? kzt : num;
  const labels: Record<Metric, string> = {
    users: d.admin.ins.mUsers,
    scans: d.admin.ins.mScans,
    revenue_kzt: d.admin.ins.mRevenue,
  };
  const colour: Record<Metric, string> = {
    users: "var(--brand)",
    scans: "var(--accent)",
    revenue_kzt: "var(--sun)",
  };
  const vals = rows.map((r) => r[metric]);
  const top = Math.max(1, ...vals);
  const max = top * 1.12;
  const step = (W - PAD.l - PAD.r) / Math.max(1, rows.length - 1);
  const x = (i: number) => PAD.l + i * step;
  const y = (v: number) => PAD.t + (H - PAD.t - PAD.b) * (1 - v / max);
  const line = vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
  const area = `${line}L${x(rows.length - 1)} ${H - PAD.b}L${x(0)} ${H - PAD.b}Z`;
  const last = vals[vals.length - 1] ?? 0;
  const h = hover ?? rows.length - 1;
  return (
    <section className="adm-card adm-in" style={idx(0)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="adm-h">{d.admin.ins.growth}</h2>
          <p className="adm-sub">{d.admin.ins.growthSub}</p>
        </div>
        <div className="adm-toggle" role="group" aria-label={d.admin.ins.growth}>
          {(Object.keys(labels) as Metric[]).map((m) => (
            <button key={m} type="button" aria-pressed={metric === m} onClick={() => setMetric(m)}>
              {labels[m]}
            </button>
          ))}
        </div>
      </div>
      <p className="mt-4">
        <span className="adm-big tabular-nums">{fmt(last)}</span> <span className="text-muted">{labels[metric].toLowerCase()}</span>
      </p>
      <div className="adm-chart mt-3" onMouseLeave={() => setHover(null)}>
        <svg key={metric} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${d.admin.ins.growth}: ${labels[metric]}`}>
          <defs>
            <linearGradient id="adm-area" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={colour[metric]} stopOpacity="0.32" />
              <stop offset="1" stopColor={colour[metric]} stopOpacity="0" />
            </linearGradient>
          </defs>
          {[0.25, 0.5, 0.75, 1].map((f) => (
            <line key={f} className="adm-grid-line" x1={PAD.l} x2={W - PAD.r} y1={y(top * f)} y2={y(top * f)} />
          ))}
          <path className="adm-fade" d={area} fill="url(#adm-area)" />
          <path className="adm-draw" d={line} pathLength={1} fill="none" stroke={colour[metric]} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
          <line x1={x(h)} x2={x(h)} y1={PAD.t} y2={H - PAD.b} stroke="var(--border-strong)" strokeDasharray="2 4" />
          <circle cx={x(h)} cy={y(vals[h] ?? 0)} r="5" fill="var(--surface)" stroke={colour[metric]} strokeWidth="2.5" />
          {rows.map((r, i) => (
            <text key={r.month} className="adm-axis" x={x(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === rows.length - 1 ? "end" : "middle"}>
              {(rows.length - 1 - i) % 2 === 0 ? month(utc(r.month)) : ""}
            </text>
          ))}
          {rows.map((r, i) => (
            <rect key={r.month} className="adm-hit" x={x(i) - step / 2} y={0} width={step} height={H} onMouseEnter={() => setHover(i)} />
          ))}
        </svg>
        {hover !== null ? (
          <div
            className="adm-tipbox"
            style={{
              left: `${(x(hover) / W) * 100}%`,
              top: `${(y(vals[hover]) / H) * 100}%`,
            }}
          >
            <b className="block first-letter:uppercase">{monthLong(utc(rows[hover].month))}</b>
            {fmt(vals[hover])} {labels[metric].toLowerCase()}
            {metric === "users" ? (
              <span className="block opacity-75">
                +{num(rows[hover].registrations)} {d.admin.ins.regs}
              </span>
            ) : null}
          </div>
        ) : null}
      </div>
      <div className="sr-only">
        <table>
          <caption>{d.admin.ins.table}</caption>
          <thead>
            <tr>
              <th scope="col" />
              <th scope="col">{d.admin.ins.mUsers}</th>
              <th scope="col">{d.admin.ins.mScans}</th>
              <th scope="col">{d.admin.ins.mRevenue}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.month}>
                <th scope="row">{monthLong(utc(r.month))}</th>
                <td>{num(r.users)}</td>
                <td>{num(r.scans)}</td>
                <td>{kzt(r.revenue_kzt)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ audience */

const PLAN_TONE: Record<string, string> = {
  free: "var(--border-strong)",
  pro: "var(--sun)",
  business: "var(--accent)",
};

function Audience({ data }: { data: Insights }) {
  const { d, num } = useI18n();
  const a = data.audience;
  const share = (n: number) => (a.total ? n / a.total : 0);
  const pct = (n: number) => `${Math.round(share(n) * 100)}%`;
  const langs = Object.entries(data.locales).sort((p, q) => q[1] - p[1]);
  const plans = Object.entries(data.plans).filter(([, v]) => v > 0);
  const planName = (k: string) => (k === "free" ? d.admin.ins.free : k.charAt(0).toUpperCase() + k.slice(1));
  return (
    <section className="adm-card adm-in flex flex-col gap-5" style={idx(1)}>
      <h2 className="adm-h">{d.admin.ins.audience}</h2>
      <div className="grid gap-3 min-[26rem]:grid-cols-2">
        {[
          { n: a.active_30d, l: d.admin.ins.active30, c: "var(--brand)" },
          { n: a.verified, l: d.admin.ins.verified, c: "var(--sun)" },
        ].map((r) => (
          <div key={r.l} className="flex min-w-0 items-center gap-3">
            <span className="adm-ring" style={{ "--p": share(r.n), "--c": r.c } as React.CSSProperties} data-label={pct(r.n)} aria-hidden />
            <p className="min-w-0 text-sm leading-snug">
              <b className="block text-base font-semibold tabular-nums">{num(r.n)}</b>
              <span className="text-muted">{r.l}</span>
            </p>
          </div>
        ))}
      </div>
      <p className="text-sm text-muted">
        {d.admin.ins.never}: <b className="font-semibold text-fg tabular-nums">{num(a.never_signed_in)}</b>
      </p>
      <div>
        <h3 className="mb-2 text-sm font-medium">{d.admin.ins.languages}</h3>
        <ul className="space-y-2">
          {langs.map(([k, v], i) => (
            <li key={k} className="grid grid-cols-[6rem_minmax(0,1fr)_3rem] items-center gap-3 text-sm">
              <span className="truncate">{LOCALE_LABELS[k as Locale] ?? k}</span>
              <span className="adm-hbar">
                <span
                  style={{
                    ...idx(i),
                    width: `${share(v) * 100}%`,
                    background: "var(--brand)",
                  }}
                />
              </span>
              <span className="text-right tabular-nums text-muted">{pct(v)}</span>
            </li>
          ))}
        </ul>
      </div>
      <div>
        <h3 className="mb-2 text-sm font-medium">{d.admin.ins.plans}</h3>
        <div className="adm-hbar h-3" aria-hidden>
          {plans.map(([k, v], i) => (
            <span
              key={k}
              style={{
                ...idx(i),
                flex: `${Math.max(v, a.total * 0.015)} 1 0`,
                background: PLAN_TONE[k] ?? "var(--brand)",
              }}
            />
          ))}
        </div>
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {plans.map(([k, v]) => (
            <li key={k} className="flex items-center gap-1.5">
              <span className="size-2.5 rounded-full" style={{ background: PLAN_TONE[k] ?? "var(--brand)" }} aria-hidden />
              <span className="text-muted">{planName(k)}</span>
              <span className="font-medium tabular-nums">{num(v)}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ rhythm */

function Rhythm({ heat }: { heat: number[][] }) {
  const { d, t, locale, num } = useI18n();
  const wd = dateFormat(locale, { weekday: "short", timeZone: "UTC" });
  // 2024-01-01 was a Monday; the API sends ISO weekdays, Monday first.
  const days = Array.from({ length: 7 }, (_, i) => wd(new Date(Date.UTC(2024, 0, 1 + i))));
  // Square root, so one busy hour does not wash out the rest.
  const max = Math.max(1, ...heat.flat());
  let peak = { d: 0, h: 0, n: 0 };
  heat.forEach((row, di) =>
    row.forEach((n, h) => {
      if (n > peak.n) peak = { d: di, h, n };
    }),
  );
  const [at, setAt] = useState<{ d: number; h: number } | null>(null);
  const hh = (h: number) => String(h).padStart(2, "0");
  const readout = at
    ? t(d.admin.ins.cell, {
        day: days[at.d],
        hour: hh(at.h),
        n: num(heat[at.d][at.h]),
      })
    : peak.n > 0
      ? t(d.admin.ins.peak, { day: days[peak.d], hour: hh(peak.h) })
      : d.admin.ins.empty;
  return (
    <section className="adm-card adm-in" style={idx(2)}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="adm-h">{d.admin.ins.rhythm}</h2>
          <p className="adm-sub">{d.admin.ins.rhythmSub}</p>
        </div>
        <div className="flex items-center gap-2 text-xs text-muted" aria-hidden>
          {d.admin.ins.less}
          <span className="adm-heat-scale">
            {[0.08, 0.3, 0.55, 0.8, 1].map((v) => (
              <i key={v} style={{ "--v": v } as React.CSSProperties} />
            ))}
          </span>
          {d.admin.ins.more}
        </div>
      </div>
      <div className="mt-5 overflow-x-auto rounded-lg pb-1 focus-visible:outline-2 focus-visible:outline-[var(--brand)]" tabIndex={0} role="region" aria-label={d.admin.ins.rhythm}>
        <div className="adm-heat min-w-[34rem]" onMouseLeave={() => setAt(null)} aria-hidden>
          {heat.map((row, di) => (
            <div key={di} className="contents">
              <span className="text-xs text-muted first-letter:uppercase">{days[di]}</span>
              {row.map((n, h) => (
                <span
                  key={h}
                  className="adm-heat-cell"
                  style={
                    {
                      "--v": n ? 0.14 + Math.sqrt(n / max) * 0.86 : 0,
                    } as React.CSSProperties
                  }
                  onMouseEnter={() => setAt({ d: di, h })}
                />
              ))}
            </div>
          ))}
          <span />
          {Array.from({ length: 24 }, (_, h) => (
            <span key={h} className="text-[11px] text-muted">
              {h % 6 === 0 ? `${hh(h)}:00` : ""}
            </span>
          ))}
        </div>
      </div>
      <p className="mt-3 text-sm font-medium first-letter:uppercase" aria-live="polite">
        {readout}
      </p>
      <div className="sr-only">
        <table>
          <caption>{d.admin.ins.rhythm}</caption>
          <tbody>
            {heat.map((row, di) => (
              <tr key={di}>
                <th scope="row">{days[di]}</th>
                {row.map((n, h) => (
                  <td key={h}>
                    {hh(h)}:00 – {num(n)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ types and orgs */

function Types({ rows }: { rows: Insights["scan_types"] }) {
  const { d, t, num } = useI18n();
  const names = d.scanTypes as Record<string, { name: string }>;
  const max = Math.max(1, ...rows.map((r) => r.total));
  return (
    <section className="adm-card adm-in" style={idx(3)}>
      <h2 className="adm-h">{d.admin.ins.types}</h2>
      <p className="adm-sub">{d.admin.ins.typesSub}</p>
      {rows.length === 0 ? <p className="mt-4 text-muted">{d.admin.ins.empty}</p> : null}
      <ul className="mt-5 space-y-4">
        {rows.map((r, i) => (
          <li key={r.type}>
            <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
              <span className="font-medium">{names[r.type]?.name ?? r.type}</span>
              <span className="tabular-nums">
                {num(r.total)}{" "}
                <span className="text-muted">
                  (
                  {t(d.admin.ins.highShare, {
                    pct: r.total ? Math.round((r.high / r.total) * 100) : 0,
                  })}
                  )
                </span>
              </span>
            </div>
            <div className="adm-hbar h-2.5" style={{ width: `${Math.max(4, (r.total / max) * 100)}%` }} aria-hidden>
              {r.high ? (
                <span
                  style={{
                    ...idx(i),
                    flex: `${r.high} 1 0`,
                    background: "var(--accent)",
                  }}
                />
              ) : null}
              {r.total - r.high ? (
                <span
                  style={{
                    ...idx(i),
                    flex: `${r.total - r.high} 1 0`,
                    background: "var(--brand-soft)",
                  }}
                />
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Orgs({ rows }: { rows: Insights["top_orgs"] }) {
  const { d, t, num } = useI18n();
  return (
    <section className="adm-card adm-in" style={idx(4)}>
      <h2 className="adm-h">{d.admin.ins.orgs}</h2>
      <p className="adm-sub">{d.admin.ins.orgsSub}</p>
      {rows.length === 0 ? <p className="mt-4 text-muted">{d.admin.ins.empty}</p> : null}
      <ol className="mt-3">
        {rows.map((o, i) => (
          <li key={o.id} className="adm-rank adm-in" style={idx(i)}>
            <span className="adm-rank-n">{i + 1}</span>
            <div className="min-w-0">
              <p className="flex items-center gap-2 font-medium">
                <Building2 className="size-4 shrink-0 text-muted" aria-hidden />
                <span className="truncate">{o.name}</span>
              </p>
              <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-sm text-muted">
                {o.industry ? <span>{o.industry}</span> : null}
              </p>
            </div>
            <div className="text-right text-sm">
              <span className="adm-chip" data-tone={o.plan === "free" ? undefined : o.plan}>
                {o.plan === "free" ? d.admin.ins.free : o.plan.charAt(0).toUpperCase() + o.plan.slice(1)}
              </span>
              <p className="mt-1 tabular-nums text-muted">{t(d.admin.ins.membersN, { n: num(o.members) })}</p>
              <p className="tabular-nums text-muted">{t(d.admin.ins.scansN, { n: num(o.scans) })}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

/* ------------------------------------------------------------------ section */

export function AdminInsights({ data, error, onRetry }: { data: Insights | undefined | null; error: unknown; onRetry: () => void }) {
  if (error) return <ErrorBox error={error} onRetry={onRetry} />;
  if (!data) return <LoadingBlock rows={6} />;
  return (
    <div className="grid gap-5">
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)]">
        <Growth rows={data.growth} />
        <Audience data={data} />
      </div>
      <Rhythm heat={data.heatmap} />
      <div className="grid gap-5 lg:grid-cols-2">
        <Types rows={data.scan_types} />
        <Orgs rows={data.top_orgs} />
      </div>
    </div>
  );
}
