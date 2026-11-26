"use client";

import Link from "next/link";
import { forwardRef, useEffect, useId, useRef } from "react";
import { AlertTriangle, Info, Loader2, X } from "lucide-react";
import { ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

/* ------------------------------------------------------------------ buttons */

type Variant = "primary" | "secondary" | "ghost" | "danger";
const VARIANT: Record<Variant, string> = {
  primary: "bg-accent text-accent-ink hover:brightness-110 shadow-panel",
  secondary: "bg-surface-2 text-fg border border-line hover:border-line-strong",
  ghost: "text-fg hover:bg-surface-2",
  danger: "bg-danger-soft text-danger border border-danger/30 hover:border-danger/60",
};
const SIZE = { sm: "h-8 px-3 text-sm", md: "h-10 px-4 text-sm", lg: "h-12 px-5 text-base" };

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: keyof typeof SIZE;
  loading?: boolean;
};

export const Button = forwardRef<HTMLButtonElement, BtnProps>(function Button(
  { variant = "primary", size = "md", loading, className, children, disabled, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      className={cx(
        "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-50",
        VARIANT[variant],
        SIZE[size],
        className,
      )}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
      {children}
    </button>
  );
});

export function LinkButton({
  href,
  variant = "primary",
  size = "md",
  className,
  children,
}: {
  href: string;
  variant?: Variant;
  size?: keyof typeof SIZE;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      className={cx(
        "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg font-medium transition",
        VARIANT[variant],
        SIZE[size],
        className,
      )}
    >
      {children}
    </Link>
  );
}

/* ------------------------------------------------------------------ form fields */

const inputBase =
  "w-full rounded-lg border border-line bg-surface px-3 text-fg placeholder:text-muted/70 transition focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30 disabled:opacity-60";

export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...rest },
  ref,
) {
  return <input ref={ref} className={cx(inputBase, "h-10", className)} {...rest} />;
});

export const Textarea = forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className, ...rest }, ref) {
    return <textarea ref={ref} className={cx(inputBase, "min-h-32 py-2.5 leading-relaxed", className)} {...rest} />;
  },
);

export const Select = forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, children, ...rest },
  ref,
) {
  return (
    <select ref={ref} className={cx(inputBase, "h-10 pr-8", className)} {...rest}>
      {children}
    </select>
  );
});

export function Field({
  label,
  hint,
  error,
  children,
  htmlFor,
  optional,
}: {
  label: string;
  hint?: React.ReactNode;
  error?: string | null;
  children: React.ReactNode;
  htmlFor?: string;
  optional?: boolean;
}) {
  const { d } = useI18n();
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-medium text-fg">
        {label}
        {optional ? <span className="ml-1 font-normal text-muted">({d.common.optional})</span> : null}
      </label>
      {children}
      {error ? (
        <p className="text-sm text-danger" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="text-sm text-muted">{hint}</p>
      ) : null}
    </div>
  );
}

export function useFieldId(): string {
  return useId();
}

export function Checkbox({
  label,
  checked,
  onChange,
  id,
}: {
  label: React.ReactNode;
  checked: boolean;
  onChange: (v: boolean) => void;
  id?: string;
}) {
  const gen = useId();
  const cid = id ?? gen;
  return (
    <label htmlFor={cid} className="flex cursor-pointer items-start gap-2.5 text-sm text-fg">
      <input
        id={cid}
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 size-4 rounded border-line accent-[var(--accent)]"
      />
      <span>{label}</span>
    </label>
  );
}

/* ------------------------------------------------------------------ surfaces */

export function Panel({
  className,
  children,
  as: Tag = "section",
  ...rest
}: { className?: string; children: React.ReactNode; as?: "section" | "div" | "article" } & React.HTMLAttributes<HTMLElement>) {
  return (
    <Tag className={cx("rounded-2xl border border-line bg-surface shadow-panel", className)} {...rest}>
      {children}
    </Tag>
  );
}

export function PanelHeader({ title, action, sub }: { title: React.ReactNode; action?: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4">
      <div>
        <h2 className="text-base font-semibold text-fg">{title}</h2>
        {sub ? <p className="mt-0.5 text-sm text-muted">{sub}</p> : null}
      </div>
      {action}
    </div>
  );
}

