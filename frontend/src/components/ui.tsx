"use client";

import Link from "next/link";
import { cloneElement, forwardRef, isValidElement, useEffect, useId, useRef } from "react";
import { AlertTriangle, Info, Loader2, X } from "lucide-react";
import { ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useGlide } from "./motion";

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

/* ------------------------------------------------------------------ buttons */

type Variant = "primary" | "secondary" | "ghost" | "danger";
const VARIANT: Record<Variant, string> = {
  primary: "bg-accent text-accent-ink hover:bg-accent-hover",
  secondary: "border border-field bg-surface text-fg hover:bg-surface-2",
  ghost: "text-fg hover:bg-surface-2",
  danger: "border border-danger bg-surface text-danger hover:bg-danger-soft",
};
// Phone targets are at least 44px; desktop keeps the denser scale.
const SIZE = { sm: "h-11 px-4 text-sm sm:h-9", md: "h-11 px-5 text-sm", lg: "h-12 px-7 text-base" };
const BTN =
  "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-full font-medium transition-[color,background-color,border-color,scale] duration-200 active:scale-[0.97]";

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
      className={cx(BTN, "cursor-pointer disabled:cursor-not-allowed disabled:opacity-50", VARIANT[variant], SIZE[size], className)}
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
    <Link href={href} className={cx(BTN, VARIANT[variant], SIZE[size], className)}>
      {children}
    </Link>
  );
}

/* ------------------------------------------------------------------ form fields */

const inputBase =
  "w-full border border-field bg-surface px-4 text-fg placeholder:text-muted transition-colors focus:border-accent focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-accent disabled:opacity-60 aria-invalid:border-danger";

export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...rest },
  ref,
) {
  return <input ref={ref} className={cx(inputBase, "h-11 rounded-full", className)} {...rest} />;
});

export const Textarea = forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className, ...rest }, ref) {
    return <textarea ref={ref} className={cx(inputBase, "min-h-32 rounded-3xl px-5 py-3 leading-relaxed", className)} {...rest} />;
  },
);

