"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Inbox, Send } from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useLoad } from "./app-pages";
import { Badge, Button, cx, EmptyState, ErrorBox, LinkButton, LoadingBlock, PageHeader, Pager, Panel, Textarea } from "./ui";

export const TICKET_STATUSES = ["open", "in_progress", "closed"] as const;
export type TicketStatus = (typeof TICKET_STATUSES)[number];
export const STATUS_TONE: Record<TicketStatus, "warn" | "accent" | "neutral"> = { open: "warn", in_progress: "accent", closed: "neutral" };
export type ThreadMessage = { id: string; author: "user" | "admin"; body: string; created_at: string };

/** The conversation, oldest first. The first message is the text sent through the contact form. */
export function TicketThread({ messages, viewer }: { messages: ThreadMessage[]; viewer: "user" | "admin" }) {
  const { d, date } = useI18n();
  const s = d.support;
  const end = useRef<HTMLLIElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length]);
  return (
    <ol className="flex max-h-[28rem] flex-col gap-3 overflow-y-auto pr-1" aria-label={s.message}>
      {messages.map((m, i) => {
        const own = m.author === viewer;
        const who = m.author === "admin" ? s.team : viewer === "user" ? s.you : s.sender;
        return (
          <li key={m.id} ref={i === messages.length - 1 ? end : undefined} className={cx("flex flex-col gap-1", own ? "items-end" : "items-start")}>
            <span className="px-1 text-xs text-muted">
              {who}, {date(m.created_at, true)}
            </span>
            <p
              className={cx(
                "max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 leading-relaxed text-fg [overflow-wrap:anywhere]",
                own ? "rounded-br-md bg-accent-soft" : "rounded-bl-md bg-surface-2",
              )}
            >
              {m.body}
            </p>
          </li>
        );
      })}
    </ol>
  );
}

/** Reply field. Ctrl/Cmd+Enter sends; the text is kept if sending fails. */
export function ReplyBox({ id, onSend }: { id: string; onSend: (body: string) => Promise<void> }) {
  const { d } = useI18n();
  const s = d.support;
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);

  async function send(e?: React.FormEvent) {
    e?.preventDefault();
    const body = text.trim();
    if (!body || busy) return;
    setBusy(true);
    setErr(null);
    try {
      await onSend(body);
      setText("");
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={send} className="mt-4 space-y-2">
      <label htmlFor={`reply-${id}`} className="sr-only">
        {s.message}
      </label>
      <Textarea
        id={`reply-${id}`}
        rows={3}
        maxLength={4000}
        value={text}
        placeholder={s.placeholder}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) void send();
        }}
      />
      {err ? <ErrorBox error={err} /> : null}
      <div className="flex justify-end">
        <Button type="submit" size="sm" loading={busy} disabled={!text.trim()}>
          {busy ? null : <Send className="size-4" aria-hidden />}
          {s.send}
        </Button>
      </div>
    </form>
  );
}

type MyTicket = { id: string; topic: string; status: TicketStatus; created_at: string; updated_at: string | null };
type MyTicketFull = MyTicket & { messages: ThreadMessage[] };
type Page = { items: MyTicket[]; total: number; page: number; page_size: number };

function readHash(): string | null {
  if (typeof window === "undefined") return null;
  const h = window.location.hash.replace(/^#/, "");
  return /^[0-9a-f-]{36}$/i.test(h) ? h : null;
}

/** The signed-in user's own tickets: status and the conversation with support. */
export function SupportPage() {
  const { d, href, date } = useI18n();
  const s = d.support;
  const [page, setPage] = useState(1);
  const [openId, setOpenId] = useState<string | null>(null);
  const list = useLoad(() => api<Page>("/support/tickets", { query: { page, page_size: 20 }, personal: true }), [page]);
  const topicName = (code: string) => (d.contact.topics as Record<string, string>)[code] ?? code;

  useEffect(() => {
    const sync = () => setOpenId(readHash());
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  function open(id: string | null) {
    history.replaceState(null, "", id ? `#${id}` : window.location.pathname);
    setOpenId(id);
  }

  return (
    <>
      <PageHeader
        title={s.title}
        intro={s.subtitle}
        action={
          <LinkButton href={href("/contact")} variant="secondary">
            {s.write}
          </LinkButton>
        }
      />
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Panel className={cx("min-w-0", openId && "hidden lg:block")}>
          {list.error ? (
            <div className="p-4">
              <ErrorBox error={list.error} onRetry={list.reload} />
            </div>
          ) : !list.data ? (
            <LoadingBlock rows={4} />
          ) : list.data.items.length === 0 ? (
            <EmptyState icon={<Inbox className="size-5" aria-hidden />} title={s.empty} text={s.emptyHint} />
          ) : (
            <>
              <ul className="divide-y divide-line">
                {list.data.items.map((row) => (
                  <li key={row.id}>
                    <button
                      type="button"
                      onClick={() => open(row.id)}
                      aria-current={openId === row.id ? "true" : undefined}
                      className={cx("flex w-full cursor-pointer flex-col gap-1 px-4 py-3 text-left transition-colors hover:bg-surface-2", openId === row.id && "bg-surface-2")}
                    >
                      <span className="flex items-center justify-between gap-3">
                        <span className="min-w-0 truncate font-medium text-fg">{topicName(row.topic)}</span>
                        <Badge tone={STATUS_TONE[row.status]}>{d.admin.tickets.status[row.status]}</Badge>
                      </span>
                      <span className="text-sm text-muted">
                        №{row.id.slice(0, 8)}, {date(row.updated_at ?? row.created_at, true)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              <Pager page={page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
            </>
          )}
        </Panel>
        {openId ? (
          <MyTicketView key={openId} id={openId} onChanged={list.reload} onClose={() => open(null)} />
        ) : (
          <Panel className="hidden p-6 text-sm text-muted lg:block">{s.pick}</Panel>
        )}
      </div>
    </>
  );
}

function MyTicketView({ id, onChanged, onClose }: { id: string; onChanged: () => void; onClose: () => void }) {
  const { d, date } = useI18n();
  const s = d.support;
  const one = useLoad(() => api<MyTicketFull>(`/support/tickets/${id}`, { personal: true }), [id]);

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
  return (
    <Panel as="article" className="min-w-0 p-5" aria-labelledby="my-tk-title">
      <button type="button" onClick={onClose} className="mb-3 inline-flex cursor-pointer items-center gap-1.5 rounded-full py-1 text-sm text-muted hover:text-fg lg:hidden">
        <ArrowLeft className="size-4" aria-hidden />
        {s.back}
      </button>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id="my-tk-title" className="text-lg font-semibold text-fg">
            {(d.contact.topics as Record<string, string>)[tk.topic] ?? tk.topic}
          </h2>
          <p className="mt-1 text-sm text-muted">
            №{tk.id.slice(0, 8)}, {date(tk.created_at, true)}
          </p>
        </div>
        <Badge tone={STATUS_TONE[tk.status]}>{d.admin.tickets.status[tk.status]}</Badge>
      </div>
      <TicketThread messages={tk.messages} viewer="user" />
      {tk.status === "closed" ? (
        <p className="mt-4 rounded-2xl bg-surface-2 p-3 text-sm text-muted">{s.closed}</p>
      ) : (
        <ReplyBox
          id={tk.id}
          onSend={async (body) => {
            await api(`/support/tickets/${tk.id}/messages`, { method: "POST", body: { body }, personal: true });
            await one.reload();
            onChanged();
          }}
        />
      )}
    </Panel>
  );
}
