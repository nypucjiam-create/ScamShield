"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { AuthShell } from "./shells";
import { Button, ErrorBox, Field, Input, LinkButton, LoadingBlock, Notice, useErrorText } from "./ui";

/** Only same-site relative paths are accepted as a post-login destination. */
export function safeNext(raw: string | null, fallback: string): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) return fallback;
  return raw;
}

function PasswordInput({
  id,
  value,
  onChange,
  autoComplete,
  invalid,
  "aria-describedby": describedBy,
}: {
  id: string;
  value: string;
  onChange: (v: string) => void;
  autoComplete: string;
  invalid?: boolean;
  /** Set by Field when it shows a hint or an error. */
  "aria-describedby"?: string;
}) {
  const { d } = useI18n();
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <Input
        id={id}
        type={show ? "text" : "password"}
        required
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete={autoComplete}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        className="pr-12"
      />
      <button
        type="button"
        onClick={() => setShow((s) => !s)}
        className="absolute inset-y-0 right-0 flex w-11 cursor-pointer items-center justify-center rounded-full text-muted hover:text-fg"
        aria-label={d.auth.showPassword}
        aria-pressed={show}
      >
        {show ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
      </button>
    </div>
  );
}

/** Field-level messages for password and email errors; everything else goes to the form-level box. */
export function useSplitError(err: unknown): { field: string | null; email: string | null; form: unknown } {
  const text = useErrorText();
  const { d } = useI18n();
  if (err instanceof ApiError && err.field === "password") return { field: text(err), email: null, form: null };
  if (err instanceof ApiError && err.field === "email") {
    return { field: null, email: err.code === "validation_error" ? d.errors.invalid_email : text(err), form: null };
  }
  return { field: null, email: null, form: err };
}

/* ------------------------------------------------------------------ forgot / reset */

const RESEND_SECONDS = 60;

