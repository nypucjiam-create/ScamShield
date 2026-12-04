"use client";

import { useEffect, useRef, useState } from "react";
import { Ban, Download, ShieldCheck, Users, X } from "lucide-react";
import { api, buildUrl } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { Avatar } from "./admin-dashboard";
import type { Insights } from "./admin-insights";
import { useLoad } from "./app-pages";
import { Button, ConfirmDialog, ErrorBox, Input, LoadingBlock, Pager, Select } from "./ui";

type Paged<T> = { items: T[]; total: number; page: number; page_size: number };
type Person = {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  is_active: boolean;
  is_demo: boolean;
  created_at: string;
  last_login_at: string | null;
  scan_count: number;
  plan?: string;
  verified?: boolean;
};
type Summary = {
  id: string;
  email: string;
  full_name: string;
  locale: string;
  roles: string[];
  is_active: boolean;
  is_demo: boolean;
  verified: boolean;
  locked: boolean;
  created_at: string;
  last_login_at: string | null;
  scans: {
    total: number;
    high: number;
    by_type: Record<string, number>;
    by_category: Record<string, number>;
    weekly: { week: string; scans: number }[];
  };
  plan: { code: string; status?: string; period_end?: string | null };
  payments: { count: number; total_kzt: number };
  organizations: { name: string; role: string }[];
  active_sessions: number;
};
type Status = "" | "active" | "disabled";

const idx = (i: number) => ({ "--i": i }) as React.CSSProperties;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/* ------------------------------------------------------------------ drawer */