export function PageHeader({
  title,
  intro,
  action,
}: {
  title: React.ReactNode;
  intro?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="font-display text-2xl font-semibold text-fg sm:text-[1.7rem]">{title}</h1>
        {intro ? <p className="mt-2 text-muted">{intro}</p> : null}
      </div>
      {action}
    </header>
  );
}

export function Badge({
  tone = "neutral",
  children,
  className,
}: {
  tone?: "neutral" | "accent" | "ok" | "warn" | "danger";
  children: React.ReactNode;
  className?: string;
}) {
  const tones = {
    neutral: "bg-surface-2 text-muted border-line",
    accent: "bg-accent-soft text-accent border-accent/30",
    ok: "bg-ok/10 text-ok border-ok/30",
    warn: "bg-warn/10 text-warn border-warn/30",
    danger: "bg-danger-soft text-danger border-danger/30",
  };
  return (
    <span className={cx("inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium", tones[tone], className)}>
      {children}
    </span>
  );
}

export function Notice({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: "info" | "warn" | "danger";
  title?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
}) {
  const tones = {
    info: "border-accent/30 bg-accent-soft",
    warn: "border-warn/40 bg-warn/10",
    danger: "border-danger/40 bg-danger-soft",
  };
  const Icon = tone === "info" ? Info : AlertTriangle;
  const iconTone = tone === "info" ? "text-accent" : tone === "warn" ? "text-warn" : "text-danger";
  return (
    <div className={cx("flex gap-3 rounded-xl border px-4 py-3 text-sm", tones[tone], className)} role={tone === "danger" ? "alert" : "note"}>
      <Icon className={cx("mt-0.5 size-4 shrink-0", iconTone)} aria-hidden />
      <div className="space-y-1 text-fg">
        {title ? <p className="font-medium">{title}</p> : null}
        {children ? <div className="text-fg/90">{children}</div> : null}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ states */

export function Spinner({ label }: { label?: string }) {
  const { d } = useI18n();
  return (
    <div className="flex items-center gap-2 text-sm text-muted" role="status">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      <span>{label ?? d.common.loading}</span>
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("animate-pulse rounded-lg bg-surface-2", className)} aria-hidden />;
}

export function LoadingBlock({ rows = 3 }: { rows?: number }) {
  const { d } = useI18n();
  return (
    <div className="space-y-3 p-5" role="status" aria-label={d.common.loading}>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className={cx("h-4", i % 2 ? "w-2/3" : "w-full")} />
      ))}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  text,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  text?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-start gap-3 px-5 py-10">
      {icon ? <div className="rounded-xl bg-accent-soft p-2.5 text-accent">{icon}</div> : null}
      <div>
        <p className="font-medium text-fg">{title}</p>
        {text ? <p className="mt-1 max-w-md text-sm text-muted">{text}</p> : null}
      </div>
      {action}
    </div>
  );
}

/** Human message for any thrown error, using the dictionary. */
export function useErrorText(): (e: unknown) => string {
  const { d } = useI18n();
  return (e: unknown) => {
    if (e instanceof ApiError) {
      if (e.code === "network") return d.common.networkError;
      const map = d.errors as Record<string, string>;
      return map[e.code] ?? d.errors.generic;
    }
    return d.errors.generic;
  };
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { d } = useI18n();
  const text = useErrorText();
  if (!error) return null;
  const rid = error instanceof ApiError ? error.body?.request_id : undefined;
  return (
    <Notice tone="danger" title={text(error)}>
      <div className="flex flex-wrap items-center gap-3">
        {rid ? <span className="font-mono text-xs text-muted">ID {String(rid).slice(0, 12)}</span> : null}
        {onRetry ? (
          <button className="text-sm font-medium text-accent underline-offset-2 hover:underline" onClick={onRetry}>
            {d.common.retry}
          </button>
        ) : null}
      </div>
    </Notice>
  );
}

/* ------------------------------------------------------------------ tabs / segmented */