export const Select = forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, children, ...rest },
  ref,
) {
  return (
    <select ref={ref} className={cx(inputBase, "h-11 rounded-full pr-10", className)} {...rest}>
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
  const noteId = useId();
  const hasNote = !!(error || hint);
  const control =
    hasNote && isValidElement<Record<string, unknown>>(children)
      ? cloneElement(children, { "aria-describedby": noteId, ...(error ? { "aria-invalid": true } : {}) })
      : children;
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-medium text-fg">
        {label}
        {optional ? <span className="ml-1 font-normal text-muted">({d.common.optional})</span> : null}
      </label>
      {control}
      {error ? (
        <p id={noteId} className="flex items-start gap-1.5 text-sm text-danger" role="alert">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {error}
        </p>
      ) : hint ? (
        <p id={noteId} className="text-sm text-muted">
          {hint}
        </p>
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
    <label htmlFor={cid} className="flex min-h-11 cursor-pointer items-start gap-3 py-2 text-sm text-fg">
      <input
        id={cid}
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 size-5 shrink-0 rounded accent-[var(--accent)]"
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
    <Tag className={cx("rounded-lg border border-line bg-surface", className)} {...rest}>
      {children}
    </Tag>
  );
}

export function PanelHeader({ title, action, sub }: { title: React.ReactNode; action?: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 px-5 pb-3 pt-5">
      <div className="min-w-0">
        <h2 className="text-lg font-semibold text-fg">{title}</h2>
        {sub ? <p className="mt-1 max-w-[65ch] text-sm text-muted">{sub}</p> : null}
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
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0 max-w-2xl">
        <h1 className="text-[1.75rem] font-semibold text-fg [overflow-wrap:anywhere]">{title}</h1>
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
    neutral: "bg-surface-2 text-muted",
    accent: "bg-accent-soft text-accent",
    ok: "bg-accent-soft text-ok",
    warn: "bg-warn-soft text-warn",
    danger: "bg-danger-soft text-danger",
  };
  return (
    <span className={cx("inline-flex shrink-0 items-center gap-1 rounded px-2 py-0.5 text-sm font-medium", tones[tone], className)}>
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
  const tones = { info: "bg-accent-soft", warn: "bg-warn-soft", danger: "bg-danger-soft" };
  const Icon = tone === "info" ? Info : AlertTriangle;
  const iconTone = tone === "info" ? "text-accent" : tone === "warn" ? "text-warn" : "text-danger";
  return (
    <div className={cx("flex gap-3 rounded-lg px-4 py-3 text-sm", tones[tone], className)} role={tone === "danger" ? "alert" : "note"}>
      <Icon className={cx("mt-0.5 size-4 shrink-0", iconTone)} aria-hidden />
      <div className="min-w-0 space-y-1 text-fg">
        {title ? <p className="font-medium">{title}</p> : null}
        {children ? <div>{children}</div> : null}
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
  return <div className={cx("animate-pulse rounded bg-surface-2", className)} aria-hidden />;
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
    <div className="flex flex-col items-start gap-4 px-5 py-10">
      <div className="flex items-start gap-3">
        {icon ? <div className="mt-1 text-muted">{icon}</div> : null}
        <div>
          <p className="text-lg font-semibold text-fg">{title}</p>
          {text ? <p className="mt-1 max-w-md text-muted">{text}</p> : null}
        </div>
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
      {rid || onRetry ? (
        <div className="flex flex-wrap items-center gap-3">
          {rid ? <span className="text-sm text-muted">ID {String(rid).slice(0, 12)}</span> : null}
          {onRetry ? (
            <button className="min-h-11 cursor-pointer text-sm font-medium text-fg underline sm:min-h-0" onClick={onRetry}>
              {d.common.retry}
            </button>
          ) : null}
        </div>
      ) : null}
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
  const ref = useGlide<HTMLDivElement>();
  return (
    <div ref={ref} role="tablist" aria-label={label} className="relative flex gap-6 border-b border-line">
      <span className="ss-glide ss-glide-line" aria-hidden />
      {options.map((o) => (
        <button
          key={o.value}
          role="tab"
          type="button"
          aria-selected={value === o.value}
          data-on={value === o.value || undefined}
          onClick={() => onChange(o.value)}
          className={cx(
            "-mb-px min-h-11 cursor-pointer text-base font-medium transition-colors",
            value === o.value ? "text-fg" : "text-muted hover:text-fg",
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
  const titleId = useId();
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
      aria-labelledby={titleId}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-lg bg-surface p-0 text-fg shadow-menu backdrop:bg-black/60"
    >
      {open ? (
        <div>
          <div className="flex items-start justify-between gap-3 px-5 pt-5">
            <h2 id={titleId} className="text-lg font-semibold">
              {title}
            </h2>
            <button
              onClick={onClose}
              className="-mr-2 -mt-2 flex size-11 cursor-pointer items-center justify-center rounded-full text-muted hover:bg-surface-2 hover:text-fg"
              aria-label={d.common.close}
            >
              <X className="size-5" aria-hidden />
            </button>
          </div>
          {children ? <div className="px-5 py-2">{children}</div> : null}
          {footer ? <div className="flex flex-wrap justify-end gap-2 px-5 pb-5 pt-4">{footer}</div> : null}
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
    <div className={cx("relative overflow-x-auto", className)} tabIndex={0}>
      <table className="w-full min-w-[36rem] border-collapse text-left text-sm">{children}</table>
    </div>
  );
}
export function Th({ children, className }: { children?: React.ReactNode; className?: string }) {
  return <th className={cx("border-b border-line-strong px-5 py-2.5 text-sm font-medium text-muted", className)}>{children}</th>;
}
export function Td({ children, className, colSpan }: { children?: React.ReactNode; className?: string; colSpan?: number }) {
  return (
    <td colSpan={colSpan} className={cx("border-b border-line px-5 py-3 align-top text-fg", className)}>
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
    <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm text-muted">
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

/** Key figures as one definition list on the page ground: label, figure, context. No tiles. */
export function StatStrip({ items }: { items: { label: string; value: React.ReactNode; sub?: React.ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-5 border-y border-line py-5 lg:grid-cols-4">
      {items.map((x) => (
        <div key={x.label} className="min-w-0">
          <dt className="text-sm text-muted">{x.label}</dt>
          <dd className="mt-0.5 text-[1.375rem] font-semibold tabular-nums text-fg">{x.value}</dd>
          {x.sub ? <dd className="text-sm text-muted">{x.sub}</dd> : null}
        </div>
      ))}
    </dl>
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