function PersonDrawer({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { d, t, date, num, kzt } = useI18n();
  const ref = useRef<HTMLDialogElement>(null);
  const sum = useLoad(() => (id ? api<Summary>(`/admin/users/${id}/summary`, { personal: true }) : Promise.resolve(null)), [id]);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (id && !el.open) el.showModal();
    if (!id && el.open) el.close();
  }, [id]);
  const s = sum.data;
  const names = d.scanTypes as Record<string, { name: string }>;
  const max = s ? Math.max(1, ...s.scans.weekly.map((w) => w.scans)) : 1;
  return (
    <dialog
      ref={ref}
      className="adm-drawer"
      aria-label={s ? t(d.admin.people.details, { email: s.email }) : d.admin.people.title}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {id ? (
        <div>
          <div className="adm-drawer-head">
            <button type="button" className="adm-round absolute right-3 top-3 text-[color:var(--bar-ink)]" onClick={onClose} aria-label={d.common.close}>
              <X className="size-5" aria-hidden />
            </button>
            <p className="text-sm text-[color:var(--bar-muted)]">{d.admin.people.title}</p>
            {s ? (
              <div className="mt-3 flex items-center gap-4">
                <Avatar name={s.full_name || s.email} size="4rem" />
                <div className="min-w-0">
                  <h2 className="truncate text-xl font-medium">{s.full_name || s.email}</h2>
                  <p className="truncate text-sm text-[color:var(--bar-muted)]">{s.email}</p>
                  <p className="mt-2 flex flex-wrap gap-1.5">
                    {s.roles.includes("admin") ? (
                      <span className="adm-chip" data-tone="admin">
                        {d.admin.roleAdmin}
                      </span>
                    ) : null}
                    <span className="adm-chip" data-tone={s.plan.code === "free" ? undefined : s.plan.code}>
                      {s.plan.code === "free" ? d.admin.ins.free : cap(s.plan.code)}
                    </span>
                    {!s.is_active ? (
                      <span className="adm-chip" data-tone="off">
                        {d.admin.disabled}
                      </span>
                    ) : null}
                  </p>
                </div>
              </div>
            ) : null}
          </div>
          <div className="space-y-4 p-4">
            {sum.error ? <ErrorBox error={sum.error} onRetry={sum.reload} /> : null}
            {!s && !sum.error ? <LoadingBlock rows={5} /> : null}
            {s ? (
              <>
                <dl className="grid grid-cols-2 gap-2">
                  {[
                    [d.admin.people.scans, num(s.scans.total)],
                    [d.admin.people.high, num(s.scans.high)],
                    [d.admin.people.paid, kzt(s.payments.total_kzt)],
                    [d.admin.people.sessions, num(s.active_sessions)],
                  ].map(([l, v], i) => (
                    <div key={l} className="adm-in rounded-2xl bg-surface px-4 py-3" style={idx(i)}>
                      <dt className="text-sm text-muted">{l}</dt>
                      <dd className="text-xl font-semibold tabular-nums">{v}</dd>
                    </div>
                  ))}
                </dl>
                <section className="rounded-2xl bg-surface p-4">
                  <h3 className="text-sm font-medium">{d.admin.people.weekly}</h3>
                  <div className="adm-spark mt-3" aria-hidden>
                    {s.scans.weekly.map((w, i) => (
                      <span
                        key={w.week}
                        style={{
                          ...idx(i),
                          height: `${Math.max(4, (w.scans / max) * 100)}%`,
                        }}
                        data-zero={w.scans ? undefined : ""}
                        title={`${date(w.week)}: ${num(w.scans)}`}
                      />
                    ))}
                  </div>
                  <ul className="sr-only">
                    {s.scans.weekly.map((w) => (
                      <li key={w.week}>
                        {date(w.week)}: {num(w.scans)}
                      </li>
                    ))}
                  </ul>
                </section>
                {Object.keys(s.scans.by_type).length ? (
                  <section className="rounded-2xl bg-surface p-4">
                    <h3 className="mb-2 text-sm font-medium">{d.admin.people.byType}</h3>
                    <ul className="flex flex-wrap gap-1.5">
                      {Object.entries(s.scans.by_type).map(([k, v]) => (
                        <li key={k} className="adm-chip">
                          {names[k]?.name ?? k}: {num(v)}
                        </li>
                      ))}
                    </ul>
                  </section>
                ) : null}
                <section className="rounded-2xl bg-surface p-4">
                  <h3 className="mb-2 text-sm font-medium">{d.admin.people.orgs}</h3>
                  {s.organizations.length ? (
                    <ul className="space-y-1 text-sm">
                      {s.organizations.map((o) => (
                        <li key={o.name} className="flex justify-between gap-3">
                          <span className="truncate">{o.name}</span>
                          <span className="text-muted">{o.role}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-sm text-muted">{d.admin.people.noOrgs}</p>
                  )}
                </section>
                <ul className="space-y-1 px-1 text-sm text-muted">
                  <li>{s.verified ? d.admin.people.verified : d.admin.people.notVerified}</li>
                  {s.locked ? <li className="text-[color:var(--coral)]">{d.admin.people.locked}</li> : null}
                  <li>{t(d.admin.people.joined, { date: date(s.created_at) })}</li>
                  <li>
                    {t(d.admin.people.lastSeen, {
                      date: s.last_login_at ? date(s.last_login_at, true) : d.admin.people.never,
                    })}
                  </li>
                </ul>
                <p className="flex gap-2 rounded-2xl bg-surface-2 p-3 text-sm text-muted">
                  <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
                  {d.admin.people.privacy}
                </p>
              </>
            ) : null}
          </div>
        </div>
      ) : null}
    </dialog>
  );
}

/* ------------------------------------------------------------------ page */

export function AdminPeople({ initialQuery }: { initialQuery: string }) {
  const { d, t, date, num } = useI18n();
  const { me } = useSession();
  const [q, setQ] = useState(initialQuery);
  const [query, setQuery] = useState(initialQuery);
  const [role, setRole] = useState("");
  const [status, setStatus] = useState<Status>("");
  const [page, setPage] = useState(1);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  // A change of role or a deactivation waits here for confirmation.
  const [ask, setAsk] = useState<{
    user: Person;
    body: { admin: boolean } | { is_active: false };
  } | null>(null);
  const filters = {
    q: query || undefined,
    role: role || undefined,
    status: status || undefined,
  };
  const list = useLoad(
    () =>
      api<Paged<Person>>("/admin/users", {
        query: { ...filters, page, page_size: 25 },
        personal: true,
      }),
    [query, role, status, page],
  );
  const ins = useLoad(() => api<Insights>("/admin/insights", { personal: true }), []);
  const a = ins.data?.audience;
  const pageMax = list.data ? Math.max(1, ...list.data.items.map((u) => u.scan_count)) : 1;

  async function patch(id: string, body: Record<string, boolean>) {
    setErr(null);
    setBusy(true);
    try {
      await api(`/admin/users/${id}`, {
        method: "PATCH",
        body,
        personal: true,
      });
      await Promise.all([list.reload(), ins.reload()]);
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
      setAsk(null);
    }
  }
  const pick = (s: Status) => {
    setPage(1);
    setStatus(s);
  };
  const reset = () => {
    setQ("");
    setQuery("");
    setRole("");
    pick("");
  };
  const words = !ask
    ? null
    : "is_active" in ask.body
      ? [d.admin.disableTitle, d.admin.disableText, d.admin.disable]
      : ask.body.admin
        ? [d.admin.roleToAdminTitle, d.admin.roleToAdminText, d.admin.makeAdmin]
        : [d.admin.roleToUserTitle, d.admin.roleToUserText, d.admin.removeAdmin];
  const tiles = [
    {
      v: a?.total,
      l: d.admin.people.stTotal,
      icon: Users,
      tone: "var(--brand-soft)",
      on: !status,
      go: () => pick(""),
    },
    {
      v: a ? a.total - a.disabled : undefined,
      l: d.admin.people.stActive,
      icon: ShieldCheck,
      tone: "#c9ecd9",
      on: status === "active",
      go: () => pick("active"),
    },
    {
      v: a?.disabled,
      l: d.admin.people.stDisabled,
      icon: Ban,
      tone: "#f6d3c6",
      on: status === "disabled",
      go: () => pick("disabled"),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="adm-tiles">
        {tiles.map((x, i) => (
          <button key={x.l} type="button" className="adm-tile adm-in" style={idx(i)} aria-pressed={x.on} onClick={x.go}>
            <x.icon className="adm-tile-ico" style={{ "--tone": x.tone } as React.CSSProperties} aria-hidden />
            <b>{x.v === undefined ? "–" : num(x.v)}</b>
            <span>{x.l}</span>
          </button>
        ))}
      </div>

      <div className="adm-tools">
        <form
          className="flex min-w-0 flex-1 basis-72 gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setPage(1);
            setQuery(q);
          }}
        >
          <label htmlFor="au-q" className="sr-only">
            {d.history.query}
          </label>
          <Input id="au-q" name="q" type="search" autoComplete="off" spellCheck={false} value={q} onChange={(e) => setQ(e.target.value)} placeholder={`${d.common.email}…`} />
          <Button type="submit" variant="secondary">
            {d.history.apply}
          </Button>
        </form>
        <label htmlFor="au-role" className="sr-only">
          {d.admin.role}
        </label>
        <div className="w-full sm:w-52">
          <Select
            id="au-role"
            value={role}
            onChange={(e) => {
              setPage(1);
              setRole(e.target.value);
            }}
          >
            <option value="">{d.admin.allRoles}</option>
            <option value="user">{d.admin.roleUser}</option>
            <option value="admin">{d.admin.roleAdmin}</option>
          </Select>
        </div>
        <label htmlFor="au-status" className="sr-only">
          {d.admin.people.status}
        </label>
        <div className="w-full sm:w-52">
          <Select id="au-status" value={status} onChange={(e) => pick(e.target.value as Status)}>
            <option value="">{d.admin.people.statusAll}</option>
            <option value="active">{d.admin.statusActive}</option>
            <option value="disabled">{d.admin.disabled}</option>
          </Select>
        </div>
        <a className="adm-pill ml-auto" data-tone="brand" href={buildUrl("/admin/users-export.csv", filters)} download title={d.admin.people.exportHint}>
          <Download className="size-4" aria-hidden />
          {d.admin.people.export}
        </a>
      </div>

      {err ? <ErrorBox error={err} /> : null}

      <div className="adm-people">
        {!list.data ? (
          list.error ? (
            <ErrorBox error={list.error} onRetry={list.reload} />
          ) : (
            <LoadingBlock rows={6} />
          )
        ) : (
          <>
            <p className="px-3 pb-1 pt-2 text-sm text-muted" aria-live="polite">
              {t(d.admin.people.found, { n: num(list.data.total) })}
            </p>
            {list.data.items.length === 0 ? (
              <div className="flex flex-col items-start gap-3 p-4">
                <p className="text-muted">{d.admin.people.empty}</p>
                <Button variant="secondary" size="sm" onClick={reset}>
                  {d.admin.people.reset}
                </Button>
              </div>
            ) : null}
            <ul>
              {list.data.items.map((u, i) => {
                const isAdmin = u.roles.includes("admin");
                const self = u.id === me?.user.id;
                const plan = u.plan ?? "free";
                return (
                  <li key={u.id} className="adm-person adm-in" style={idx(Math.min(i, 12))}>
                    <button type="button" className="adm-who-btn min-w-0" onClick={() => setOpen(u.id)} aria-label={t(d.admin.people.details, { email: u.email })}>
                      <Avatar name={u.full_name || u.email} size="2.75rem" />
                      <span className="min-w-0">
                        <span className="adm-who-name block truncate font-medium">{u.full_name || u.email}</span>
                        <span className="block truncate text-sm text-muted">{u.full_name ? u.email : " "}</span>
                      </span>
                    </button>
                    <p className="flex flex-wrap items-center gap-1.5">
                      {isAdmin ? (
                        <span className="adm-chip" data-tone="admin">
                          {d.admin.roleAdmin}
                        </span>
                      ) : null}
                      <span className="adm-chip" data-tone={plan === "free" ? undefined : plan}>
                        {plan === "free" ? d.admin.ins.free : cap(plan)}
                      </span>
                      {!u.is_active ? (
                        <span className="adm-chip" data-tone="off">
                          {d.admin.disabled}
                        </span>
                      ) : null}
                      {self ? <span className="adm-chip">{d.admin.you}</span> : null}
                    </p>
                    <div className="text-sm">
                      <div className="adm-mini">
                        <span className="adm-hbar" aria-hidden>
                          <span
                            style={{
                              ...idx(i),
                              width: `${(u.scan_count / pageMax) * 100}%`,
                              background: "var(--brand)",
                            }}
                          />
                        </span>
                        <span>
                          <span className="text-muted">{d.admin.people.checks}:</span> {num(u.scan_count)}
                        </span>
                      </div>
                      <p className="mt-0.5 text-muted">
                        {d.admin.lastLogin}: {u.last_login_at ? date(u.last_login_at) : d.admin.people.never}
                      </p>
                    </div>
                    <div>
                      {self ? (
                        <span className="text-sm text-muted">{d.admin.roleAdmin}</span>
                      ) : (
                        <Select
                          aria-label={`${d.admin.role}: ${u.email}`}
                          value={isAdmin ? "admin" : "user"}
                          disabled={busy}
                          onChange={(e) =>
                            setAsk({
                              user: u,
                              body: { admin: e.target.value === "admin" },
                            })
                          }
                        >
                          <option value="user">{d.admin.roleUser}</option>
                          <option value="admin">{d.admin.roleAdmin}</option>
                        </Select>
                      )}
                    </div>
                    <div className="lg:text-right">
                      {!self ? (
                        <Button size="sm" variant="secondary" disabled={busy} onClick={() => (u.is_active ? setAsk({ user: u, body: { is_active: false } }) : void patch(u.id, { is_active: true }))}>
                          {u.is_active ? d.admin.disable : d.admin.enable}
                        </Button>
                      ) : null}
                    </div>
                  </li>
                );
              })}
            </ul>
            <div className="px-2 pb-2">
              <Pager page={page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
            </div>
          </>
        )}
      </div>

      <PersonDrawer id={open} onClose={() => setOpen(null)} />
      <ConfirmDialog
        open={ask !== null}
        onClose={() => setAsk(null)}
        onConfirm={() => {
          if (ask) void patch(ask.user.id, { ...ask.body });
        }}
        title={ask && words ? t(words[0], { email: ask.user.email }) : ""}
        text={words?.[1] ?? ""}
        confirmLabel={words?.[2] ?? d.common.confirm}
        busy={busy}
      />
    </div>
  );
}
