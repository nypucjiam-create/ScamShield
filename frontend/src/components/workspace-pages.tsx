"use client";

import Link from "next/link";
import { useState } from "react";
import { Building2, KeyRound } from "lucide-react";
import { api, RISK_CATEGORIES, SCAN_TYPES, type RiskCategory } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { useLoad } from "./app-pages";
import { CategoryMix, HBars } from "./charts";
import {
  Badge,
  Button,
  ConfirmDialog,
  CopyButton,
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

type Org = { id: string; name: string; slug: string; industry: string | null; contact_email: string | null; created_at: string; role: string; is_demo: boolean };
type OrgDetail = Org & { plan: { code: string; name: string; entitlements: Record<string, unknown> }; seats: { used: number; pending_invites: number; limit: number } };
type OrgStats = {
  totals: { scans: number; high_risk: number; avg_score: number | null; last_7_days: number };
  by_category: Record<RiskCategory, number>;
  by_type: Record<string, number>;
};
type Usage = { today: number; daily_limit: number; plan: string; series: { date: string; scans: number }[] };

const INDUSTRIES = ["retail", "finance", "education", "government", "healthcare", "it", "logistics", "other"];

function useRoleLabel() {
  const { d } = useI18n();
  return (r: string) => (d.business.roles as Record<string, string>)[r] ?? r;
}

/* ------------------------------------------------------------------ overview */

function CreateOrg({ onCreated }: { onCreated: (id: string) => void }) {
  const { d } = useI18n();
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("other");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const org = await api<Org>("/orgs", { method: "POST", body: { name, industry }, personal: true });
      onCreated(org.id);
    } catch (e2) {
      setErr(e2);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-4 p-5 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] sm:items-end">
      <Field label={d.business.orgName} htmlFor="o-name">
        <Input id="o-name" required minLength={2} maxLength={120} autoComplete="organization" value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label={d.business.industry} htmlFor="o-ind">
        <Select id="o-ind" value={industry} onChange={(e) => setIndustry(e.target.value)}>
          {INDUSTRIES.map((i) => (
            <option key={i} value={i}>
              {(d.business.industries as Record<string, string>)[i] ?? i}
            </option>
          ))}
        </Select>
      </Field>
      <Button type="submit" loading={busy}>
        {d.business.create}
      </Button>
      {err ? (
        <div className="sm:col-span-3">
          <ErrorBox error={err} />
        </div>
      ) : null}
    </form>
  );
}

