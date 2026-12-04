"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowRight, ArrowUpRight, Check, ChevronLeft, ChevronRight, CircleHelp, ScrollText, ShieldCheck, UserPlus, Wallet, X } from "lucide-react";
import { api, type RiskCategory } from "@/lib/api";
import { dateFormat, useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import type { AdminTab } from "./admin-shell";
import { useLoad } from "./app-pages";
import { AdminInsights, type Insights } from "./admin-insights";
import { ErrorBox, LoadingBlock } from "./ui";

type Day = {
  date: string;
  scans: number;
  high_risk: number;
  registrations: number;
  payments: number;
  revenue_kzt: number;
};
type Dashboard = { series: Day[]; roles: { admin: number; user: number } };
type Stats = {
  users: { total: number; active: number };
  active_subscriptions: Record<string, number>;
  revenue_kzt_sandbox: number;
  scans: { total: number; by_category: Partial<Record<RiskCategory, number>> };
};
type Person = { id: string; email: string; full_name: string; roles: string[] };
type Pay = {
  id: string;
  plan: string;
  amount_kzt: number;
  status: string;
  created_at: string;
};
type Event = {
  id: string;
  action: string;
  actor_type: string;
  actor_email: string | null;
  created_at: string;
};
type Health = {
  database: string;
  redis: string;
  ml: string;
  network_checks: boolean;
};
type Go = (tab: AdminTab, query?: string) => void;

const DAY_MS = 86_400_000;
const PERSONAL = { personal: true } as const;

/* ------------------------------------------------------------------ helpers */

/** Runs from the previous value to the next one. Jumps when the person asked for less motion. */
function CountUp({ value, format }: { value: number; format: (n: number) => string }) {
  const [shown, setShown] = useState(0);
  const from = useRef(0);
  useEffect(() => {
    const start = performance.now();
    const a = from.current;
    const ms = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 900;
    let raf = 0;
    const step = (now: number) => {
      const p = ms === 0 ? 1 : Math.min(1, (now - start) / ms);
      const v = Math.round(a + (value - a) * (1 - (1 - p) ** 4));
      from.current = v;
      setShown(v);
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  return (
    <>
      <span aria-hidden>{format(shown)}</span>
      <span className="sr-only">{format(value)}</span>
    </>
  );
}

const TINTS = ["#bfe6dc", "#fbe6b5", "#cfe3f3", "#f6d3c6", "#d9ecd0", "#dfe6e4"];
function tint(seed: string) {
  let h = 0;
  for (const c of seed) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return TINTS[h % TINTS.length];
}
export function Avatar({ name, size }: { name: string; size: string }) {
  const parts = name
    .split("@")[0]
    .split(/[\s._-]+/)
    .filter(Boolean);
  const letters = ((parts[0]?.[0] ?? "?") + (parts[1]?.[0] ?? "")).toUpperCase();
  return (
    <span
      className="adm-avatar"
      style={
        {
          "--tint": tint(name),
          width: size,
          height: size,
        } as React.CSSProperties
      }
      aria-hidden
    >
      {letters}
    </span>
  );
}

const idx = (i: number) => ({ "--i": i }) as React.CSSProperties;
/** Calendar dates from the API have no time zone: build and print them in UTC. */
const utc = (iso: string) => new Date(`${iso}T00:00:00Z`);
const isoOf = (d: Date) => d.toISOString().slice(0, 10);
const sum = (rows: Day[], key: Exclude<keyof Day, "date">) => rows.reduce((a, r) => a + r[key], 0);

function useDayFormat() {
  const { locale } = useI18n();
  const make = (o: Intl.DateTimeFormatOptions) => dateFormat(locale, { ...o, timeZone: "UTC" });
  return {
    short: make({ day: "numeric", month: "short" }),
    full: make({ day: "numeric", month: "long" }),
    week: make({ weekday: "short" }),
    month: make({ month: "long", year: "numeric" }),
  };
}

/* ------------------------------------------------------------------ ornaments */

/** A radar: rings, a slow sweep and a few blips. Decoration only. */
function Radar() {
  const blips: [number, number, number][] = [
    [40, -50, 0.4],
    [-58, 18, 1.9],
    [24, 56, 3.3],
    [-26, -44, 4.6],
  ];
  return (
    <div className="adm-radar" aria-hidden>
      <span className="adm-radar-sweep" />
      <svg viewBox="-100 -100 200 200" className="absolute inset-0 size-full">
        {[96, 72, 48, 24].map((r) => (
          <circle key={r} r={r} fill="none" stroke="rgb(190 240 228 / 0.22)" strokeWidth="0.8" />
        ))}
        <path d="M-96 0H96M0 -96V96" stroke="rgb(190 240 228 / 0.16)" strokeWidth="0.8" />
        {blips.map(([x, y, delay], i) => (
          <circle key={i} className="adm-blip" cx={x} cy={y} r="3.4" fill={i === 2 ? "#f1b94a" : "#7fe2cf"} style={{ "--d": `${delay}s` } as React.CSSProperties} />
        ))}
      </svg>
    </div>
  );
}

/* ------------------------------------------------------------------ cards */

function Hero({ name, series, active, go }: { name: string; series: Day[]; active: number | null; go: Go }) {
  const { d, t, num, locale } = useI18n();
  const today = series[series.length - 1];
  const kpis = [
    { v: today.scans, l: d.admin.ins.kpiChecks },
    { v: today.high_risk, l: d.admin.ins.kpiHigh, tone: "coral" },
    { v: active, l: d.admin.ins.kpiActive },
    {
      v: sum(series.slice(-7), "registrations"),
      l: d.admin.ins.kpiNew,
      tone: "sun",
    },
  ];
  const long = dateFormat(locale, {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  });
  return (
    <header className="adm-hero adm-in">
      <Radar />
      <div className="adm-hero-body">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 max-w-xl">
            <p className="adm-hero-sub text-sm first-letter:uppercase">{long(utc(today.date))}</p>
            <h1 className="mt-1 text-[1.75rem] font-medium leading-tight tracking-tight sm:text-[2.125rem]">{t(d.admin.dash.hello, { name })}</h1>
            <p className="sr-only">
              {t(d.admin.dash.today, {
                scans: num(today.scans),
                high: num(today.high_risk),
              })}
            </p>
          </div>
          <button type="button" className="adm-pill shrink-0" onClick={() => go("users")}>
            <ShieldCheck className="size-5" aria-hidden />
            {d.admin.dash.manage}
          </button>
        </div>
        <ul className="adm-kpis">
          {kpis.map((k) => (
            <li key={k.l} className="adm-kpi" data-tone={k.tone}>
              <b>{k.v === null ? "–" : <CountUp value={k.v} format={num} />}</b>
              <span>{k.l}</span>
            </li>
          ))}
        </ul>
      </div>
    </header>
  );
}

function People({ roles, go }: { roles: Dashboard["roles"]; go: Go }) {
  const { d, num } = useI18n();
  const list = useLoad(
    () =>
      api<{ items: Person[] }>("/admin/users", {
        query: { page_size: 6 },
        ...PERSONAL,
      }),
    [],
  );
  return (
    <section className="adm-card adm-in" style={idx(1)}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="adm-h">{d.admin.users}</h2>
        <button type="button" className="adm-round" onClick={() => go("users")} aria-label={d.admin.dash.seeAll} title={d.admin.dash.seeAll}>
          <ArrowUpRight className="size-5" aria-hidden />
        </button>
      </div>
      <p className="text-sm text-muted">
        {d.admin.admins}: {num(roles.admin)}, {d.admin.users.toLowerCase()}: {num(roles.user)}
      </p>
      {list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : null}
      {!list.data && !list.error ? <LoadingBlock rows={4} /> : null}
      <ul className="mt-3 grid grid-cols-3 gap-1">
        {list.data?.items.map((u) => {
          const name = u.full_name || u.email.split("@")[0];
          return (
            <li key={u.id} className="min-w-0">
              <button type="button" className="adm-face w-full" onClick={() => go("users", u.email)} title={u.email}>
                <Avatar name={u.full_name || u.email} size="3.75rem" />
                <span className="w-full truncate text-sm">{name}</span>
                {u.roles.includes("admin") ? <span className="-mt-1.5 w-full truncate text-xs text-muted">{d.admin.roleAdmin}</span> : null}
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function AllChecks({ stats }: { stats: Stats }) {
  const { d, num } = useI18n();
  const c = stats.scans.by_category;
  const parts = [
    {
      key: "hi",
      n: (c.high ?? 0) + (c.critical ?? 0),
      label: d.admin.dash.hi,
      fill: "var(--text)",
    },
    {
      key: "mid",
      n: (c.suspicious ?? 0) + (c.moderate ?? 0),
      label: d.admin.dash.mid,
      fill: "var(--brand)",
    },
    {
      key: "lo",
      n: c.low ?? 0,
      label: d.admin.dash.lo,
      fill: "var(--border-strong)",
    },
  ];
  const total = parts.reduce((a, p) => a + p.n, 0);
  const pct = (n: number) => (total ? Math.round((n / total) * 100) : 0);
  return (
    <section className="adm-card adm-in flex flex-col" style={idx(2)}>
      <h2 className="text-muted">{d.admin.dash.data}</h2>
      <p className="adm-big mt-2">
        <CountUp value={stats.scans.total} format={num} />
      </p>
      <div className="mt-6 flex gap-1" aria-hidden>
        {parts.map((p, i) => (
          <span
            key={p.key}
            className="adm-seg adm-grow-x"
            style={{
              ...idx(i),
              background: p.fill,
              flex: `${Math.max(p.n, total ? total * 0.03 : 1)} 1 0`,
            }}
          />
        ))}
      </div>
      <ul className="mt-auto space-y-1.5 pt-5 text-sm">
        {parts.map((p) => (
          <li key={p.key} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-full" style={{ background: p.fill }} aria-hidden />
            <span className="min-w-0 flex-1 text-muted">{p.label}</span>
            <span className="font-medium tabular-nums">{pct(p.n)}%</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Weeks({ series }: { series: Day[] }) {
  const { d, t, num } = useI18n();
  const fmt = useDayFormat();
  const weeks = [2, 1, 0].map((back) => {
    const end = series.length - back * 7;
    const rows = series.slice(end - 7, end);
    return { rows, n: sum(rows, "scans") };
  });
  const max = Math.max(1, ...weeks.map((w) => w.n));
  return (
    <section className="adm-card adm-in flex flex-col" style={idx(3)}>
      <h2 className="text-muted">{d.admin.dash.weeks}</h2>
      <div className="mt-12 grid min-h-40 flex-1 grid-cols-3 gap-3">
        {weeks.map((w, i) => {
          const label = t(d.admin.dash.weekOf, {
            from: fmt.short(utc(w.rows[0].date)),
            to: fmt.short(utc(w.rows[6].date)),
            n: num(w.n),
          });
          const last = i === 2;
          return (
            <div key={i} className="adm-col" role="img" tabIndex={0} aria-label={label} data-edge={i === 0 ? "start" : last ? "end" : undefined}>
              <span className="adm-bubble">{label}</span>
              <span
                className="adm-colfill adm-grow-y rounded-full"
                style={{
                  ...idx(i * 5),
                  maxWidth: "2rem",
                  height: w.n ? `${Math.max(10, (w.n / max) * 100)}%` : "4px",
                  background: !w.n ? "var(--border-strong)" : last ? "var(--brand)" : "var(--brand-soft)",
                }}
              />
            </div>
          );
        })}
      </div>
      <p className="mt-3 text-sm text-muted">
        {d.admin.dash.thisWeek}: <span className="font-medium text-fg tabular-nums">{num(weeks[2].n)}</span>
      </p>
    </section>
  );
}

function Statistics({ series }: { series: Day[] }) {
  const { d, t, num, kzt } = useI18n();
  const fmt = useDayFormat();
  const [span, setSpan] = useState<7 | 30>(7);
  const now = series.slice(-span);
  const before = series.slice(-span * 2, -span);
  const scans = sum(now, "scans");
  const prev = sum(before, "scans");
  const diff = scans - prev;
  const delta = `${diff > 0 ? "+" : diff < 0 ? "−" : ""}${num(Math.abs(diff))}`;
  const max = Math.max(1, ...now.map((r) => r.scans));
  return (
    <section className="adm-card adm-in" style={idx(4)}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="adm-h">{d.admin.dash.stats}</h2>
        <div className="adm-toggle" role="group" aria-label={d.admin.dash.period}>
          {([7, 30] as const).map((n) => (
            <button key={n} type="button" aria-pressed={span === n} onClick={() => setSpan(n)}>
              {n === 7 ? d.admin.dash.d7 : d.admin.dash.d30}
            </button>
          ))}
        </div>
      </div>
      <div className="mt-5 flex flex-wrap items-end gap-x-8 gap-y-3">
        <p>
          <span className="adm-big">
            <CountUp value={scans} format={num} />
          </span>{" "}
          <span className="text-muted">{d.admin.dash.checks}</span>
        </p>
        <p>
          <span className="adm-big">
            <CountUp value={sum(now, "high_risk")} format={num} />
          </span>{" "}
          <span className="text-muted">{d.admin.dash.risky}</span>
        </p>
      </div>
      <p className="mt-1 text-sm text-muted">{t(d.admin.dash.change, { delta })}</p>
      <div key={span} className="mt-9 flex h-24 items-stretch gap-[3px]" role="group" aria-label={d.admin.dash.daily}>
        {now.map((r, i) => (
          <div key={r.date} className="adm-col flex-1" data-edge={i < span / 4 ? "start" : i >= span * 0.75 ? "end" : undefined}>
            <span className="adm-bubble">
              {fmt.short(utc(r.date))}: {num(r.scans)}
            </span>
            <span
              className="adm-colfill adm-grow-y rounded-t"
              style={{
                ...idx(i),
                height: r.scans ? `${Math.max(6, (r.scans / max) * 100)}%` : "3px",
                background: r.scans ? "var(--brand)" : "var(--border-strong)",
              }}
            />
          </div>
        ))}
      </div>
      <div className="sr-only">
        <table>
          <caption>{d.admin.dash.daily}</caption>
          <tbody>
            {now.map((r) => (
              <tr key={r.date}>
                <th scope="row">{fmt.full(utc(r.date))}</th>
                <td>{num(r.scans)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-4 grid grid-cols-1 gap-4 min-[26rem]:grid-cols-2">
        {[
          {
            icon: UserPlus,
            v: sum(now, "registrations"),
            f: num,
            l: d.admin.dash.newUsers,
          },
          {
            icon: Wallet,
            v: sum(now, "revenue_kzt"),
            f: kzt,
            l: d.admin.dash.payments,
          },
        ].map((x) => (
          <div key={x.l} className="flex flex-col items-center gap-1 rounded-2xl bg-surface-2 px-3 py-5 text-center">
            <x.icon className="mb-2 size-8 text-[color:var(--brand)]" strokeWidth={1.4} aria-hidden />
            <span className="text-lg font-medium tabular-nums">
              <CountUp value={x.v} format={x.f} />
            </span>
            <span className="text-sm text-muted">{x.l}</span>
          </div>
        ))}
      </div>
    </section>
  );
}

function SystemCard() {
  const { d, t } = useI18n();
  const h = useLoad(() => api<Health>("/admin/health", PERSONAL), []);
  const [at, setAt] = useState(0);
  const word = (v: string | boolean): "ok" | "bad" | "off" => {
    if (v === true || v === "ok") return "ok";
    if (v === false || v === "not_configured") return "off";
    return v !== "unavailable" && !String(v).includes("missing") ? "ok" : "bad";
  };
  const parts = (["database", "redis", "ml", "network_checks"] as const).map((k) => ({ k, s: h.data ? word(h.data[k]) : ("off" as const) }));
  const ok = parts.filter((p) => p.s === "ok").length;
  const cur = parts[at % parts.length];
  const r = 15;
  const len = 2 * Math.PI * r;
  return (
    <section className="adm-black adm-in" style={idx(5)} aria-label={d.admin.dash.system}>
      {h.error ? (
        <ErrorBox error={h.error} onRetry={h.reload} />
      ) : (
        <>
          <div className="adm-stack mb-4">
            <button type="button" className="adm-stack-top" onClick={() => setAt((n) => n + 1)} disabled={!h.data} aria-label={`${d.admin.dash.parts[cur.k]}: ${d.admin.dash.states[cur.s]}. ${d.admin.dash.next}`}>
              <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-[#d5efe8]">
                {cur.s === "ok" ? <Check className="size-5" aria-hidden /> : cur.s === "bad" ? <X className="size-5" aria-hidden /> : <CircleHelp className="size-5" aria-hidden />}
              </span>
              <span key={at} className="adm-flip min-w-0 flex-1">
                <span className="block truncate font-medium">{d.admin.dash.parts[cur.k]}</span>
                <span className="block truncate text-sm text-[#4d6662]">{h.data ? d.admin.dash.states[cur.s] : d.common.loading}</span>
              </span>
              <svg viewBox="0 0 40 40" className="size-10 shrink-0 -rotate-90" aria-hidden>
                <circle cx="20" cy="20" r={r} fill="none" stroke="#dbe7e4" strokeWidth="3" />
                <circle
                  cx="20"
                  cy="20"
                  r={r}
                  fill="none"
                  stroke="#13877a"
                  strokeWidth="3"
                  strokeLinecap="round"
                  strokeDasharray={len}
                  strokeDashoffset={len * (1 - (h.data ? ok / parts.length : 0))}
                  style={{
                    transition: "stroke-dashoffset 900ms cubic-bezier(0.2,0.8,0.2,1)",
                  }}
                />
              </svg>
            </button>
          </div>
          <p className="px-2 pt-2 text-sm text-[color:var(--bar-muted)]" aria-live="polite">
            {h.data ? t(d.admin.dash.sysOk, { ok, n: parts.length }) : d.common.loading}
          </p>
        </>
      )}
    </section>
  );
}

function Subscriptions({ stats, go }: { stats: Stats; go: Go }) {
  const { d, t, num, kzt } = useI18n();
  const plans = Object.entries(stats.active_subscriptions);
  const n = plans.reduce((a, [, v]) => a + v, 0);
  const share = stats.users.total ? n / stats.users.total : 0;
  return (
    <section className="adm-card adm-in flex gap-5" style={idx(6)}>
      <span className="adm-ring mt-1 size-24" style={{ "--p": share, "--c": "var(--sun)" } as React.CSSProperties} data-label={`${Math.round(share * 100)}%`} aria-hidden />
      <div className="flex min-w-0 flex-col items-start gap-2">
        <h2 className="adm-h">{t(d.admin.dash.subs, { n: num(n) })}</h2>
        <p className="text-sm text-muted">{t(d.admin.dash.subsText, { sum: kzt(stats.revenue_kzt_sandbox) })}</p>
        {plans.length ? (
          <p className="flex flex-wrap gap-1.5">
            {plans.map(([k, v]) => (
              <span key={k} className="adm-chip" data-tone={k}>
                {k.charAt(0).toUpperCase() + k.slice(1)}: {num(v)}
              </span>
            ))}
          </p>
        ) : null}
        <button type="button" className="adm-pill mt-auto" data-tone="brand" onClick={() => go("plans")}>
          {d.admin.dash.openPlans}
          <ArrowRight className="size-4" aria-hidden />
        </button>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ right column */

function Calendar({ series }: { series: Day[] }) {
  const { d, num, kzt } = useI18n();
  const fmt = useDayFormat();
  const today = series[series.length - 1].date;
  const first = series[0].date;
  const [picked, setPicked] = useState(today);
  const mondayOf = (iso: string) => {
    const x = utc(iso);
    return new Date(x.getTime() - ((x.getUTCDay() + 6) % 7) * DAY_MS);
  };
  const [monday, setMonday] = useState(() => mondayOf(today).getTime());
  const days = Array.from({ length: 7 }, (_, i) => new Date(monday + i * DAY_MS));
  const row = series.find((r) => r.date === picked);
  const shift = (by: number) => {
    const next = monday + by * 7 * DAY_MS;
    setMonday(next);
    const same = isoOf(new Date(next + ((utc(picked).getUTCDay() + 6) % 7) * DAY_MS));
    setPicked(same > today ? today : same < first ? first : same);
  };
  const cells = row
    ? [
        [d.dashboard.scans, num(row.scans)],
        [d.dashboard.highRisk, num(row.high_risk)],
        [d.admin.dash.dayUsers, num(row.registrations)],
        [d.admin.dash.dayPaid, kzt(row.revenue_kzt)],
      ]
    : [];
  return (
    <section className="adm-in" style={idx(2)}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[1.625rem] font-medium tracking-tight first-letter:uppercase">{fmt.month(days[3])}</h2>
        <div className="flex gap-2">
          <button type="button" className="adm-round bg-surface" onClick={() => shift(-1)} disabled={isoOf(days[0]) <= first} aria-label={d.admin.dash.prevWeek}>
            <ChevronLeft className="size-5" aria-hidden />
          </button>
          <button type="button" className="adm-round bg-surface" onClick={() => shift(1)} disabled={isoOf(days[6]) >= today} aria-label={d.admin.dash.nextWeek}>
            <ChevronRight className="size-5" aria-hidden />
          </button>
        </div>
      </div>
      <div key={monday} className="adm-in mt-3 grid grid-cols-7 gap-1">
        {days.map((x) => {
          const iso = isoOf(x);
          return (
            <button key={iso} type="button" className="adm-day" aria-pressed={iso === picked} disabled={iso > today || iso < first} onClick={() => setPicked(iso)} aria-label={fmt.full(x)}>
              <small>{fmt.week(x)}</small>
              <span className="font-medium tabular-nums">{x.getUTCDate()}</span>
            </button>
          );
        })}
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-2" aria-live="polite">
        {cells.map(([l, v]) => (
          <div key={l} className="flex flex-col justify-between gap-1 rounded-2xl bg-surface px-4 py-3">
            <dt className="text-sm leading-snug text-muted">{l}</dt>
            <dd className="text-lg font-medium tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Payments({ go }: { go: Go }) {
  const { d, date, kzt } = useI18n();
  const list = useLoad(
    () =>
      api<{ items: Pay[] }>("/admin/payments", {
        query: { page_size: 8 },
        ...PERSONAL,
      }),
    [],
  );
  const status = d.admin.dash.payStatus as Record<string, string>;
  const hue = (plan: string) => (plan === "business" ? ["#0c4a45", "#7fe2cf"] : ["#c98a14", "#fbe6b5"]);
  return (
    <section className="adm-in" style={idx(4)}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 className="adm-h">{d.admin.dash.lastPayments}</h2>
        <button type="button" className="adm-round" onClick={() => go("payments")} aria-label={d.admin.dash.openPayments} title={d.admin.dash.openPayments}>
          <ArrowUpRight className="size-5" aria-hidden />
        </button>
      </div>
      {list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : null}
      {!list.data && !list.error ? <LoadingBlock rows={3} /> : null}
      {list.data && list.data.items.length === 0 ? <p className="rounded-2xl bg-surface px-4 py-5 text-muted">{d.admin.dash.noPayments}</p> : null}
      {list.data && list.data.items.length > 0 ? (
        <ul className="adm-carousel" tabIndex={0} aria-label={d.admin.dash.lastPayments}>
          {list.data.items.map((p) => {
            const [dark, light] = hue(p.plan);
            return (
              <li key={p.id}>
                <div className="adm-thumb">
                  <svg viewBox="0 0 100 64" className="h-16" aria-hidden>
                    <rect x="14" y="8" width="72" height="46" rx="8" fill={dark} />
                    <rect x="14" y="18" width="72" height="8" fill="rgb(0 0 0 / 0.25)" />
                    <rect x="22" y="34" width="14" height="10" rx="2.5" fill={light} />
                    <rect x="54" y="38" width="24" height="4" rx="2" fill={light} opacity="0.7" />
                  </svg>
                  <span className="absolute bottom-2 right-2 rounded-full bg-[#0b2a27] px-2 py-0.5 text-xs text-white">{status[p.status] ?? p.status}</span>
                </div>
                <p className="mt-2 px-1 font-medium capitalize">{p.plan}</p>
                <p className="px-1 tabular-nums">{kzt(p.amount_kzt)}</p>
                <p className="px-1 pt-1 text-sm text-muted">{date(p.created_at)}</p>
              </li>
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}

const FEEDS = ["", "auth.", "admin."] as const;

function Events({ go }: { go: Go }) {
  const { d, date } = useI18n();
  const [feed, setFeed] = useState<(typeof FEEDS)[number]>("");
  const list = useLoad(
    () =>
      api<{ items: Event[] }>("/admin/audit-logs", {
        query: { action: feed || undefined, page_size: 4 },
        ...PERSONAL,
      }),
    [feed],
  );
  const names = d.admin.actions as Record<string, string>;
  const labels = {
    "": d.admin.dash.evAll,
    "auth.": d.admin.dash.evAccess,
    "admin.": d.admin.dash.evAdmin,
  };
  return (
    <section className="adm-in" style={idx(6)}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="adm-h">{d.admin.dash.events}</h2>
        <button type="button" className="adm-round" onClick={() => go("audit")} aria-label={d.admin.dash.openLog} title={d.admin.dash.openLog}>
          <ScrollText className="size-5" aria-hidden />
        </button>
      </div>
      <div className="mb-3 flex gap-5" role="group" aria-label={d.admin.dash.events}>
        {FEEDS.map((f) => (
          <button
            key={f}
            type="button"
            aria-pressed={feed === f}
            onClick={() => setFeed(f)}
            className={`min-h-11 cursor-pointer border-b-2 text-sm transition-colors ${feed === f ? "border-fg font-medium text-fg" : "border-transparent text-muted hover:text-fg"}`}
          >
            {labels[f]}
          </button>
        ))}
      </div>
      {list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : null}
      {!list.data && !list.error ? <LoadingBlock rows={4} /> : null}
      {list.data && list.data.items.length === 0 ? <p className="rounded-2xl bg-surface px-4 py-5 text-muted">{d.admin.dash.noEvents}</p> : null}
      <ul key={feed} className="space-y-3">
        {list.data?.items.map((e, i) => (
          <li key={e.id} className="adm-in flex gap-3 rounded-2xl bg-surface p-3.5" style={idx(i)}>
            <Avatar name={e.actor_email ?? d.admin.dash.system2} size="2.5rem" />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium leading-snug">{names[e.action] ?? e.action}</p>
              <p className="truncate text-sm text-muted">{e.actor_email ?? d.admin.dash.system2}</p>
              <p className="mt-1 text-xs text-muted">{date(e.created_at, true)}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ------------------------------------------------------------------ page */

export function AdminDashboard({ go }: { go: Go }) {
  const { d } = useI18n();
  const { me } = useSession();
  const dash = useLoad(() => api<Dashboard>("/admin/dashboard", { query: { days: 90 }, ...PERSONAL }), []);
  const stats = useLoad(() => api<Stats>("/admin/stats", PERSONAL), []);
  const ins = useLoad(() => api<Insights>("/admin/insights", PERSONAL), []);
  if (dash.error || stats.error) {
    return (
      <>
        <h1 className="adm-h mb-4">{d.admin.title}</h1>
        <ErrorBox
          error={dash.error ?? stats.error}
          onRetry={() => {
            void dash.reload();
            void stats.reload();
          }}
        />
      </>
    );
  }
  if (!dash.data || !stats.data) return <LoadingBlock rows={6} />;
  const series = dash.data.series;
  const name = me?.user.full_name || me?.user.email.split("@")[0] || "";
  return (
    <>
      <div className="adm-dash">
        <div className="adm-main">
          <Hero name={name} series={series} active={ins.data?.audience.active_7d ?? null} go={go} />
          <div className="adm-row adm-row-a">
            <People roles={dash.data.roles} go={go} />
            <AllChecks stats={stats.data} />
            <Weeks series={series} />
          </div>
          <div className="adm-row adm-row-b">
            <Statistics series={series} />
            <div className="grid grid-rows-[auto_1fr] gap-5">
              <SystemCard />
              <Subscriptions stats={stats.data} go={go} />
            </div>
          </div>
        </div>
        <div className="adm-side">
          <Calendar series={series} />
          <Payments go={go} />
          <Events go={go} />
        </div>
      </div>
      <div className="mt-7">
        <AdminInsights data={ins.data} error={ins.error} onRetry={ins.reload} />
      </div>
    </>
  );
}