export function Segmented<T extends string>({
  value,
  onChange,
  options,
  label,
}: {
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: React.ReactNode }[];
  label: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex rounded-lg border border-line bg-surface-2 p-1">
      {options.map((o) => (
        <button
          key={o.value}
          role="tab"
          type="button"
          aria-selected={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "rounded-md px-3 py-1.5 text-sm font-medium transition",
            value === o.value ? "bg-surface text-fg shadow-panel" : "text-muted hover:text-fg",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ dialog */

export function Dialog({
  open,
  onClose,
  title,
  children,
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children?: React.ReactNode;
  footer?: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const { d } = useI18n();
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={onClose}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-2xl border border-line bg-surface p-0 text-fg shadow-panel backdrop:bg-black/60"
    >
      {open ? (
        <div>
          <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
            <h2 className="font-semibold">{title}</h2>
            <button onClick={onClose} className="rounded-md p-1 text-muted hover:text-fg" aria-label={d.common.close}>
              <X className="size-4" />
            </button>
          </div>
          {children ? <div className="px-5 py-4 text-sm">{children}</div> : null}
          {footer ? <div className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</div> : null}
        </div>
      ) : null}
    </dialog>
  );
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  text,
  confirmLabel,
  busy,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  text?: string;
  confirmLabel?: string;
  busy?: boolean;
}) {
  const { d } = useI18n();
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={title}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {d.common.cancel}
          </Button>
          <Button variant="danger" onClick={onConfirm} loading={busy}>
            {confirmLabel ?? d.common.confirm}
          </Button>
        </>
      }
    >
      {text ? <p className="text-muted">{text}</p> : null}
    </Dialog>
  );
}

/* ------------------------------------------------------------------ table */

export function Table({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cx("overflow-x-auto", className)}>
      <table className="w-full min-w-[36rem] border-collapse text-left text-sm">{children}</table>
    </div>
  );
}
export function Th({ children, className }: { children?: React.ReactNode; className?: string }) {
  return <th className={cx("border-b border-line px-4 py-2.5 text-xs font-medium text-muted", className)}>{children}</th>;
}
export function Td({ children, className, colSpan }: { children?: React.ReactNode; className?: string; colSpan?: number }) {
  return (
    <td colSpan={colSpan} className={cx("border-b border-line px-4 py-3 align-top text-fg", className)}>
      {children}
    </td>
  );
}

export function Pager({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (p: number) => void;
}) {
  const { d, t } = useI18n();
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (pages <= 1) return null;
  return (
    <div className="flex items-center justify-between gap-3 px-4 py-3 text-sm text-muted">
      <span>{t(d.common.page, { p: page, n: pages })}</span>
      <div className="flex gap-2">
        <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          {d.common.prev}
        </Button>
        <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          {d.common.next}
        </Button>
      </div>
    </div>
  );
}

export function StatCard({ label, value, sub }: { label: string; value: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <Panel as="div" className="px-5 py-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 font-display text-2xl font-semibold tabular-nums text-fg">{value}</p>
      {sub ? <p className="mt-1 text-xs text-muted">{sub}</p> : null}
    </Panel>
  );
}

/** A row of key figures in one surface, separated by hairlines instead of a grid of identical cards. */
export function StatStrip({ items }: { items: { label: string; value: React.ReactNode; sub?: React.ReactNode }[] }) {
  return (
    <Panel as="div" className="grid grid-cols-2 divide-line max-sm:[&>*:nth-child(n+3)]:border-t max-sm:[&>*:nth-child(even)]:border-l sm:flex sm:divide-x">
      {items.map((x) => (
        <div key={x.label} className="min-w-0 flex-1 border-line px-5 py-4">
          <p className="text-sm text-muted">{x.label}</p>
          <p className="mt-1 font-display text-2xl font-semibold tabular-nums text-fg">{x.value}</p>
          {x.sub ? <p className="mt-1 text-xs text-muted">{x.sub}</p> : null}
        </div>
      ))}
    </Panel>
  );
}

export function CopyButton({ value, label }: { value: string; label?: string }) {
  const { d } = useI18n();
  const ref = useRef<HTMLButtonElement>(null);
  return (
    <Button
      ref={ref}
      size="sm"
      variant="secondary"
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          if (ref.current) {
            const el = ref.current;
            const prev = el.textContent;
            el.textContent = d.common.copied;
            setTimeout(() => (el.textContent = prev), 1500);
          }
        } catch {
          /* clipboard blocked: the value stays visible for manual copy */
        }
      }}
    >
      {label ?? d.common.copy}
    </Button>
  );
}