export function ForgotPage() {
  const { d, t, href, locale } = useI18n();
  const params = useSearchParams();
  const [email, setEmail] = useState(() => params.get("email") ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [wait, setWait] = useState(0);

  useEffect(() => {
    if (wait <= 0) return;
    const id = window.setTimeout(() => setWait((w) => w - 1), 1000);
    return () => window.clearTimeout(id);
  }, [wait]);

  async function send(e?: React.FormEvent) {
    e?.preventDefault();
    const to = email.trim();
    if (!to || busy || wait > 0) return;
    setBusy(true);
    setErr(null);
    try {
      await api("/auth/forgot-password", { method: "POST", body: { email: to, locale }, personal: true });
      setSentTo(to);
      setWait(RESEND_SECONDS);
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title={d.auth.forgotTitle}
      text={sentTo ? undefined : d.auth.forgotText}
      footer={
        <Link className="font-medium text-accent underline underline-offset-4" href={href("/login")}>
          {d.common.back}
        </Link>
      }
    >
      {sentTo ? (
        <div className="space-y-4" aria-live="polite">
          <Notice tone="info">{t(d.auth.linkSent, { email: sentTo })}</Notice>
          <p className="text-sm text-muted">{d.auth.checkSpam}</p>
          {err ? <ErrorBox error={err} /> : null}
          <Button type="button" variant="secondary" size="lg" className="w-full" loading={busy} disabled={wait > 0} onClick={() => void send()}>
            {wait > 0 ? t(d.auth.resendIn, { s: wait }) : d.auth.resend}
          </Button>
          <button
            type="button"
            className="mx-auto flex min-h-11 cursor-pointer items-center text-sm text-muted underline underline-offset-4 hover:text-fg"
            onClick={() => {
              setSentTo(null);
              setErr(null);
            }}
          >
            {d.auth.otherEmail}
          </button>
        </div>
      ) : (
        <form onSubmit={send} className="space-y-4">
          <Field label={d.common.email} htmlFor="f-email">
            <Input
              id="f-email"
              type="email"
              required
              autoComplete="email"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              inputMode="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          {err ? <ErrorBox error={err} /> : null}
          <Button type="submit" size="lg" loading={busy} disabled={wait > 0} className="w-full">
            {wait > 0 ? t(d.auth.resendIn, { s: wait }) : d.auth.sendLink}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

export function ResetPage() {
  const { d, href } = useI18n();
  const params = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [done, setDone] = useState(false);
  const split = useSplitError(err);
  const { locale } = useI18n();
  const mismatch = confirm.length > 0 && confirm !== password;
  const badToken = err instanceof ApiError && err.code === "invalid_reset_token";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== confirm) return;
    setBusy(true);
    setErr(null);
    try {
      await api("/auth/reset-password", { method: "POST", body: { token, password, locale }, personal: true });
      setDone(true);
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title={d.auth.resetTitle} text={token && !done && !badToken ? d.auth.resetText : undefined}>
      {!token || badToken ? (
        <div className="space-y-4">
          {badToken ? <ErrorBox error={err} /> : <Notice tone="warn">{d.auth.resetMissing}</Notice>}
          <LinkButton href={href("/forgot-password")} variant="secondary" className="w-full">
            {d.auth.requestNew}
          </LinkButton>
        </div>
      ) : done ? (
        <div className="space-y-4" aria-live="polite">
          <Notice tone="info">{d.auth.resetDone}</Notice>
          <LinkButton href={href("/login")} className="w-full">
            {d.common.signIn}
          </LinkButton>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Field label={d.auth.newPassword} htmlFor="rs-pass" hint={d.auth.passwordHint} error={split.field}>
            <PasswordInput id="rs-pass" value={password} onChange={setPassword} autoComplete="new-password" invalid={!!split.field} />
          </Field>
          <Field label={d.auth.confirmPassword} htmlFor="rs-pass2" error={mismatch ? d.auth.mismatch : null}>
            <PasswordInput id="rs-pass2" value={confirm} onChange={setConfirm} autoComplete="new-password" invalid={mismatch} />
          </Field>
          {split.form ? <ErrorBox error={split.form} /> : null}
          <Button type="submit" size="lg" loading={busy} disabled={!password || password !== confirm} className="w-full">
            {d.auth.resetSubmit}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}

/* ------------------------------------------------------------------ invitation */

type InvitePreview = { organization: { id: string; name: string }; role: string; email_matches: boolean; expires_at: string };

export function InvitePage({ token }: { token: string }) {
  const { d, t, href } = useI18n();
  const { me, loading, refresh, selectOrg } = useSession();
  const router = useRouter();
  const [preview, setPreview] = useState<InvitePreview | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!me) return;
    api<InvitePreview>("/invitations/preview", { method: "POST", body: { token }, personal: true })
      .then(setPreview)
      .catch(setErr);
  }, [me, token]);

  async function accept() {
    setBusy(true);
    setErr(null);
    try {
      const org = await api<{ id: string }>("/invitations/accept", { method: "POST", body: { token }, personal: true });
      await refresh();
      selectOrg(org.id);
      router.replace(href("/app/business"));
    } catch (e2) {
      setErr(e2);
      setBusy(false);
    }
  }

  const next = encodeURIComponent(href(`/invite/${token}`));
  const role = preview ? (d.business.roles as Record<string, string>)[preview.role] ?? preview.role : "";

  return (
    <AuthShell title={d.auth.inviteTitle}>
      {loading ? (
        <LoadingBlock rows={2} />
      ) : !me ? (
        <div className="space-y-4">
          <p className="text-muted">{d.auth.inviteSignIn}</p>
          <div className="flex flex-wrap gap-3">
            <LinkButton href={href(`/login?next=${next}`)}>{d.common.signIn}</LinkButton>
            <LinkButton href={href(`/register?next=${next}`)} variant="secondary">
              {d.common.signUp}
            </LinkButton>
          </div>
        </div>
      ) : err ? (
        <ErrorBox error={err} />
      ) : !preview ? (
        <LoadingBlock rows={2} />
      ) : (
        <div className="space-y-4">
          <p className="text-fg">{t(d.auth.inviteText, { org: preview.organization.name, role })}</p>
          {preview.email_matches ? (
            <Button onClick={accept} loading={busy}>
              {t(d.auth.inviteAccept, { org: preview.organization.name })}
            </Button>
          ) : (
            <Notice tone="warn">{d.auth.inviteMismatch}</Notice>
          )}
        </div>
      )}
    </AuthShell>
  );
}
