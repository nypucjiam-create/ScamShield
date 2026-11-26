"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Bell, Bot, FileText, History, Plus, Send, Trash2 } from "lucide-react";
import {
  api,
  download,
  RISK_CATEGORIES,
  SCAN_TYPES,
  type Plan,
  type RiskCategory,
  type ScanResponse,
  type ScanResult,
  type ScanType,
} from "@/lib/api";
import { fmt, LOCALE_LABELS, LOCALES, lookup, useI18n, type Locale } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { ActivityChart, CategoryMix, HBars } from "./charts";
import { SCAN_ICONS } from "./marketing";
import { ScanForm } from "./scan-forms";
import { ScanResultView } from "./scan-result";
import {
  Badge,
  Button,
  ConfirmDialog,
  cx,
  EmptyState,
  ErrorBox,
  Field,
  Input,
  LinkButton,
  LoadingBlock,
  Notice,
  PageHeader,
  Pager,
  Panel,
  PanelHeader,
  Select,
  StatStrip,
  Table,
  Td,
  Textarea,
  Th,
} from "./ui";
import { RiskBadge } from "./verdict";

/* ------------------------------------------------------------------ data hook */

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  useLayoutEffect(() => {
    fnRef.current = fn;
  });
  const reload = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await fnRef.current());
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    // Fetching is synchronising with an external system (the API); the loading flag is part of that.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { data, error, loading, reload, setData };
}

