"use client";

import { useState } from "react";
import { Inbox, Mail } from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useLoad } from "./app-pages";
import { ReplyBox, STATUS_TONE as TONE, TICKET_STATUSES as STATUSES, TicketThread, type ThreadMessage, type TicketStatus as Status } from "./support-chat";
import { Badge, cx, EmptyState, ErrorBox, LoadingBlock, Pager, Panel, Select } from "./ui";

type TicketRow = { id: string; topic: string; name: string; status: Status; registered: boolean; created_at: string };
type Ticket = TicketRow & { email: string; message: string; can_reply: boolean; messages: ThreadMessage[] };
type Page = { items: TicketRow[]; total: number; page: number; page_size: number; counts: Record<Status, number> };

/**
 * Support tickets from the contact form. The list shows who wrote and about what, never the text:
 * the message is fetched only when an admin opens one ticket, and the API records that view in the audit log.
 */
export function AdminTickets({ openId, onOpen }: { openId: string | null; onOpen: (id: string | null) => void }) {
  const { d, date } = useI18n();
  const t = d.admin.tickets;
  const [status, setStatus] = useState<Status | "">("open");
  const [topic, setTopic] = useState("");
  const [page, setPage] = useState(1);
  const list = useLoad(
    () => api<Page>("/admin/tickets", { query: { page, page_size: 20, ...(status ? { status } : {}), ...(topic ? { topic } : {}) }, personal: true }),
    [page, status, topic],
  );
  const topicName = (code: string) => (d.contact.topics as Record<string, string>)[code] ?? code;

  function filter(next: Status | "") {
    setStatus(next);
    setPage(1);
  }

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <Panel className="min-w-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-4">
          <div role="group" aria-label={d.common.status} className="flex flex-wrap gap-1">
            {(["", ...STATUSES] as const).map((s) => (
              <button
                key={s || "all"}
                type="button"
                onClick={() => filter(s)}
                aria-pressed={status === s}
                className={cx(
                  "cursor-pointer rounded-full px-3 py-1.5 text-sm font-medium transition-colors",
                  status === s ? "bg-fg text-bg" : "text-muted hover:bg-surface-2 hover:text-fg",
                )}
              >
                {s ? t.status[s] : t.all}
                {s && list.data ? <span className="ml-1.5 tabular-nums opacity-70">{list.data.counts[s]}</span> : null}
              </button>
            ))}
          </div>
          <label htmlFor="tk-topic" className="sr-only">
            {t.topic}
          </label>
          <Select
            id="tk-topic"
            className="ml-auto h-9 w-auto min-w-0 text-sm"
            value={topic}
            onChange={(e) => {
              setTopic(e.target.value);
              setPage(1);
            }}
          >
            <option value="">{t.allTopics}</option>
            {Object.keys(d.contact.topics).map((code) => (
              <option key={code} value={code}>
                {topicName(code)}
              </option>
            ))}
          </Select>
        </div>
        {list.error ? (
          <div className="p-4">
            <ErrorBox error={list.error} onRetry={list.reload} />
          </div>
        ) : !list.data ? (
          <LoadingBlock rows={5} />
        ) : list.data.items.length === 0 ? (
          <EmptyState icon={<Inbox className="size-5" aria-hidden />} title={t.empty} />
        ) : (
          <>
            <ul className="divide-y divide-line">
              {list.data.items.map((row) => (
                <li key={row.id}>
                  <button
                    type="button"
                    onClick={() => onOpen(row.id)}
                    aria-current={openId === row.id ? "true" : undefined}
                    className={cx("flex w-full cursor-pointer flex-col gap-1 px-4 py-3 text-left transition-colors hover:bg-surface-2", openId === row.id && "bg-surface-2")}
                  >
                    <span className="flex items-center justify-between gap-3">
                      <span className="min-w-0 truncate font-medium text-fg">{row.name}</span>
                      <Badge tone={TONE[row.status]}>{t.status[row.status]}</Badge>
                    </span>
                    <span className="flex flex-wrap items-center gap-x-3 text-sm text-muted">
                      <span>{topicName(row.topic)}</span>
                      <span>{date(row.created_at, true)}</span>
                      {row.registered ? <span>{t.registered}</span> : null}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            <Pager page={page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>
        )}
      </Panel>
      {openId ? <TicketView key={openId} id={openId} onChanged={list.reload} onClose={() => onOpen(null)} /> : <Panel className="p-6 text-sm text-muted">{t.pick}</Panel>}
    </div>
  );
}

function TicketView({ id, onChanged, onClose }: { id: string; onChanged: () => void; onClose: () => void }) {
  const { d, date } = useI18n();
  const t = d.admin.tickets;
  const one = useLoad(() => api<Ticket>(`/admin/tickets/${id}`, { personal: true }), [id]);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<unknown>(null);

  async function setStatus(status: Status) {
    setSaving(true);
    setErr(null);
    try {
      await api(`/admin/tickets/${id}`, { method: "PATCH", body: { status }, personal: true });
      await one.reload();
      onChanged();
    } catch (e) {
      setErr(e);
    } finally {
      setSaving(false);
    }
  }

  if (one.error) {
    return (
      <Panel className="p-4">
        <ErrorBox error={one.error} onRetry={one.reload} />
      </Panel>
    );
  }
  if (!one.data) {
    return (
      <Panel>
        <LoadingBlock rows={4} />
      </Panel>
    );
  }
  const tk = one.data;
  const topicName = (d.contact.topics as Record<string, string>)[tk.topic] ?? tk.topic;
  return (
    <Panel as="article" className="min-w-0 p-5" aria-labelledby="tk-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id="tk-title" className="text-lg font-semibold text-fg">
            {topicName}
          </h2>
          <p className="mt-1 text-sm text-muted">
            {date(tk.created_at, true)}, №{tk.id.slice(0, 8)}
          </p>
        </div>
        <button type="button" onClick={onClose} className="cursor-pointer rounded-full px-3 py-1.5 text-sm text-muted hover:bg-surface-2 hover:text-fg lg:hidden">
          {d.common.close}
        </button>
      </div>
      <dl className="mt-4 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
        <dt className="text-muted">{d.common.name}</dt>
        <dd className="min-w-0 break-words font-medium text-fg">{tk.name}</dd>
        <dt className="text-muted">Email</dt>
        <dd className="min-w-0">
          <a href={`mailto:${tk.email}`} className="inline-flex max-w-full items-center gap-1.5 text-accent underline-offset-4 [overflow-wrap:anywhere] hover:underline">
            <Mail className="size-4 shrink-0" aria-hidden />
            {tk.email}
          </a>
        </dd>
      </dl>
      <div className="mt-5">
        <TicketThread messages={tk.messages} viewer="admin" />
      </div>
      {!tk.can_reply ? (
        <p className="mt-4 rounded-2xl bg-surface-2 p-3 text-sm text-muted">{d.support.noAccount}</p>
      ) : tk.status !== "closed" ? (
        <ReplyBox
          id={tk.id}
          onSend={async (body) => {
            await api(`/admin/tickets/${tk.id}/messages`, { method: "POST", body: { body }, personal: true });
            await one.reload();
            onChanged();
          }}
        />
      ) : null}
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <label htmlFor="tk-status" className="text-sm text-muted">
          {d.common.status}
        </label>
        <Select id="tk-status" className="h-9 w-auto text-sm" value={tk.status} disabled={saving} onChange={(e) => void setStatus(e.target.value as Status)}>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t.status[s]}
            </option>
          ))}
        </Select>
      </div>
      {err ? (
        <div className="mt-3">
          <ErrorBox error={err} />
        </div>
      ) : null}
      <p className="mt-4 text-xs text-muted">{t.audited}</p>
    </Panel>
  );
}