function BulkCheck({ max }: { max: number }) {
  const { d, t, href, locale } = useI18n();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [out, setOut] = useState<{ value: string; ok: boolean; id?: string; risk_score?: number; risk_category?: RiskCategory; error?: string }[] | null>(null);
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!lines.length) return;
    setBusy(true);
    setErr(null);
    try {
      const items = lines.slice(0, max).map((v) => ({ type: /^(https?:\/\/|www\.)\S+$/i.test(v) ? "url" : "message", value: v }));
      const res = await api<{ items: { ok: boolean; id?: string; risk_score?: number; risk_category?: RiskCategory; error?: string }[] }>("/scans/bulk", {
        method: "POST",
        body: { items, locale },
      });
      setOut(res.items.map((r, i) => ({ ...r, value: items[i].value })));
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel>
      <PanelHeader title={d.business.bulkTitle} sub={t(d.business.bulkText, { n: max })} />
      <form onSubmit={run} className="space-y-3 p-5">
        <label htmlFor="bulk" className="sr-only">
          {d.business.bulkTitle}
        </label>
        <Textarea id="bulk" rows={6} value={text} onChange={(e) => setText(e.target.value)} maxLength={max * 2000} className="font-mono text-sm" />
        <div className="flex items-center gap-3">
          <Button type="submit" loading={busy} disabled={!lines.length || lines.length > max}>
            {d.business.bulkRun}
          </Button>
          <span className={cx("text-sm tabular-nums", lines.length > max ? "text-danger" : "text-muted")}>
            {lines.length} / {max}
          </span>
        </div>
        {err ? <ErrorBox error={err} /> : null}
      </form>
      {out ? (
        <ul className="divide-y divide-line border-t border-line">
          {out.map((r, i) => (
            <li key={i} className="flex items-center gap-3 px-5 py-2.5 text-sm">
              <span className="min-w-0 flex-1 truncate text-fg [overflow-wrap:anywhere]">{r.value}</span>
              {r.ok && r.id && r.risk_category ? (
                <Link href={href(`/app/scans/${r.id}`)} className="shrink-0">
                  <RiskBadge category={r.risk_category} score={r.risk_score} />
                </Link>
              ) : (
                <Badge tone="danger">{r.error ?? "error"}</Badge>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </Panel>
  );
}

export function BusinessPage() {
  const { d, t, href, num, date } = useI18n();
  const { orgId, selectOrg, refresh } = useSession();
  const orgs = useLoad(() => api<Org[]>("/orgs", { personal: true }), []);
  const detail = useLoad(() => (orgId ? api<OrgDetail>(`/orgs/${orgId}`, { personal: true }) : Promise.resolve(null)), [orgId]);
  const stats = useLoad(() => (orgId ? api<OrgStats>(`/orgs/${orgId}/stats`, { query: { days: 30 }, personal: true }) : Promise.resolve(null)), [orgId]);
  const usage = useLoad(() => (orgId ? api<Usage>(`/orgs/${orgId}/usage`, { personal: true }) : Promise.resolve(null)), [orgId]);
  const roleLabel = useRoleLabel();

  async function created(id: string) {
    await refresh();
    await selectOrg(id);
    await orgs.reload();
  }

  const o = detail.data;
  const bulkMax = Number(o?.plan.entitlements.bulk_max ?? 0);

  return (
    <>
      <PageHeader title={d.business.title} intro={o ? o.name : undefined} />
      <div className="space-y-5">
        {o ? (
          <>
            {o.plan.code !== "business" ? (
              <Notice tone="warn">
                {d.business.planNeeded}{" "}
                <Link className="font-medium text-accent hover:underline" href={href("/app/billing")}>
                  {d.common.upgrade}
                </Link>
              </Notice>
            ) : null}
            <StatStrip
              items={[
                { label: d.admin.plan, value: o.plan.name, sub: roleLabel(o.role) },
                { label: d.business.members, value: `${o.seats.used} / ${o.seats.limit}`, sub: t(d.business.seats, { n: o.seats.used, m: o.seats.limit }) },
                { label: d.business.usage, value: usage.data ? `${num(usage.data.today)} / ${num(usage.data.daily_limit)}` : "—" },
                {
                  label: d.business.stats,
                  value: stats.data ? num(stats.data.totals.scans) : "—",
                  sub: stats.data ? `${d.dashboard.highRisk}: ${num(stats.data.totals.high_risk)}` : undefined,
                },
              ]}
            />
            {stats.data && stats.data.totals.scans > 0 ? (
              <div className="grid gap-5 lg:grid-cols-2">
                <Panel>
                  <PanelHeader title={d.dashboard.byCategory} />
                  <div className="p-5">
                    <CategoryMix counts={stats.data.by_category} />
                  </div>
                </Panel>
                <Panel>
                  <PanelHeader title={d.dashboard.byType} />
                  <div className="p-5">
                    <HBars rows={SCAN_TYPES.filter((tp) => (stats.data!.by_type[tp] ?? 0) > 0).map((tp) => ({ label: d.scanTypes[tp].name, value: stats.data!.by_type[tp] ?? 0 }))} />
                  </div>
                </Panel>
              </div>
            ) : null}
            {bulkMax > 0 ? <BulkCheck max={bulkMax} /> : null}
          </>
        ) : orgId && detail.loading ? (
          <Panel>
            <LoadingBlock rows={4} />
          </Panel>
        ) : detail.error ? (
          <ErrorBox error={detail.error} onRetry={detail.reload} />
        ) : null}

        <Panel>
          <PanelHeader title={orgs.data && orgs.data.length > 0 ? d.nav.business : d.business.noOrgTitle} sub={orgs.data && orgs.data.length > 0 ? undefined : d.business.noOrgText} />
          {!orgs.data ? (
            <LoadingBlock rows={2} />
          ) : (
            <>
              {orgs.data.length > 0 ? (
                <ul className="divide-y divide-line border-b border-line">
                  {orgs.data.map((org) => (
                    <li key={org.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                      <Building2 className="size-4 text-muted" aria-hidden />
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium text-fg">{org.name}</span>
                        <span className="text-xs text-muted">
                          {roleLabel(org.role)}, {date(org.created_at)}
                        </span>
                      </span>
                      {org.id === orgId ? (
                        <Badge tone="accent">{d.business.active}</Badge>
                      ) : (
                        <Button size="sm" variant="secondary" onClick={() => selectOrg(org.id)}>
                          {d.business.switchTo}
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              ) : null}
              <CreateOrg onCreated={created} />
            </>
          )}
        </Panel>
      </div>
    </>
  );
}

function NeedOrg() {
  const { d, href } = useI18n();
  return (
    <Panel>
      <EmptyState icon={<Building2 className="size-5" aria-hidden />} title={d.business.noOrgTitle} text={d.business.noOrgText} action={<LinkButton href={href("/app/business")}>{d.nav.business}</LinkButton>} />
    </Panel>
  );
}

/* ------------------------------------------------------------------ team */

type Member = { user_id: string; email: string; full_name: string; role: string; joined_at: string; scans_30d: number };
type Invite = { id: string; email: string; role: string; created_at: string; expires_at: string; expired: boolean };

export function TeamPage() {
  const { d, t, date, num, locale } = useI18n();
  const { me, org, orgId } = useSession();
  const members = useLoad(() => (orgId ? api<Member[]>(`/orgs/${orgId}/members`, { personal: true }) : Promise.resolve([])), [orgId]);
  const canManage = org?.role === "owner" || org?.role === "admin";
  const invites = useLoad(() => (orgId && canManage ? api<Invite[]>(`/orgs/${orgId}/invitations`, { personal: true }) : Promise.resolve([])), [orgId, canManage]);
  const [form, setForm] = useState({ email: "", role: "member" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [devLink, setDevLink] = useState<string | null>(null);
  const [toRemove, setToRemove] = useState<Member | null>(null);
  const roleLabel = useRoleLabel();

  if (!orgId || !org) return <NeedOrg />;

  async function invite(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    setDevLink(null);
    try {
      const out = await api<{ dev_invite_link?: string }>(`/orgs/${orgId}/invitations`, { method: "POST", body: { ...form, locale }, personal: true });
      setForm({ email: "", role: "member" });
      if (out.dev_invite_link) setDevLink(out.dev_invite_link);
      await invites.reload();
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  async function act(fn: () => Promise<unknown>) {
    setErr(null);
    try {
      await fn();
      await Promise.all([members.reload(), invites.reload()]);
    } catch (e) {
      setErr(e);
    }
  }

  return (
    <>
      <PageHeader title={d.nav.team} intro={org.name} />
      <div className="space-y-5">
        {err ? <ErrorBox error={err} /> : null}
        {canManage ? (
          <Panel>
            <PanelHeader title={d.business.invite} />
            <form onSubmit={invite} className="grid gap-4 p-5 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] sm:items-end">
              <Field label={d.business.inviteEmail} htmlFor="i-email">
                <Input id="i-email" type="email" required autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
              </Field>
              <Field label={d.business.inviteRole} htmlFor="i-role">
                <Select id="i-role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                  <option value="member">{roleLabel("member")}</option>
                  {org.role === "owner" ? <option value="admin">{roleLabel("admin")}</option> : null}
                </Select>
              </Field>
              <Button type="submit" loading={busy}>
                {d.business.invite}
              </Button>
            </form>
            {devLink ? (
              <div className="px-5 pb-5">
                <Notice tone="info" title={d.business.invited}>
                  <p>{d.business.devLink}</p>
                  <div className="mt-2 flex items-center gap-2">
                    <code className="min-w-0 flex-1 truncate rounded bg-surface-2 px-2 py-1 text-xs">{devLink}</code>
                    <CopyButton value={devLink} />
                  </div>
                </Notice>
              </div>
            ) : null}
          </Panel>
        ) : null}

        <Panel>
          <PanelHeader title={d.business.members} />
          {members.error ? (
            <div className="p-4">
              <ErrorBox error={members.error} onRetry={members.reload} />
            </div>
          ) : !members.data ? (
            <LoadingBlock rows={3} />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>{d.common.name}</Th>
                  <Th>{d.business.inviteRole}</Th>
                  <Th>{d.business.joined}</Th>
                  <Th>{d.business.scans30}</Th>
                  <Th>
                    <span className="sr-only">{d.common.actions}</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {members.data.map((m) => {
                  const self = m.user_id === me?.user.id;
                  const editable = org.role === "owner" && m.role !== "owner" && !self;
                  const removable = canManage && m.role !== "owner" && !self && !(org.role === "admin" && m.role === "admin");
                  return (
                    <tr key={m.user_id}>
                      <Td>
                        <p className="font-medium">{m.full_name || m.email}</p>
                        <p className="text-xs text-muted">{m.email}</p>
                      </Td>
                      <Td>
                        {editable ? (
                          <>
                            <label htmlFor={`r-${m.user_id}`} className="sr-only">
                              {d.business.inviteRole}
                            </label>
                            <Select
                              id={`r-${m.user_id}`}
                              value={m.role}
                              className="h-9 w-36"
                              onChange={(e) => act(() => api(`/orgs/${orgId}/members/${m.user_id}`, { method: "PATCH", body: { role: e.target.value }, personal: true }))}
                            >
                              <option value="member">{roleLabel("member")}</option>
                              <option value="admin">{roleLabel("admin")}</option>
                            </Select>
                          </>
                        ) : (
                          <Badge tone={m.role === "owner" ? "accent" : "neutral"}>{roleLabel(m.role)}</Badge>
                        )}
                      </Td>
                      <Td className="whitespace-nowrap text-muted">{date(m.joined_at)}</Td>
                      <Td className="tabular-nums">{num(m.scans_30d)}</Td>
                      <Td className="text-right">
                        {removable ? (
                          <Button size="sm" variant="ghost" onClick={() => setToRemove(m)}>
                            {d.business.remove}
                          </Button>
                        ) : null}
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </Table>
          )}
        </Panel>

        {canManage && invites.data && invites.data.length > 0 ? (
          <Panel>
            <PanelHeader title={d.business.pending} />
            <ul className="divide-y divide-line">
              {invites.data.map((i) => (
                <li key={i.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                  <span className="min-w-0 flex-1">
                    <span className="block text-fg">{i.email}</span>
                    <span className="text-xs text-muted">
                      {roleLabel(i.role)}, {t(d.history.expires, { d: date(i.expires_at) })}
                    </span>
                  </span>
                  {i.expired ? <Badge tone="warn">{d.billing.sessionStatus.expired}</Badge> : null}
                  <Button size="sm" variant="ghost" onClick={() => act(() => api(`/orgs/${orgId}/invitations/${i.id}`, { method: "DELETE", personal: true }))}>
                    {d.business.revokeInvite}
                  </Button>
                </li>
              ))}
            </ul>
          </Panel>
        ) : null}
      </div>
      <ConfirmDialog
        open={!!toRemove}
        onClose={() => setToRemove(null)}
        onConfirm={async () => {
          const m = toRemove;
          setToRemove(null);
          if (m) await act(() => api(`/orgs/${orgId}/members/${m.user_id}`, { method: "DELETE", personal: true }));
        }}
        title={d.business.remove}
        text={toRemove ? t(d.business.removeConfirm, { name: toRemove.full_name || toRemove.email }) : undefined}
        confirmLabel={d.business.remove}
      />
    </>
  );
}

/* ------------------------------------------------------------------ API keys */

type ApiKey = { id: string; name: string; prefix: string; scopes: string[]; created_at: string; last_used_at: string | null; expires_at: string | null; revoked_at: string | null };

export function ApiKeysPage() {
  const { d, date, href } = useI18n();
  const { me, org, orgId } = useSession();
  const keys = useLoad(() => (orgId ? api<ApiKey[]>(`/orgs/${orgId}/api-keys`, { personal: true }) : Promise.resolve([])), [orgId]);
  const [name, setName] = useState("");
  const [days, setDays] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [fresh, setFresh] = useState<string | null>(null);
  const [toRevoke, setToRevoke] = useState<string | null>(null);
  // Rendered client-side only (inside AppShell, after the session loads).
  const origin = typeof window !== "undefined" ? window.location.origin : "";

  if (!orgId || !org) return <NeedOrg />;
  const canManage = org.role === "owner" || org.role === "admin";
  const apiAccess = !!me?.plan.entitlements.api_access;

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const out = await api<ApiKey & { key: string }>(`/orgs/${orgId}/api-keys`, {
        method: "POST",
        body: { name, ...(days ? { expires_in_days: Number(days) } : {}) },
        personal: true,
      });
      setFresh(out.key);
      setName("");
      setDays("");
      await keys.reload();
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  async function revoke() {
    const id = toRevoke;
    setToRevoke(null);
    if (!id) return;
    try {
      await api(`/orgs/${orgId}/api-keys/${id}`, { method: "DELETE", personal: true });
      await keys.reload();
    } catch (e) {
      setErr(e);
    }
  }

  const example = `curl -X POST ${origin || "http://localhost:3000"}/api/v1/scans/url \\
  -H "X-API-Key: ssk_..." \\
  -H "Content-Type: application/json" \\
  -d '{"url": "https://example.kz/login"}'`;

  return (
    <>
      <PageHeader title={d.business.apiTitle} intro={d.business.apiIntro} />
      <div className="space-y-5">
        {!apiAccess ? (
          <Notice tone="warn">
            {d.business.planNeeded}{" "}
            <Link className="font-medium text-accent hover:underline" href={href("/app/billing")}>
              {d.common.upgrade}
            </Link>
          </Notice>
        ) : null}
        {err ? <ErrorBox error={err} /> : null}
        {fresh ? (
          <Notice tone="warn" title={d.business.keyOnce}>
            <div className="mt-2 flex items-center gap-2">
              <code className="min-w-0 flex-1 break-all rounded bg-surface-2 px-2 py-1 text-xs">{fresh}</code>
              <CopyButton value={fresh} />
            </div>
          </Notice>
        ) : null}
        {canManage && apiAccess ? (
          <Panel>
            <PanelHeader title={d.business.createKey} />
            <form onSubmit={create} className="grid gap-4 p-5 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] sm:items-end">
              <Field label={d.business.keyName} htmlFor="k-name">
                <Input id="k-name" required maxLength={80} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
              <Field label={d.reports.days} htmlFor="k-days" optional>
                <Input id="k-days" type="number" min={1} max={365} value={days} onChange={(e) => setDays(e.target.value)} />
              </Field>
              <Button type="submit" loading={busy}>
                {d.business.createKey}
              </Button>
            </form>
          </Panel>
        ) : null}
        <Panel>
          {keys.error ? (
            <div className="p-4">
              <ErrorBox error={keys.error} onRetry={keys.reload} />
            </div>
          ) : !keys.data ? (
            <LoadingBlock rows={3} />
          ) : keys.data.length === 0 ? (
            <EmptyState icon={<KeyRound className="size-5" aria-hidden />} title={d.business.apiTitle} text={d.business.rate} />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>{d.business.keyName}</Th>
                  <Th>{d.business.prefix}</Th>
                  <Th>{d.common.created}</Th>
                  <Th>{d.business.lastUsed}</Th>
                  <Th>
                    <span className="sr-only">{d.common.actions}</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {keys.data.map((k) => (
                  <tr key={k.id} className={k.revoked_at ? "opacity-60" : undefined}>
                    <Td className="font-medium">{k.name}</Td>
                    <Td>
                      <code className="text-xs">{k.prefix}…</code>
                    </Td>
                    <Td className="whitespace-nowrap text-muted">{date(k.created_at)}</Td>
                    <Td className="whitespace-nowrap text-muted">{k.last_used_at ? date(k.last_used_at, true) : "—"}</Td>
                    <Td className="text-right">
                      {k.revoked_at ? (
                        <Badge>{d.business.revoked}</Badge>
                      ) : canManage ? (
                        <Button size="sm" variant="ghost" onClick={() => setToRevoke(k.id)}>
                          {d.business.revoke}
                        </Button>
                      ) : null}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Panel>
        <Panel>
          <PanelHeader title={d.business.example} sub={d.business.rate} />
          <div className="relative p-5">
            <pre className="overflow-x-auto rounded-lg bg-surface-2 p-4 text-xs leading-relaxed text-fg">{example}</pre>
          </div>
        </Panel>
      </div>
      <ConfirmDialog open={!!toRevoke} onClose={() => setToRevoke(null)} onConfirm={revoke} title={d.business.revoke} text={d.business.revokeConfirm} confirmLabel={d.business.revoke} />
    </>
  );
}

/* ------------------------------------------------------------------ admin */

type Paged<T> = { items: T[]; total: number; page: number; page_size: number };
const ADMIN_TABS = ["overview", "users", "orgs", "subscriptions", "payments", "audit", "indicators", "settings", "models", "plans"] as const;
type AdminTab = (typeof ADMIN_TABS)[number];

function JsonCell({ value }: { value: unknown }) {
  const s = JSON.stringify(value);
  return <code className="block max-w-[28rem] truncate text-xs text-muted" title={s}>{s}</code>;
}

function AdminOverview() {
  const { d, num, kzt } = useI18n();
  const stats = useLoad(
    () =>
      api<{
        users: { total: number; active: number };
        organizations: number;
        active_subscriptions: Record<string, number>;
        revenue_kzt_sandbox: number;
        scans: { total: number; today_utc: number; by_type: Record<string, number>; by_category: Record<string, number> };
      }>("/admin/stats", { personal: true }),
    [],
  );
  const health = useLoad(() => api<Record<string, unknown>>("/admin/health", { personal: true }), []);
  const s = stats.data;
  if (stats.error) return <ErrorBox error={stats.error} onRetry={stats.reload} />;
  if (!s) return <LoadingBlock rows={4} />;
  const subs = Object.values(s.active_subscriptions).reduce((a, b) => a + b, 0);
  const cats = Object.fromEntries(RISK_CATEGORIES.map((c) => [c, s.scans.by_category[c] ?? 0])) as Record<RiskCategory, number>;
  return (
    <div className="space-y-5">
      <StatStrip
        items={[
          { label: d.admin.users, value: num(s.users.total), sub: `${d.admin.active}: ${num(s.users.active)}` },
          { label: d.admin.tabs.orgs, value: num(s.organizations) },
          {
            label: d.admin.activeSubs,
            value: num(subs),
            sub: Object.entries(s.active_subscriptions)
              .map(([k, v]) => `${k}: ${v}`)
              .join(", "),
          },
          { label: d.admin.revenue, value: kzt(s.revenue_kzt_sandbox), sub: `${d.admin.scansToday}: ${num(s.scans.today_utc)}` },
        ]}
      />
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel>
          <PanelHeader title={d.dashboard.byCategory} />
          <div className="p-5">
            <CategoryMix counts={cats} />
          </div>
        </Panel>
        <Panel>
          <PanelHeader title={d.admin.health} />
          {health.data ? (
            <dl className="divide-y divide-line text-sm">
              {Object.entries(health.data)
                .filter(([k]) => k !== "models")
                .map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between gap-3 px-5 py-2.5">
                    <dt className="text-muted">{k}</dt>
                    <dd className="text-right">
                      {typeof v === "object" ? <JsonCell value={v} /> : <Badge tone={v === "ok" || v === true ? "ok" : v === "unavailable" || v === false ? "warn" : "neutral"}>{String(v)}</Badge>}
                    </dd>
                  </div>
                ))}
            </dl>
          ) : (
            <LoadingBlock rows={4} />
          )}
        </Panel>
      </div>
    </div>
  );
}

function AdminUsers() {
  const { d, date, num } = useI18n();
  const { me } = useSession();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [err, setErr] = useState<unknown>(null);
  const list = useLoad(
    () =>
      api<Paged<{ id: string; email: string; full_name: string; roles: string[]; is_active: boolean; is_demo: boolean; created_at: string; last_login_at: string | null; scan_count: number }>>(
        "/admin/users",
        { query: { q: query, page, page_size: 25 }, personal: true },
      ),
    [query, page],
  );
  async function patch(id: string, body: Record<string, boolean>) {
    setErr(null);
    try {
      await api(`/admin/users/${id}`, { method: "PATCH", body, personal: true });
      await list.reload();
    } catch (e) {
      setErr(e);
    }
  }
  return (
    <div className="space-y-4">
      <form
        className="flex max-w-md gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setQuery(q);
        }}
      >
        <label htmlFor="au-q" className="sr-only">
          {d.history.query}
        </label>
        <Input id="au-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={d.common.email} />
        <Button type="submit" variant="secondary">
          {d.history.apply}
        </Button>
      </form>
      {err ? <ErrorBox error={err} /> : null}
      <Panel>
        {!list.data ? (
          list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : <LoadingBlock rows={5} />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>{d.common.email}</Th>
                  <Th>{d.common.status}</Th>
                  <Th>{d.common.created}</Th>
                  <Th>{d.admin.lastLogin}</Th>
                  <Th>{d.dashboard.scans}</Th>
                  <Th>
                    <span className="sr-only">{d.common.actions}</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((u) => {
                  const isAdmin = u.roles.includes("admin");
                  const self = u.id === me?.user.id;
                  return (
                    <tr key={u.id}>
                      <Td>
                        <p className="font-medium">{u.email}</p>
                        <p className="flex flex-wrap gap-1 text-xs text-muted">
                          {u.roles.map((r) => (
                            <span key={r}>{r}</span>
                          ))}
                          {u.is_demo ? <Badge>demo</Badge> : null}
                        </p>
                      </Td>
                      <Td>
                        <Badge tone={u.is_active ? "ok" : "warn"}>{u.is_active ? d.admin.active : d.admin.disable}</Badge>
                      </Td>
                      <Td className="whitespace-nowrap text-muted">{date(u.created_at)}</Td>
                      <Td className="whitespace-nowrap text-muted">{u.last_login_at ? date(u.last_login_at, true) : "—"}</Td>
                      <Td className="tabular-nums">{num(u.scan_count)}</Td>
                      <Td className="whitespace-nowrap text-right">
                        {!self ? (
                          <div className="flex justify-end gap-2">
                            <Button size="sm" variant="secondary" onClick={() => patch(u.id, { is_active: !u.is_active })}>
                              {u.is_active ? d.admin.disable : d.admin.enable}
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => patch(u.id, { admin: !isAdmin })}>
                              {isAdmin ? d.admin.removeAdmin : d.admin.makeAdmin}
                            </Button>
                          </div>
                        ) : null}
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </Table>
            <Pager page={page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Panel>
    </div>
  );
}

/** Generic read-only paged table for admin lists. */
function AdminList<T extends Record<string, unknown>>({ path, columns, extraQuery }: { path: string; columns: { key: string; label: string; render?: (row: T) => React.ReactNode }[]; extraQuery?: Record<string, string> }) {
  const [page, setPage] = useState(1);
  const q = JSON.stringify(extraQuery ?? {});
  const [lastQ, setLastQ] = useState(q);
  if (lastQ !== q) {
    setLastQ(q);
    setPage(1);
  }
  const list = useLoad(() => api<Paged<T>>(path, { query: { ...(extraQuery ?? {}), page, page_size: 25 }, personal: true }), [path, page, q]);
  return (
    <Panel>
      {!list.data ? (
        list.error ? (
          <div className="p-4">
            <ErrorBox error={list.error} onRetry={list.reload} />
          </div>
        ) : (
          <LoadingBlock rows={5} />
        )
      ) : (
        <>
          <Table>
            <thead>
              <tr>
                {columns.map((c) => (
                  <Th key={c.key}>{c.label}</Th>
                ))}
              </tr>
            </thead>
            <tbody>
              {list.data.items.length === 0 ? (
                <tr>
                  <Td colSpan={columns.length} className="text-muted">
                    —
                  </Td>
                </tr>
              ) : (
                list.data.items.map((row, i) => (
                  <tr key={String(row.id ?? i)}>
                    {columns.map((c) => (
                      <Td key={c.key} className="whitespace-nowrap">
                        {c.render ? c.render(row) : String(row[c.key] ?? "—")}
                      </Td>
                    ))}
                  </tr>
                ))
              )}
            </tbody>
          </Table>
          <Pager page={page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>
      )}
    </Panel>
  );
}

function AdminAudit() {
  const { d, date } = useI18n();
  const [draft, setDraft] = useState("");
  const [action, setAction] = useState("");
  return (
    <div className="space-y-4">
      <form
        className="flex max-w-md gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setAction(draft.trim());
        }}
      >
        <label htmlFor="aa-q" className="sr-only">
          {d.admin.filterAction}
        </label>
        <Input id="aa-q" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={d.admin.filterAction} />
        <Button type="submit" variant="secondary">
          {d.history.apply}
        </Button>
      </form>
      <AdminList<Record<string, unknown>>
        path="/admin/audit-logs"
        extraQuery={action ? { action } : undefined}
        columns={[
          { key: "created_at", label: d.common.date, render: (r) => date(String(r.created_at), true) },
          { key: "action", label: d.admin.action, render: (r) => <code className="text-xs">{String(r.action)}</code> },
          { key: "actor_email", label: d.admin.actor, render: (r) => String(r.actor_email ?? r.actor_type ?? "—") },
          { key: "target_type", label: d.admin.target, render: (r) => `${r.target_type ?? "—"}${r.target_id ? ` ${String(r.target_id).slice(0, 8)}` : ""}` },
          { key: "meta", label: "meta", render: (r) => <JsonCell value={r.meta} /> },
        ]}
      />
    </div>
  );
}

function AdminIndicators() {
  const { d, locale } = useI18n();
  const list = useLoad(() => api<{ code: string; category: string; kind: string; default_weight: number; severity: string; enabled: boolean; title_i18n: Record<string, string> }[]>("/admin/indicators", { personal: true }), []);
  const [err, setErr] = useState<unknown>(null);
  const [weights, setWeights] = useState<Record<string, string>>({});
  async function patch(code: string, body: Record<string, unknown>) {
    setErr(null);
    try {
      await api(`/admin/indicators/${code}`, { method: "PATCH", body, personal: true });
      await list.reload();
    } catch (e) {
      setErr(e);
    }
  }
  return (
    <div className="space-y-4">
      {err ? <ErrorBox error={err} /> : null}
      <Panel>
        {!list.data ? (
          <LoadingBlock rows={6} />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>{d.common.name}</Th>
                <Th>{d.admin.severity}</Th>
                <Th>{d.admin.weight}</Th>
                <Th>{d.admin.enabled}</Th>
              </tr>
            </thead>
            <tbody>
              {list.data.map((i) => (
                <tr key={i.code}>
                  <Td>
                    <p className="font-medium">{i.title_i18n[locale] ?? i.title_i18n.en ?? i.code}</p>
                    <p className="text-xs text-muted">
                      <code>{i.code}</code>, {i.category}
                    </p>
                  </Td>
                  <Td>
                    <Badge tone={i.severity === "high" || i.severity === "critical" ? "danger" : i.severity === "medium" ? "warn" : "neutral"}>{i.severity}</Badge>
                  </Td>
                  <Td>
                    <form
                      className="flex items-center gap-2"
                      onSubmit={(e) => {
                        e.preventDefault();
                        const v = Number(weights[i.code]);
                        if (!Number.isNaN(v)) void patch(i.code, { default_weight: v });
                      }}
                    >
                      <label htmlFor={`w-${i.code}`} className="sr-only">
                        {d.admin.weight}
                      </label>
                      <Input
                        id={`w-${i.code}`}
                        type="number"
                        min={0}
                        max={0.95}
                        step={0.01}
                        className="h-9 w-24"
                        value={weights[i.code] ?? String(i.default_weight)}
                        onChange={(e) => setWeights({ ...weights, [i.code]: e.target.value })}
                      />
                      {weights[i.code] !== undefined && Number(weights[i.code]) !== i.default_weight ? (
                        <Button size="sm" type="submit">
                          {d.common.save}
                        </Button>
                      ) : null}
                    </form>
                  </Td>
                  <Td>
                    <Button size="sm" variant={i.enabled ? "secondary" : "ghost"} onClick={() => patch(i.code, { enabled: !i.enabled })} aria-pressed={i.enabled}>
                      {i.enabled ? d.admin.enabled : d.admin.enable}
                    </Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Panel>
    </div>
  );
}

function SettingEditor({ s, onSaved }: { s: { key: string; value: unknown; description: string }; onSaved: () => void }) {
  const { d } = useI18n();
  const [text, setText] = useState(() => JSON.stringify(s.value, null, 2));
  const [err, setErr] = useState<unknown>(null);
  const [invalid, setInvalid] = useState(false);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setSaved(false);
    let value: unknown;
    try {
      value = JSON.parse(text);
      setInvalid(false);
    } catch {
      setInvalid(true);
      return;
    }
    setBusy(true);
    try {
      await api(`/admin/settings/${s.key}`, { method: "PUT", body: { value }, personal: true });
      setSaved(true);
      onSaved();
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Panel>
      <PanelHeader title={s.key} sub={s.description} />
      <form onSubmit={save} className="space-y-3 p-5">
        <Field label={d.admin.value} htmlFor={`set-${s.key}`} error={invalid ? d.admin.invalidJson : undefined}>
          <Textarea id={`set-${s.key}`} rows={Math.min(12, text.split("\n").length + 1)} className="font-mono text-xs" value={text} onChange={(e) => setText(e.target.value)} spellCheck={false} />
        </Field>
        {err ? <ErrorBox error={err} /> : null}
        <div className="flex items-center gap-3">
          <Button type="submit" size="sm" loading={busy}>
            {d.common.save}
          </Button>
          {saved ? (
            <span role="status" className="text-sm text-ok">
              {d.common.saved}
            </span>
          ) : null}
        </div>
      </form>
    </Panel>
  );
}

function AdminSettings() {
  const list = useLoad(() => api<{ key: string; value: unknown; default: unknown; description: string }[]>("/admin/settings", { personal: true }), []);
  if (list.error) return <ErrorBox error={list.error} onRetry={list.reload} />;
  if (!list.data) return <LoadingBlock rows={4} />;
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      {list.data.map((s) => (
        <SettingEditor key={s.key} s={s} onSaved={() => undefined} />
      ))}
    </div>
  );
}

function AdminModels() {
  const { d, date } = useI18n();
  const list = useLoad(
    () =>
      api<{ items: { id: string; name: string; version: string; task: string; algorithm: string; metrics: Record<string, unknown>; artifact_sha256: string; is_active: boolean; trained_at: string | null }[]; status: unknown }>(
        "/admin/models",
        { personal: true },
      ),
    [],
  );
  const [err, setErr] = useState<unknown>(null);
  async function activate(id: string) {
    setErr(null);
    try {
      await api(`/admin/models/${id}`, { method: "POST", body: { action: "activate" }, personal: true });
      await list.reload();
    } catch (e) {
      setErr(e);
    }
  }
  const pick = (m: Record<string, unknown>) => {
    const test = (m.test ?? m) as Record<string, unknown>;
    return ["f1", "precision", "recall", "roc_auc", "accuracy"]
      .filter((k) => typeof test[k] === "number")
      .map((k) => `${k} ${(test[k] as number).toFixed(3)}`)
      .join(", ");
  };
  return (
    <div className="space-y-4">
      <Notice tone="info">{d.admin.syntheticNote}</Notice>
      {err ? <ErrorBox error={err} /> : null}
      <Panel>
        {!list.data ? (
          list.error ? <ErrorBox error={list.error} onRetry={list.reload} /> : <LoadingBlock rows={3} />
        ) : list.data.items.length === 0 ? (
          <p className="px-5 py-6 text-sm text-muted">—</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>{d.common.name}</Th>
                <Th>{d.admin.metrics}</Th>
                <Th>{d.common.created}</Th>
                <Th>{d.common.status}</Th>
              </tr>
            </thead>
            <tbody>
              {list.data.items.map((m) => (
                <tr key={m.id}>
                  <Td>
                    <p className="font-medium">
                      {m.name} <span className="text-muted">{m.version}</span>
                    </p>
                    <p className="text-xs text-muted">
                      {m.task}, {m.algorithm}
                    </p>
                  </Td>
                  <Td className="text-xs text-muted">{pick(m.metrics) || <JsonCell value={m.metrics} />}</Td>
                  <Td className="whitespace-nowrap text-muted">{m.trained_at ? date(m.trained_at) : "—"}</Td>
                  <Td>
                    {m.is_active ? (
                      <Badge tone="ok">{d.admin.isActive}</Badge>
                    ) : (
                      <Button size="sm" variant="secondary" onClick={() => activate(m.id)}>
                        {d.admin.activate}
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Panel>
    </div>
  );
}

function AdminPlans() {
  const { d, kzt } = useI18n();
  const list = useLoad(() => api<{ code: string; name: string; price_kzt: number; is_active: boolean; entitlements: Record<string, unknown> }[]>("/admin/plans", { personal: true }), []);
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [err, setErr] = useState<unknown>(null);
  async function patch(code: string, body: Record<string, unknown>) {
    setErr(null);
    try {
      await api(`/admin/plans/${code}`, { method: "PATCH", body, personal: true });
      await list.reload();
    } catch (e) {
      setErr(e);
    }
  }
  return (
    <div className="space-y-4">
      {err ? <ErrorBox error={err} /> : null}
      <div className="grid gap-4 lg:grid-cols-3">
        {!list.data ? (
          <LoadingBlock rows={3} />
        ) : (
          list.data.map((p) => (
            <Panel key={p.code} className="space-y-4 p-5">
              <div className="flex items-center justify-between">
                <p className="font-semibold text-fg">{p.name}</p>
                <Badge tone={p.is_active ? "ok" : "warn"}>{p.is_active ? d.admin.active : d.admin.disable}</Badge>
              </div>
              <p className="font-display text-2xl font-semibold tabular-nums">{kzt(p.price_kzt)}</p>
              {p.code !== "free" ? (
                <form
                  className="flex items-end gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const v = Number(prices[p.code]);
                    if (Number.isInteger(v) && v >= 0) void patch(p.code, { price_kzt: v });
                  }}
                >
                  <Field label={d.admin.price} htmlFor={`pp-${p.code}`}>
                    <Input id={`pp-${p.code}`} type="number" min={0} step={1} className="w-32" value={prices[p.code] ?? String(p.price_kzt)} onChange={(e) => setPrices({ ...prices, [p.code]: e.target.value })} />
                  </Field>
                  <Button type="submit" size="sm" variant="secondary">
                    {d.common.save}
                  </Button>
                </form>
              ) : null}
              <dl className="space-y-1 text-xs">
                {Object.entries(p.entitlements).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3">
                    <dt className="text-muted">{k}</dt>
                    <dd className="truncate text-right text-fg">{Array.isArray(v) ? v.join(", ") : String(v)}</dd>
                  </div>
                ))}
              </dl>
              {p.code !== "free" ? (
                <Button size="sm" variant="ghost" onClick={() => patch(p.code, { is_active: !p.is_active })}>
                  {p.is_active ? d.admin.disable : d.admin.enable}
                </Button>
              ) : null}
            </Panel>
          ))
        )}
      </div>
    </div>
  );
}

export function AdminPage() {
  const { d, date, kzt } = useI18n();
  // Rendered client-side only (inside AppShell, after the session loads), so the hash is readable.
  const [tab, setTab] = useState<AdminTab>(() => {
    const h = (typeof window !== "undefined" ? window.location.hash.slice(1) : "") as AdminTab;
    return ADMIN_TABS.includes(h) ? h : "overview";
  });
  function choose(t: AdminTab) {
    setTab(t);
    history.replaceState(null, "", `#${t}`);
  }
  return (
    <>
      <PageHeader title={d.admin.title} intro={d.admin.note} />
      <nav aria-label={d.admin.title} className="-mx-1 mb-5 flex gap-1 overflow-x-auto px-1 pb-1">
        {ADMIN_TABS.map((t) => (
          <button
            key={t}
            onClick={() => choose(t)}
            aria-current={tab === t ? "page" : undefined}
            className={cx(
              "h-9 shrink-0 rounded-lg px-3 text-sm font-medium transition",
              tab === t ? "bg-accent-soft text-fg" : "text-muted hover:bg-surface-2 hover:text-fg",
            )}
          >
            {d.admin.tabs[t]}
          </button>
        ))}
      </nav>
      {tab === "overview" ? <AdminOverview /> : null}
      {tab === "users" ? <AdminUsers /> : null}
      {tab === "orgs" ? (
        <AdminList<Record<string, unknown>>
          path="/admin/orgs"
          columns={[
            { key: "name", label: d.common.name, render: (r) => <span className="font-medium">{String(r.name)}</span> },
            { key: "plan", label: d.admin.plan },
            { key: "members", label: d.admin.members },
            { key: "industry", label: d.business.industry },
            { key: "created_at", label: d.common.created, render: (r) => date(String(r.created_at)) },
          ]}
        />
      ) : null}
      {tab === "subscriptions" ? (
        <AdminList<Record<string, unknown>>
          path="/admin/subscriptions"
          columns={[
            { key: "plan", label: d.admin.plan },
            { key: "subject", label: d.admin.subject },
            { key: "status", label: d.common.status, render: (r) => <Badge tone={r.status === "active" ? "ok" : "neutral"}>{String(r.status)}</Badge> },
            { key: "current_period_end", label: d.admin.periodEnd, render: (r) => date(String(r.current_period_end)) },
            { key: "cancel_at_period_end", label: d.billing.cancel, render: (r) => (r.cancel_at_period_end ? "✓" : "—") },
          ]}
        />
      ) : null}
      {tab === "payments" ? (
        <AdminList<Record<string, unknown>>
          path="/admin/payments"
          columns={[
            { key: "created_at", label: d.common.date, render: (r) => date(String(r.created_at), true) },
            { key: "plan", label: d.admin.plan },
            { key: "amount_kzt", label: d.billing.amount, render: (r) => kzt(Number(r.amount_kzt)) },
            { key: "status", label: d.common.status, render: (r) => <Badge tone={r.status === "succeeded" ? "ok" : r.status === "failed" ? "danger" : "neutral"}>{String(r.status)}</Badge> },
            { key: "provider", label: "provider" },
          ]}
        />
      ) : null}
      {tab === "audit" ? <AdminAudit /> : null}
      {tab === "indicators" ? <AdminIndicators /> : null}
      {tab === "settings" ? <AdminSettings /> : null}
      {tab === "models" ? <AdminModels /> : null}
      {tab === "plans" ? <AdminPlans /> : null}
    </>
  );
}