function humanCode(code: string): string {
  const s = code.replace(/[_.]+/g, " ").trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

type ScanRow = {
  id: string;
  scan_type: ScanType;
  created_at: string;
  expires_at: string | null;
  input_excerpt: string;
  risk_score: number;
  risk_category: RiskCategory;
  evidence_coverage: string;
  top_indicators: { code: string; title: string }[];
  mine: boolean;
  via_api: boolean;
};
type Paged<T> = { items: T[]; total: number; page: number; page_size: number };

/* ------------------------------------------------------------------ dashboard */

type Summary = {
  period_days: number;
  totals: { scans: number; high_risk: number; avg_score: number | null; last_7_days: number };
  by_category: Record<RiskCategory, number>;
  by_type: Record<string, number>;
  series: { date: string; scans: number; high_risk: number }[];
  top_indicators: { code: string; category: string; count: number; title?: string }[];
  usage?: { scans_today: number; daily_limit: number };
  plan?: { code: string; name: string };
};

function RecentScans({ rows }: { rows: ScanRow[] }) {
  const { d, href, date } = useI18n();
  return (
    <ul className="divide-y divide-line">
      {rows.map((r) => {
        const Icon = SCAN_ICONS[r.scan_type];
        return (
          <li key={r.id}>
            <Link href={href(`/app/scans/${r.id}`)} className="flex items-center gap-3 px-5 py-3 hover:bg-surface-2">
              <Icon className="size-4 shrink-0 text-muted" aria-hidden />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm text-fg" title={r.input_excerpt || undefined}>
                  {r.input_excerpt || d.scanTypes[r.scan_type].name}
                </span>
                <span className="block truncate text-xs text-muted">
                  {d.scanTypes[r.scan_type].name}, {date(r.created_at, true)}
                </span>
              </span>
              <RiskBadge category={r.risk_category} score={r.risk_score} />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function DashboardPage() {
  const { d, t, href, num, locale } = useI18n();
  const { me, org, orgId } = useSession();
  const sum = useLoad(() => api<Summary>("/dashboard/summary", { query: { days: 30, locale } }), [orgId, locale]);
  const recent = useLoad(() => api<Paged<ScanRow>>("/scans", { query: { page_size: 5 } }), [orgId]);
  const s = sum.data;
  const name = me?.user.full_name || me?.user.email.split("@")[0] || "";

  return (
    <>
      <PageHeader
        title={t(d.dashboard.hello, { name })}
        intro={org ? t(d.dashboard.orgScope, { org: org.name }) : t(d.dashboard.period, { n: 30 })}
        action={<LinkButton href={href("/app/scan/url")}>{d.scan.title}</LinkButton>}
      />
      {sum.error ? <ErrorBox error={sum.error} onRetry={sum.reload} /> : null}
      {sum.loading && !s ? (
        <Panel>
          <LoadingBlock rows={5} />
        </Panel>
      ) : s ? (
        s.totals.scans === 0 ? (
          <Panel>
            <EmptyState
              icon={<History className="size-5" aria-hidden />}
              title={d.dashboard.emptyTitle}
              text={d.dashboard.emptyText}
              action={<LinkButton href={href("/app/scan/url")}>{d.scan.title}</LinkButton>}
            />
          </Panel>
        ) : (
          <div className="space-y-5">
            <StatStrip
              items={[
                { label: d.dashboard.scans, value: num(s.totals.scans), sub: t(d.dashboard.period, { n: s.period_days }) },
                { label: d.dashboard.highRisk, value: num(s.totals.high_risk) },
                { label: d.dashboard.avgScore, value: s.totals.avg_score === null ? "—" : Math.round(s.totals.avg_score) },
                {
                  label: d.dashboard.last7,
                  value: num(s.totals.last_7_days),
                  sub: s.usage ? t(d.dashboard.usage, { used: s.usage.scans_today, limit: s.usage.daily_limit }) : undefined,
                },
              ]}
            />
            <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
              <Panel>
                <PanelHeader title={d.dashboard.activity} />
                <div className="p-5">
                  <ActivityChart series={s.series} />
                </div>
              </Panel>
              <Panel>
                <PanelHeader title={d.dashboard.byCategory} />
                <div className="p-5">
                  <CategoryMix counts={s.by_category} />
                </div>
              </Panel>
            </div>
            <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
              <Panel>
                <PanelHeader title={d.dashboard.byType} />
                <div className="p-5">
                  <HBars
                    rows={SCAN_TYPES.filter((tp) => (s.by_type[tp] ?? 0) > 0).map((tp) => ({ label: d.scanTypes[tp].name, value: s.by_type[tp] ?? 0 }))}
                  />
                </div>
              </Panel>
              <Panel>
                <PanelHeader title={d.dashboard.topIndicators} />
                <ul className="divide-y divide-line">
                  {s.top_indicators.slice(0, 6).map((i) => (
                    <li key={i.code} className="flex items-baseline justify-between gap-3 px-5 py-2.5 text-sm">
                      <span className="min-w-0 text-fg">{i.title || humanCode(i.code)}</span>
                      <span className="shrink-0 tabular-nums text-muted">{num(i.count)}</span>
                    </li>
                  ))}
                  {s.top_indicators.length === 0 ? <li className="px-5 py-4 text-sm text-muted">{d.common.none}</li> : null}
                </ul>
              </Panel>
              <Panel>
                <PanelHeader
                  title={d.dashboard.recent}
                  action={
                    <Link className="text-sm text-accent hover:underline" href={href("/app/scans")}>
                      {d.nav.history}
                    </Link>
                  }
                />
                {recent.data ? <RecentScans rows={recent.data.items} /> : <LoadingBlock rows={3} />}
              </Panel>
            </div>
          </div>
        )
      ) : null}
    </>
  );
}

/* ------------------------------------------------------------------ new scan */

export function ScanPage({ type }: { type: ScanType }) {
  const { d, href } = useI18n();
  const [res, setRes] = useState<ScanResponse | null>(null);
  return (
    <>
      <PageHeader title={d.scan.title} intro={d.scan.intro} />
      <nav aria-label={d.scan.title} className="mb-5 flex flex-wrap gap-2">
        {SCAN_TYPES.map((tp) => {
          const Icon = SCAN_ICONS[tp];
          const active = tp === type;
          return (
            <Link
              key={tp}
              href={href(`/app/scan/${tp}`)}
              aria-current={active ? "page" : undefined}
              className={cx(
                "inline-flex h-10 items-center gap-2 rounded-lg border px-3.5 text-sm font-medium transition",
                active ? "border-accent bg-accent-soft text-fg" : "border-line bg-surface text-muted hover:text-fg",
              )}
            >
              <Icon className="size-4" aria-hidden />
              {d.scanTypes[tp].name}
            </Link>
          );
        })}
      </nav>
      {res ? (
        <div className="space-y-4">
          <ScanResultView result={res.result} scanId={res.id} stored={res.stored} canDelete={!!res.id} excerpt={res.input_excerpt} onDeleted={() => setRes(null)} />
          <Button variant="secondary" onClick={() => setRes(null)}>
            {d.result.another}
          </Button>
        </div>
      ) : (
        <Panel className="p-5 sm:p-6">
          <h2 className="font-semibold text-fg">{d.scanTypes[type].long}</h2>
          <p className="mb-5 mt-1 text-sm text-muted">{d.scanTypes[type].text}</p>
          <ScanForm type={type} onResult={setRes} />
        </Panel>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ history */

const EMPTY_FILTERS = { type: "", category: "", q: "", date_from: "", date_to: "", min_score: "" };

export function ScansPage() {
  const { d, t, href, date, locale } = useI18n();
  const { orgId } = useSession();
  const [draft, setDraft] = useState(EMPTY_FILTERS);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [toDelete, setToDelete] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionErr, setActionErr] = useState<unknown>(null);
  const query = { ...filters, page, page_size: 20, locale };
  const list = useLoad(() => api<Paged<ScanRow>>("/scans", { query }), [JSON.stringify(query), orgId]);
  const filtered = Object.values(filters).some(Boolean);

  async function remove() {
    if (!toDelete) return;
    setBusy(true);
    try {
      await api(`/scans/${toDelete}`, { method: "DELETE" });
      setToDelete(null);
      await list.reload();
    } catch (e) {
      setActionErr(e);
    } finally {
      setBusy(false);
    }
  }

  async function exportCsv() {
    setActionErr(null);
    try {
      await download("/scans/export.csv", "scamshield-history.csv", { query: { ...filters, locale } });
    } catch (e) {
      setActionErr(e);
    }
  }

  const set = (k: keyof typeof EMPTY_FILTERS) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setDraft({ ...draft, [k]: e.target.value });

  return (
    <>
      <PageHeader
        title={d.history.title}
        action={
          <Button variant="secondary" onClick={exportCsv}>
            {d.history.export}
          </Button>
        }
      />
      <Panel className="mb-5">
        <form
          className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6"
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            setFilters(draft);
          }}
        >
          <div className="lg:col-span-2">
            <Field label={d.history.query} htmlFor="h-q">
              <Input id="h-q" type="search" value={draft.q} onChange={set("q")} maxLength={100} />
            </Field>
          </div>
          <Field label={d.history.type} htmlFor="h-type">
            <Select id="h-type" value={draft.type} onChange={set("type")}>
              <option value="">{d.common.all}</option>
              {SCAN_TYPES.map((tp) => (
                <option key={tp} value={tp}>
                  {d.scanTypes[tp].name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={d.history.category} htmlFor="h-cat">
            <Select id="h-cat" value={draft.category} onChange={set("category")}>
              <option value="">{d.common.all}</option>
              {RISK_CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {d.risk.categories[c]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={d.history.from} htmlFor="h-from">
            <Input id="h-from" type="date" value={draft.date_from} onChange={set("date_from")} />
          </Field>
          <Field label={d.history.to} htmlFor="h-to">
            <Input id="h-to" type="date" value={draft.date_to} onChange={set("date_to")} />
          </Field>
          <div className="flex items-end gap-2 sm:col-span-2 lg:col-span-6">
            <Button type="submit">{d.history.apply}</Button>
            {filtered ? (
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setDraft(EMPTY_FILTERS);
                  setFilters(EMPTY_FILTERS);
                  setPage(1);
                }}
              >
                {d.history.reset}
              </Button>
            ) : null}
          </div>
        </form>
      </Panel>
      {actionErr ? <ErrorBox error={actionErr} /> : null}
      <Panel>
        {list.error ? (
          <div className="p-4">
            <ErrorBox error={list.error} onRetry={list.reload} />
          </div>
        ) : list.loading && !list.data ? (
          <LoadingBlock rows={6} />
        ) : list.data && list.data.items.length === 0 ? (
          <EmptyState
            icon={<History className="size-5" aria-hidden />}
            title={filtered ? d.history.emptyFiltered : d.history.emptyTitle}
            text={filtered ? undefined : d.history.emptyText}
            action={filtered ? undefined : <LinkButton href={href("/app/scan/url")}>{d.scan.title}</LinkButton>}
          />
        ) : list.data ? (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>{d.history.input}</Th>
                  <Th>{d.common.type}</Th>
                  <Th>{d.common.score}</Th>
                  <Th>{d.common.date}</Th>
                  <Th>
                    <span className="sr-only">{d.common.actions}</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((r) => (
                  <tr key={r.id} className="hover:bg-surface-2/60">
                    <Td className="max-w-[22rem]">
                      <Link href={href(`/app/scans/${r.id}`)} className="block truncate font-medium text-fg hover:text-accent">
                        {r.input_excerpt || "—"}
                      </Link>
                      <span className="mt-0.5 flex flex-wrap gap-1.5 text-xs text-muted">
                        {r.top_indicators.slice(0, 2).map((i) => (
                          <span key={i.code}>{i.title}</span>
                        ))}
                        {r.via_api ? <Badge>{d.history.viaApi}</Badge> : null}
                        {!r.mine ? <Badge>{d.history.member}</Badge> : null}
                      </span>
                    </Td>
                    <Td className="whitespace-nowrap text-muted">{d.scanTypes[r.scan_type].name}</Td>
                    <Td>
                      <RiskBadge category={r.risk_category} score={r.risk_score} />
                    </Td>
                    <Td className="whitespace-nowrap text-muted">
                      {date(r.created_at, true)}
                      {r.expires_at ? <span className="block text-xs">{t(d.history.expires, { d: date(r.expires_at) })}</span> : null}
                    </Td>
                    <Td className="text-right">
                      {r.mine ? (
                        <button
                          onClick={() => setToDelete(r.id)}
                          className="rounded-md p-2 text-muted hover:bg-danger-soft hover:text-danger"
                          aria-label={d.result.deleteScan}
                        >
                          <Trash2 className="size-4" aria-hidden />
                        </button>
                      ) : null}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pager page={page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        ) : null}
      </Panel>
      <ConfirmDialog
        open={!!toDelete}
        onClose={() => setToDelete(null)}
        onConfirm={remove}
        busy={busy}
        title={d.result.deleteScan}
        text={d.history.confirmDelete}
        confirmLabel={d.common.delete}
      />
    </>
  );
}

type ScanDetail = {
  id: string;
  stored: boolean;
  created_at: string;
  expires_at: string | null;
  input_excerpt: string;
  mine: boolean;
  can_delete: boolean;
  result: ScanResult;
};

export function ScanDetailPage({ id }: { id: string }) {
  const { d, href, locale } = useI18n();
  const { orgId } = useSession();
  const router = useRouter();
  const scan = useLoad(() => api<ScanDetail>(`/scans/${id}`, { query: { locale } }), [id, locale, orgId]);
  return (
    <>
      <div className="mb-4">
        <Link href={href("/app/scans")} className="text-sm text-accent hover:underline">
          {d.nav.history}
        </Link>
      </div>
      {scan.error ? (
        <Panel>
          <EmptyState title={d.result.notFound} action={<LinkButton href={href("/app/scans")}>{d.nav.history}</LinkButton>} />
        </Panel>
      ) : !scan.data ? (
        <Panel>
          <LoadingBlock rows={6} />
        </Panel>
      ) : (
        <ScanResultView
          result={scan.data.result}
          scanId={scan.data.id}
          stored={scan.data.stored}
          canDelete={scan.data.can_delete}
          excerpt={scan.data.input_excerpt}
          onDeleted={() => router.replace(href("/app/scans"))}
        />
      )}
    </>
  );
}

/* ------------------------------------------------------------------ notifications */

type Notif = {
  id: string;
  type: string;
  severity: string;
  title_key: string;
  params: Record<string, string | number>;
  link: string | null;
  created_at: string;
  read_at: string | null;
};

export function NotificationsPage() {
  const { d, href, date } = useI18n();
  const [page, setPage] = useState(1);
  const list = useLoad(() => api<Paged<Notif> & { unread: number }>("/notifications", { query: { page, page_size: 20 }, personal: true }), [page]);
  const [err, setErr] = useState<unknown>(null);

  function title(n: Notif): string {
    const key = n.title_key.replace(/^notifications\./, "");
    const tpl = lookup(d, `notifications.keys.${key}`) ?? lookup(d, n.title_key) ?? humanCode(key);
    const params = { ...n.params } as Record<string, string | number>;
    if (typeof params.scan_type === "string" && params.scan_type in d.scanTypes) params.scan_type = d.scanTypes[params.scan_type as ScanType].name;
    return fmt(tpl, params);
  }

  async function act(path: string) {
    setErr(null);
    try {
      await api(path, { method: "POST", personal: true });
      await list.reload();
    } catch (e) {
      setErr(e);
    }
  }

  function linkFor(n: Notif): string | null {
    if (!n.link) return null;
    if (!n.link.startsWith("/") || n.link.startsWith("//")) return null;
    return /^\/(kk|ru|en)(\/|$)/.test(n.link) ? n.link : href(n.link);
  }

  return (
    <>
      <PageHeader
        title={d.notifications.title}
        action={
          list.data && list.data.unread > 0 ? (
            <Button variant="secondary" onClick={() => act("/notifications/read-all")}>
              {d.notifications.markAll}
            </Button>
          ) : null
        }
      />
      {err ? <ErrorBox error={err} /> : null}
      <Panel>
        {list.error ? (
          <div className="p-4">
            <ErrorBox error={list.error} onRetry={list.reload} />
          </div>
        ) : !list.data ? (
          <LoadingBlock rows={4} />
        ) : list.data.items.length === 0 ? (
          <EmptyState icon={<Bell className="size-5" aria-hidden />} title={d.notifications.emptyTitle} text={d.notifications.emptyText} />
        ) : (
          <>
            <ul className="divide-y divide-line">
              {list.data.items.map((n) => {
                const link = linkFor(n);
                return (
                  <li key={n.id} className={cx("flex items-start gap-3 px-5 py-4", !n.read_at && "bg-accent-soft/40")}>
                    <span
                      className={cx("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : n.severity === "danger" || n.severity === "high" ? "bg-danger" : "bg-accent")}
                      aria-hidden
                    />
                    <div className="min-w-0 flex-1">
                      <p className={cx("text-sm text-fg", !n.read_at && "font-medium")}>
                        {!n.read_at ? <span className="sr-only">{d.notifications.unread}: </span> : null}
                        {title(n)}
                      </p>
                      <p className="mt-0.5 text-xs text-muted">{date(n.created_at, true)}</p>
                    </div>
                    <div className="flex shrink-0 gap-2">
                      {link ? (
                        <LinkButton href={link} size="sm" variant="secondary">
                          {d.notifications.open}
                        </LinkButton>
                      ) : null}
                      {!n.read_at ? (
                        <Button size="sm" variant="ghost" onClick={() => act(`/notifications/${n.id}/read`)}>
                          {d.common.confirm}
                        </Button>
                      ) : null}
                    </div>
                  </li>
                );
              })}
            </ul>
            <Pager page={page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Panel>
    </>
  );
}

/* ------------------------------------------------------------------ reports */

type Report = {
  id: string;
  kind: "scan_pdf" | "org_summary" | string;
  format: string;
  title: string;
  scan_id: string | null;
  organization_id: string | null;
  size_bytes: number;
  created_at: string;
  expires_at: string | null;
};

export function ReportsPage() {
  const { d, href, date, locale, num } = useI18n();
  const { me, org, orgId } = useSession();
  const list = useLoad(() => api<{ items: Report[] }>("/reports"), [orgId]);
  const [days, setDays] = useState(30);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [toDelete, setToDelete] = useState<string | null>(null);
  const orgReports = !!me?.plan.entitlements.org_reports;

  async function createSummary(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api("/reports/org/summary", { method: "POST", body: { days, locale } });
      await list.reload();
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!toDelete) return;
    setBusy(true);
    try {
      await api(`/reports/${toDelete}`, { method: "DELETE" });
      setToDelete(null);
      await list.reload();
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={d.reports.title} intro={d.reports.intro} />
      {org ? (
        <Panel className="mb-5">
          <PanelHeader title={d.reports.orgTitle} sub={d.reports.orgText} />
          <div className="p-5">
            {orgReports ? (
              <form onSubmit={createSummary} className="flex flex-wrap items-end gap-3">
                <Field label={d.reports.days} htmlFor="rp-days">
                  <Input id="rp-days" type="number" min={7} max={365} value={days} onChange={(e) => setDays(Number(e.target.value) || 30)} className="w-32" />
                </Field>
                <Button type="submit" loading={busy}>
                  {d.reports.create}
                </Button>
              </form>
            ) : (
              <Notice tone="info">
                {d.reports.locked}{" "}
                <Link className="font-medium text-accent hover:underline" href={href("/app/billing")}>
                  {d.common.upgrade}
                </Link>
              </Notice>
            )}
          </div>
        </Panel>
      ) : null}
      {err ? <ErrorBox error={err} /> : null}
      <Panel>
        {list.error ? (
          <div className="p-4">
            <ErrorBox error={list.error} onRetry={list.reload} />
          </div>
        ) : !list.data ? (
          <LoadingBlock rows={4} />
        ) : list.data.items.length === 0 ? (
          <EmptyState icon={<FileText className="size-5" aria-hidden />} title={d.reports.emptyTitle} text={d.reports.emptyText} />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>{d.common.name}</Th>
                <Th>{d.common.created}</Th>
                <Th>{d.reports.expires}</Th>
                <Th>{d.reports.size}</Th>
                <Th>
                  <span className="sr-only">{d.common.actions}</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {list.data.items.map((r) => (
                <tr key={r.id}>
                  <Td>
                    <p className="font-medium">{(d.reports.kinds as Record<string, string>)[r.kind] ?? (d.reports.kinds as Record<string, string>)[r.kind.replace(/_pdf$/, "")] ?? r.kind}</p>
                    <p className="text-xs text-muted">{r.title}</p>
                  </Td>
                  <Td className="whitespace-nowrap text-muted">{date(r.created_at, true)}</Td>
                  <Td className="whitespace-nowrap text-muted">{date(r.expires_at)}</Td>
                  <Td className="whitespace-nowrap tabular-nums text-muted">{num(Math.max(1, Math.round(r.size_bytes / 1024)))} KB</Td>
                  <Td className="whitespace-nowrap text-right">
                    <div className="flex justify-end gap-2">
                      <Button size="sm" variant="secondary" onClick={() => download(`/reports/${r.id}/download`, `scamshield-${r.id.slice(0, 8)}.pdf`).catch(setErr)}>
                        {d.common.download}
                      </Button>
                      <button onClick={() => setToDelete(r.id)} className="rounded-md p-2 text-muted hover:bg-danger-soft hover:text-danger" aria-label={d.common.delete}>
                        <Trash2 className="size-4" aria-hidden />
                      </button>
                    </div>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Panel>
      <ConfirmDialog open={!!toDelete} onClose={() => setToDelete(null)} onConfirm={remove} busy={busy} title={d.common.delete} confirmLabel={d.common.delete} />
    </>
  );
}

/* ------------------------------------------------------------------ settings */

type UserSession = { id: string; user_agent: string; created_at: string; expires_at: string; current: boolean };

export function SettingsPage() {
  const { d, t, date, setLocale, locale } = useI18n();
  const { me, refresh, logout } = useSession();
  // AppShell mounts its children only once the session is loaded, so `me` is available here.
  const [profile, setProfile] = useState(() => ({ full_name: me?.user.full_name ?? "", locale: (me?.user.locale || locale) as string }));
  const [pBusy, setPBusy] = useState(false);
  const [pMsg, setPMsg] = useState<unknown>(null);
  const [pSaved, setPSaved] = useState(false);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [pwBusy, setPwBusy] = useState(false);
  const [pwErr, setPwErr] = useState<unknown>(null);
  const [pwDone, setPwDone] = useState(false);
  const sessions = useLoad(() => api<UserSession[]>("/users/me/sessions", { personal: true }), []);
  const [del, setDel] = useState({ password: "", confirm: "" });
  const [delBusy, setDelBusy] = useState(false);
  const [delErr, setDelErr] = useState<unknown>(null);

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    setPBusy(true);
    setPMsg(null);
    setPSaved(false);
    try {
      await api("/users/me", { method: "PATCH", body: profile, personal: true });
      await refresh();
      setPSaved(true);
      if (profile.locale !== locale) setLocale(profile.locale as Locale);
    } catch (e2) {
      setPMsg(e2);
    } finally {
      setPBusy(false);
    }
  }

  async function changePassword(e: React.FormEvent) {
    e.preventDefault();
    setPwBusy(true);
    setPwErr(null);
    setPwDone(false);
    try {
      await api("/users/me/password", { method: "POST", body: pw, personal: true });
      setPw({ current_password: "", new_password: "" });
      setPwDone(true);
      await sessions.reload();
    } catch (e2) {
      setPwErr(e2);
    } finally {
      setPwBusy(false);
    }
  }

  async function revoke(id: string) {
    try {
      await api(`/users/me/sessions/${id}`, { method: "DELETE", personal: true });
      await sessions.reload();
    } catch (e) {
      setPwErr(e);
    }
  }

  async function deleteAccount(e: React.FormEvent) {
    e.preventDefault();
    setDelBusy(true);
    setDelErr(null);
    try {
      await api("/users/me", { method: "DELETE", body: { password: del.password, confirm: del.confirm }, personal: true });
      await logout();
    } catch (e2) {
      setDelErr(e2);
      setDelBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={d.settings.title} />
      <div className="grid max-w-3xl gap-5">
        <Panel>
          <PanelHeader title={d.settings.profile} sub={me?.user.email} />
          <form onSubmit={saveProfile} className="grid gap-4 p-5 sm:grid-cols-2">
            <Field label={d.auth.fullName} htmlFor="s-name">
              <Input id="s-name" autoComplete="name" maxLength={120} value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
            </Field>
            <Field label={d.settings.language} htmlFor="s-locale">
              <Select id="s-locale" value={profile.locale} onChange={(e) => setProfile({ ...profile, locale: e.target.value })}>
                {LOCALES.map((l) => (
                  <option key={l} value={l}>
                    {LOCALE_LABELS[l]}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="flex items-center gap-3 sm:col-span-2">
              <Button type="submit" loading={pBusy}>
                {d.common.save}
              </Button>
              {pSaved ? (
                <span className="text-sm text-ok" role="status">
                  {d.common.saved}
                </span>
              ) : null}
            </div>
            {pMsg ? (
              <div className="sm:col-span-2">
                <ErrorBox error={pMsg} />
              </div>
            ) : null}
          </form>
        </Panel>

        <Panel>
          <PanelHeader title={d.settings.password} />
          <form onSubmit={changePassword} className="grid gap-4 p-5 sm:grid-cols-2">
            <Field label={d.settings.current} htmlFor="s-cur">
              <Input id="s-cur" type="password" required autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
            </Field>
            <Field label={d.settings.newPassword} htmlFor="s-new" hint={d.auth.passwordHint}>
              <Input id="s-new" type="password" required autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
            </Field>
            <div className="space-y-3 sm:col-span-2">
              {pwErr ? <ErrorBox error={pwErr} /> : null}
              {pwDone ? <Notice tone="info">{d.settings.changed}</Notice> : null}
              <Button type="submit" loading={pwBusy}>
                {d.settings.change}
              </Button>
            </div>
          </form>
        </Panel>

        <Panel>
          <PanelHeader title={d.settings.sessions} />
          {sessions.error ? (
            <div className="p-4">
              <ErrorBox error={sessions.error} onRetry={sessions.reload} />
            </div>
          ) : !sessions.data ? (
            <LoadingBlock rows={2} />
          ) : (
            <ul className="divide-y divide-line">
              {sessions.data.map((s) => (
                <li key={s.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm text-fg">{s.user_agent || "—"}</p>
                    <p className="text-xs text-muted">{t(d.settings.started, { d: date(s.created_at, true) })}</p>
                  </div>
                  {s.current ? (
                    <Badge tone="accent">{d.settings.thisDevice}</Badge>
                  ) : (
                    <Button size="sm" variant="secondary" onClick={() => revoke(s.id)}>
                      {d.settings.revoke}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel className="border-danger/40">
          <PanelHeader title={d.settings.danger} sub={d.settings.dangerText} />
          <form onSubmit={deleteAccount} className="grid gap-4 p-5 sm:grid-cols-2">
            <Field label={d.auth.password} htmlFor="s-dpw">
              <Input id="s-dpw" type="password" required autoComplete="current-password" value={del.password} onChange={(e) => setDel({ ...del, password: e.target.value })} />
            </Field>
            <Field label={d.settings.typeDelete} htmlFor="s-dconf">
              <Input id="s-dconf" required autoComplete="off" value={del.confirm} onChange={(e) => setDel({ ...del, confirm: e.target.value })} />
            </Field>
            <div className="space-y-3 sm:col-span-2">
              {delErr ? <ErrorBox error={delErr} /> : null}
              <Button type="submit" variant="danger" loading={delBusy} disabled={del.confirm !== "DELETE" || !del.password}>
                {d.settings.deleteBtn}
              </Button>
            </div>
          </form>
        </Panel>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ billing */

type SubView = {
  scope: "personal" | "organization";
  organization_id: string | null;
  plan: { code: string; name: string; entitlements: Record<string, unknown> };
  subscription: {
    id: string;
    plan: string;
    status: string;
    current_period_start: string;
    current_period_end: string;
    cancel_at_period_end: boolean;
    scheduled_plan: string | null;
  } | null;
  usage: { scans_today: number; daily_limit: number };
  provider: string;
};
type Payment = { id: string; plan: string; amount_kzt: number; currency: string; status: string; kind: string; provider: string; created_at: string; paid_at: string | null; failure_reason: string | null };

export function BillingPage() {
  const { d, t, href, date, kzt } = useI18n();
  const { org, orgId } = useSession();
  const router = useRouter();
  const scopeQuery = orgId ? { organization_id: orgId } : {};
  const sub = useLoad(() => api<SubView>("/billing/subscription", { query: scopeQuery }), [orgId]);
  const plans = useLoad(() => api<Plan[]>("/billing/plans", { personal: true }), []);
  const pays = useLoad(() => api<Payment[]>("/billing/payments", { query: scopeQuery }), [orgId]);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const canManage = !org || org.role === "owner" || org.role === "admin";

  async function checkout(plan: string) {
    setBusy(plan);
    setErr(null);
    try {
      const out = await api<{ session_id: string }>("/billing/checkout", {
        method: "POST",
        body: { plan, ...(orgId ? { organization_id: orgId } : {}) },
        headers: { "Idempotency-Key": `${plan}-${orgId ?? "me"}-${crypto.randomUUID()}` },
      });
      router.push(href(`/app/billing/checkout/${out.session_id}`));
    } catch (e) {
      setErr(e);
      setBusy(null);
    }
  }

  async function setCancel(cancel: boolean) {
    setBusy("cancel");
    setErr(null);
    try {
      await api(cancel ? "/billing/subscription/cancel" : "/billing/subscription/resume", { method: "POST", body: orgId ? { organization_id: orgId } : {} });
      setConfirmCancel(false);
      await sub.reload();
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(null);
    }
  }

  const s = sub.data;
  const current = s?.plan.code ?? "free";
  const offer = (plans.data ?? []).filter((p) => p.code !== "free" && p.code !== current && (orgId ? p.code === "business" : true));

  return (
    <>
      <PageHeader title={d.billing.title} intro={s ? (s.scope === "organization" && org ? t(d.billing.scopeOrg, { org: org.name }) : d.billing.scopePersonal) : undefined} />
      <Notice tone="info" className="mb-5">
        {d.pricing.sandboxNote}
      </Notice>
      {err ? <ErrorBox error={err} /> : null}
      {sub.error ? <ErrorBox error={sub.error} onRetry={sub.reload} /> : null}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Panel>
          <PanelHeader title={d.billing.current} />
          {!s ? (
            <LoadingBlock rows={3} />
          ) : (
            <div className="space-y-3 p-5">
              <p className="font-display text-2xl font-semibold text-fg">{s.plan.name}</p>
              <p className="text-sm text-muted">{t(d.billing.usage, { used: s.usage.scans_today, limit: s.usage.daily_limit })}</p>
              {s.subscription ? (
                <>
                  <p className="text-sm text-fg">
                    {s.subscription.cancel_at_period_end ? t(d.billing.ends, { d: date(s.subscription.current_period_end) }) : t(d.billing.renews, { d: date(s.subscription.current_period_end) })}
                  </p>
                  {canManage ? (
                    s.subscription.cancel_at_period_end ? (
                      <Button variant="secondary" loading={busy === "cancel"} onClick={() => setCancel(false)}>
                        {d.billing.resume}
                      </Button>
                    ) : (
                      <Button variant="ghost" onClick={() => setConfirmCancel(true)}>
                        {d.billing.cancel}
                      </Button>
                    )
                  ) : null}
                </>
              ) : (
                <p className="text-sm text-muted">{d.billing.noSub}</p>
              )}
              {!canManage ? <Notice tone="warn">{d.billing.ownerOnly}</Notice> : null}
            </div>
          )}
        </Panel>
        <div className="space-y-4">
          {offer.map((p) => (
            <Panel key={p.code} className="flex flex-wrap items-center justify-between gap-4 p-5">
              <div>
                <p className="font-semibold text-fg">{p.name}</p>
                <p className="text-sm text-muted">
                  {kzt(p.price_kzt)} {d.common.perMonth}
                  {typeof p.entitlements.daily_scan_limit === "number" ? `, ${t(d.pricing.perDay, { n: p.entitlements.daily_scan_limit })}` : ""}
                </p>
              </div>
              <Button onClick={() => checkout(p.code)} loading={busy === p.code} disabled={!canManage || !!busy}>
                {t(d.billing.upgrade, { plan: p.name })}
              </Button>
            </Panel>
          ))}
        </div>
      </div>
      <Panel className="mt-5">
        <PanelHeader title={d.billing.payments} />
        {!pays.data ? (
          pays.error ? (
            <div className="p-4">
              <ErrorBox error={pays.error} onRetry={pays.reload} />
            </div>
          ) : (
            <LoadingBlock rows={2} />
          )
        ) : pays.data.length === 0 ? (
          <p className="px-5 py-6 text-sm text-muted">{d.billing.noPayments}</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>{d.common.date}</Th>
                <Th>{d.admin.plan}</Th>
                <Th>{d.billing.amount}</Th>
                <Th>{d.common.status}</Th>
              </tr>
            </thead>
            <tbody>
              {pays.data.map((p) => (
                <tr key={p.id}>
                  <Td className="whitespace-nowrap text-muted">{date(p.created_at, true)}</Td>
                  <Td>{p.plan}</Td>
                  <Td className="tabular-nums">{kzt(p.amount_kzt)}</Td>
                  <Td>
                    <Badge tone={p.status === "succeeded" ? "ok" : p.status === "failed" ? "danger" : "neutral"}>
                      {(d.billing.pstatus as Record<string, string>)[p.status] ?? p.status}
                    </Badge>
                    {p.provider === "sandbox" ? <span className="ml-2 text-xs text-muted">{d.common.sandbox}</span> : null}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Panel>
      <ConfirmDialog
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        onConfirm={() => setCancel(true)}
        busy={busy === "cancel"}
        title={d.billing.cancel}
        text={s?.subscription ? t(d.billing.cancelConfirm, { d: date(s.subscription.current_period_end) }) : undefined}
      />
    </>
  );
}

type PaySession = {
  session_id: string;
  status: "open" | "succeeded" | "failed" | "expired" | string;
  plan: string;
  plan_name: string;
  amount_kzt: number;
  currency: string;
  organization: { id: string; name: string } | string | null;
  failure_reason: string | null;
  sandbox: boolean;
};

/** The backend keeps a payment "pending" (or "created") until the signed webhook settles it. */
const isOpen = (status: string) => status === "pending" || status === "created" || status === "open";

export function CheckoutPage({ sessionId }: { sessionId: string }) {
  const { d, t, href, kzt } = useI18n();
  const { refresh } = useSession();
  const ps = useLoad(() => api<PaySession>(`/sandbox-pay/sessions/${sessionId}`, { personal: true }), [sessionId]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);

  async function complete(outcome: "success" | "failure") {
    setBusy(true);
    setErr(null);
    try {
      await api(`/sandbox-pay/sessions/${sessionId}/complete`, { method: "POST", body: { outcome }, personal: true });
      // The webhook is processed asynchronously; poll briefly for the final status.
      for (let i = 0; i < 10; i++) {
        const s = await api<PaySession>(`/sandbox-pay/sessions/${sessionId}`, { personal: true });
        ps.setData(s);
        if (!isOpen(s.status)) break;
        await new Promise((r) => setTimeout(r, 600));
      }
      await refresh();
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  }

  const s = ps.data;
  const orgName = s && s.organization ? (typeof s.organization === "string" ? s.organization : s.organization.name) : null;

  return (
    <div className="mx-auto max-w-lg">
      <Panel className="overflow-hidden">
        <div className="flex items-center justify-between gap-3 border-b border-warn/40 bg-warn/10 px-5 py-3">
          <p className="font-semibold text-fg">{d.billing.checkoutTitle}</p>
          <Badge tone="warn">{d.common.sandbox}</Badge>
        </div>
        <div className="space-y-5 p-5">
          {ps.error ? (
            <ErrorBox error={ps.error} onRetry={ps.reload} />
          ) : !s ? (
            <LoadingBlock rows={3} />
          ) : (
            <>
              <div>
                <p className="text-sm text-muted">{t(d.billing.payFor, { plan: s.plan_name })}</p>
                {orgName ? <p className="text-sm text-muted">{orgName}</p> : null}
                <p className="mt-1 font-display text-3xl font-semibold tabular-nums text-fg">{kzt(s.amount_kzt)}</p>
                <p className="mt-2 text-sm text-muted">{isOpen(s.status) ? d.billing.sessionStatus.open : ((d.billing.sessionStatus as Record<string, string>)[s.status] ?? s.status)}</p>
              </div>
              {isOpen(s.status) ? (
                <>
                  <p className="text-sm text-muted">{d.billing.checkoutText}</p>
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <Button onClick={() => complete("success")} loading={busy}>
                      {busy ? d.billing.processing : d.billing.simulateSuccess}
                    </Button>
                    <Button variant="secondary" onClick={() => complete("failure")} disabled={busy}>
                      {d.billing.simulateFailure}
                    </Button>
                  </div>
                </>
              ) : s.status === "succeeded" ? (
                <Notice tone="info" title={d.billing.successTitle}>
                  {t(d.billing.successText, { plan: s.plan_name })}
                </Notice>
              ) : (
                <Notice tone="warn" title={d.billing.failedTitle}>
                  {d.billing.failedText}
                </Notice>
              )}
              {err ? <ErrorBox error={err} /> : null}
              <LinkButton href={href("/app/billing")} variant="ghost">
                {d.billing.toBilling}
              </LinkButton>
            </>
          )}
        </div>
      </Panel>
    </div>
  );
}

/* ------------------------------------------------------------------ assistant */

type Conv = { id: string; title: string; locale: string; scan_id: string | null; created_at: string; updated_at: string; message_count: number };
type Msg = { id: string; role: "user" | "assistant" | string; content: string; sources: { title?: string; id?: string; slug?: string }[] | null; provider: string | null; flagged_injection: boolean; created_at: string };

export function AssistantPage() {
  const { d, t, locale, date } = useI18n();
  const params = useSearchParams();
  const scanParam = params.get("scan");
  const convs = useLoad(() => api<{ items: Conv[] }>("/assistant/conversations", { personal: true }), []);
  const [active, setActive] = useState<string | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [mode, setMode] = useState<string | null>(null);
  const [left, setLeft] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [toDelete, setToDelete] = useState<string | null>(null);
  const started = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  const open = useCallback(async (id: string) => {
    setActive(id);
    setErr(null);
    try {
      const c = await api<Conv & { messages: Msg[] }>(`/assistant/conversations/${id}`, { personal: true });
      setMessages(c.messages);
    } catch (e) {
      setErr(e);
    }
  }, []);

  const create = useCallback(
    async (scanId?: string | null) => {
      setErr(null);
      try {
        const c = await api<Conv>("/assistant/conversations", { method: "POST", body: { locale, ...(scanId ? { scan_id: scanId } : {}) }, personal: true });
        await convs.reload();
        setActive(c.id);
        setMessages([]);
      } catch (e) {
        setErr(e);
      }
    },
    [locale, convs],
  );

  useEffect(() => {
    if (started.current || !convs.data) return;
    started.current = true;
    // One-off bootstrap after the conversation list arrives: open the latest chat or start one about a scan.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (scanParam) void create(scanParam);
    else if (convs.data.items[0]) void open(convs.data.items[0].id);
  }, [convs.data, scanParam, create, open]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const content = text.trim();
    if (!content) return;
    setBusy(true);
    setErr(null);
    try {
      let cid = active;
      if (!cid) {
        const c = await api<Conv>("/assistant/conversations", { method: "POST", body: { locale }, personal: true });
        cid = c.id;
        setActive(cid);
      }
      const out = await api<{ user_message: Msg; message: Msg; mode: string; quota: { used: number; limit: number } }>(`/assistant/conversations/${cid}/messages`, {
        method: "POST",
        body: { content, locale },
        personal: true,
      });
      setMessages((m) => [...m, out.user_message, out.message]);
      setMode(out.mode);
      setLeft(Math.max(0, out.quota.limit - out.quota.used));
      setText("");
      void convs.reload();
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!toDelete) return;
    try {
      await api(`/assistant/conversations/${toDelete}`, { method: "DELETE", personal: true });
      if (toDelete === active) {
        setActive(null);
        setMessages([]);
      }
      setToDelete(null);
      await convs.reload();
    } catch (e) {
      setErr(e);
    }
  }

  const activeConv = convs.data?.items.find((c) => c.id === active);

  return (
    <>
      <PageHeader title={d.assistant.title} intro={d.assistant.intro} />
      <div className="grid gap-5 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <Panel as="div" className="h-fit">
          <div className="border-b border-line p-3">
            <Button variant="secondary" className="w-full" onClick={() => create(null)}>
              <Plus className="size-4" aria-hidden />
              {d.assistant.newChat}
            </Button>
          </div>
          <nav aria-label={d.assistant.chats}>
            {!convs.data ? (
              <LoadingBlock rows={3} />
            ) : convs.data.items.length === 0 ? (
              <p className="p-4 text-sm text-muted">{d.assistant.noChats}</p>
            ) : (
              <ul className="max-h-[28rem] overflow-y-auto p-2">
                {convs.data.items.map((c) => (
                  <li key={c.id} className="group flex items-center">
                    <button
                      onClick={() => open(c.id)}
                      aria-current={c.id === active ? "true" : undefined}
                      className={cx(
                        "min-w-0 flex-1 rounded-lg px-3 py-2 text-left text-sm transition",
                        c.id === active ? "bg-accent-soft text-fg" : "text-muted hover:bg-surface-2 hover:text-fg",
                      )}
                    >
                      <span className="block truncate">{c.title || d.assistant.newChat}</span>
                      <span className="text-xs text-muted">{date(c.updated_at)}</span>
                    </button>
                    <button onClick={() => setToDelete(c.id)} className="rounded-md p-2 text-muted opacity-60 hover:text-danger group-hover:opacity-100" aria-label={d.assistant.deleteChat}>
                      <Trash2 className="size-3.5" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </nav>
        </Panel>

        <Panel as="div" className="flex min-h-[32rem] flex-col">
          {activeConv?.scan_id ? (
            <div className="border-b border-line px-5 py-2.5 text-sm text-muted">{d.assistant.aboutScan}</div>
          ) : null}
          <div className="flex-1 space-y-4 overflow-y-auto p-5" aria-live="polite">
            {messages.length === 0 ? (
              <EmptyState icon={<Bot className="size-5" aria-hidden />} title={d.assistant.start} text={d.assistant.disclaimer} />
            ) : (
              messages.map((m) => (
                <div key={m.id} className={cx("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                  <div
                    className={cx(
                      "max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed [overflow-wrap:anywhere]",
                      m.role === "user" ? "bg-accent text-accent-ink" : "border border-line bg-surface-2 text-fg",
                    )}
                  >
                    <p className="whitespace-pre-wrap">{m.content}</p>
                    {m.flagged_injection ? <p className="mt-2 text-xs text-warn">{d.assistant.injection}</p> : null}
                    {m.role !== "user" && m.sources && m.sources.length ? (
                      <p className="mt-2 text-xs text-muted">
                        {d.assistant.sources}: {m.sources.map((s) => s.title ?? s.slug ?? s.id).filter(Boolean).join(", ")}
                      </p>
                    ) : null}
                    {m.role !== "user" && m.provider ? (
                      <p className="mt-1 text-xs text-muted">{m.provider === "knowledge_base" || m.provider === "none" ? d.assistant.kbMode : d.assistant.llmMode}</p>
                    ) : null}
                  </div>
                </div>
              ))
            )}
            {busy ? <p className="text-sm text-muted">{d.assistant.thinking}</p> : null}
            <div ref={endRef} />
          </div>
          <form onSubmit={send} className="space-y-2 border-t border-line p-4">
            {err ? <ErrorBox error={err} /> : null}
            <label htmlFor="as-text" className="sr-only">
              {d.assistant.placeholder}
            </label>
            <div className="flex items-end gap-2">
              <Textarea
                id="as-text"
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={d.assistant.placeholder}
                maxLength={4000}
                className="min-h-12 flex-1"
                rows={2}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    (e.currentTarget.form as HTMLFormElement | null)?.requestSubmit();
                  }
                }}
              />
              <Button type="submit" loading={busy} aria-label={d.assistant.send} className="h-12">
                <Send className="size-4" aria-hidden />
              </Button>
            </div>
            <p className="text-xs text-muted">
              {d.assistant.disclaimer}
              {mode ? ` ${mode === "llm" ? d.assistant.llmMode : d.assistant.kbMode}.` : ""}
              {left !== null ? ` ${t(d.assistant.left, { n: left })}` : ""}
            </p>
          </form>
        </Panel>
      </div>
      <ConfirmDialog open={!!toDelete} onClose={() => setToDelete(null)} onConfirm={remove} title={d.assistant.deleteChat} confirmLabel={d.common.delete} />
    </>
  );
}
