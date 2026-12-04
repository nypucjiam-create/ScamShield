"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Eye, EyeOff, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { safeNext, useSplitError } from "./auth-pages";
import { AuthFrame } from "./shells";
import { Checkbox, ErrorBox } from "./ui";

type Mode = "login" | "register";
type Shared = { email: string; setEmail: (v: string) => void; switched: boolean };

/** The moving panel covers the whole card at this point, so the form under it can change unseen. */
const COVERED_MS = 620;

function FloatField({
  id,
  label,
  type = "text",
  value,
  onChange,
  autoComplete,
  required,
  maxLength,
  note,
  error,
}: {
  id: string;
  label: string;
  type?: "text" | "email" | "password";
  value: string;
  onChange: (v: string) => void;
  autoComplete: string;
  required?: boolean;
  maxLength?: number;
  note?: string;
  error?: string | null;
}) {
  const { d } = useI18n();
  const [show, setShow] = useState(false);
  const secret = type === "password";
  const text = error || note;
  return (
    <div>
      <div className="nd-field">
        <input
          id={id}
          type={secret && show ? "text" : type}
          placeholder=" "
          required={required}
          maxLength={maxLength}
          autoComplete={autoComplete}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={text ? `${id}-note` : undefined}
        />
        <label htmlFor={id}>{label}</label>
        {secret ? (
          <button type="button" className="nd-eye" onClick={() => setShow((s) => !s)} aria-label={d.auth.showPassword} aria-pressed={show}>
            {show ? <EyeOff className="size-5" aria-hidden /> : <Eye className="size-5" aria-hidden />}
          </button>
        ) : null}
      </div>
      {text ? (
        <p id={`${id}-note`} role={error ? "alert" : undefined} className={`mt-1.5 px-1 text-sm ${error ? "text-danger" : "text-muted"}`}>
          {text}
        </p>
      ) : null}
    </div>
  );
}

function Submit({ busy, disabled, label }: { busy: boolean; disabled?: boolean; label: string }) {
  return (
    <button type="submit" className="nd-submit self-center" disabled={busy || disabled} aria-busy={busy || undefined}>
      {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : null}
      {label}
    </button>
  );
}

/** After a switch the link that was pressed is gone: hand focus to the new form's heading. */
function Title({ text, switched }: { text: string; switched: boolean }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (switched) ref.current?.focus({ preventScroll: true });
  }, [switched]);
  return (
    <h1 ref={ref} tabIndex={-1} className="nd-title">
      {text}
    </h1>
  );
}

function LoginForm({ email, setEmail, switched }: Shared) {
  const { d, href } = useI18n();
  const { refresh } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api("/auth/login", { method: "POST", body: { email, password }, personal: true });
      const me = await refresh();
      router.replace(safeNext(params.get("next"), href(me?.user.is_admin ? "/admin" : "/app")));
    } catch (e2) {
      setErr(e2);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="nd-form nd-swap">
      <Title text={d.auth.loginTitle} switched={switched} />
      <p className="-mt-1 mb-2 text-center text-muted">{d.auth.loginText}</p>
      <FloatField id="l-email" type="email" label={d.common.email} value={email} onChange={setEmail} autoComplete="email" required />
      <FloatField id="l-pass" type="password" label={d.auth.password} value={password} onChange={setPassword} autoComplete="current-password" required />
      <Link className="inline-flex min-h-11 items-center self-center text-sm underline underline-offset-4" href={href("/forgot-password")}>
        {d.auth.forgot}
      </Link>
      {err ? <ErrorBox error={err} /> : null}
      <Submit busy={busy} label={d.common.signIn} />
    </form>
  );
}

function RegisterForm({ email, setEmail, switched }: Shared) {
  const { d, href, locale } = useI18n();
  const { refresh } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [accept, setAccept] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const split = useSplitError(err);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api("/auth/register", { method: "POST", body: { full_name: name, email, password, locale, accept_terms: accept }, personal: true });
      await refresh();
      const plan = params.get("plan");
      const next = params.get("next");
      router.replace(next ? safeNext(next, href("/app")) : plan === "pro" || plan === "business" ? href("/app/billing") : href("/app"));
    } catch (e2) {
      setErr(e2);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="nd-form nd-swap">
      <Title text={d.auth.registerTitle} switched={switched} />
      <p className="-mt-1 mb-1 text-center text-muted">{d.auth.registerText}</p>
      <FloatField id="r-name" label={`${d.auth.fullName} (${d.common.optional})`} value={name} onChange={setName} autoComplete="name" maxLength={120} />
      <FloatField id="r-email" type="email" label={d.common.email} value={email} onChange={setEmail} autoComplete="email" required error={split.email} />
      <FloatField id="r-pass" type="password" label={d.auth.password} value={password} onChange={setPassword} autoComplete="new-password" required note={d.auth.passwordHint} error={split.field} />
      <Checkbox
        checked={accept}
        onChange={setAccept}
        label={
          <>
            {d.auth.accept} (
            <Link className="underline" href={href("/terms")} target="_blank">
              {d.nav.terms}
            </Link>
            ,{" "}
            <Link className="underline" href={href("/privacy")} target="_blank">
              {d.nav.privacy}
            </Link>
            )
          </>
        }
      />
      {split.form ? <ErrorBox error={split.form} /> : null}
      <Submit busy={busy} disabled={!accept} label={d.common.signUp} />
    </form>
  );
}

/** Sign-in and sign-up on one card. Lives in the layout of both routes, so switching slides instead of reloading. */
export function AuthSlider() {
  const { d, href } = useI18n();
  const params = useSearchParams();
  const pathname = usePathname() || "";
  const mode: Mode = pathname.endsWith("/register") ? "register" : "login";
  const [shown, setShown] = useState<Mode>(mode);
  const [switched, setSwitched] = useState(false);
  const [email, setEmail] = useState("");

  useEffect(() => {
    if (mode === shown) return;
    const still = window.matchMedia("(max-width: 51.24rem), (prefers-reduced-motion: reduce)").matches;
    const id = window.setTimeout(
      () => {
        setShown(mode);
        setSwitched(true);
        if (still) window.scrollTo(0, 0);
      },
      still ? 0 : COVERED_MS,
    );
    return () => window.clearTimeout(id);
  }, [mode, shown]);

  const qs = params.toString();
  const to = (path: string) => href(path) + (qs ? `?${qs}` : "");
  const shared = { email, setEmail, switched };

  return (
    <AuthFrame>
      <div className="nd-card nd-door">
        <div className="nd-pane" data-side={shown} inert={mode !== shown}>
          {shown === "login" ? <LoginForm key="login" {...shared} /> : <RegisterForm key="register" {...shared} />}
        </div>
        <div className="nd-panel" data-mode={mode}>
          <span className="nd-disc nd-disc-a" aria-hidden />
          <span className="nd-disc nd-disc-b" aria-hidden />
          <div className="nd-face" data-face="login" inert={mode !== "login"}>
            <h2>{d.auth.helloTitle}</h2>
            <p>{d.auth.helloText}</p>
            <Link className="nd-outline" href={to("/register")} scroll={false}>
              <span>{d.common.signUp}</span>
            </Link>
          </div>
          <div className="nd-face" data-face="register" inert={mode !== "register"}>
            <h2>{d.auth.backTitle}</h2>
            <p>{d.auth.backText}</p>
            <Link className="nd-outline" href={to("/login")} scroll={false}>
              <span>{d.common.signIn}</span>
            </Link>
          </div>
        </div>
      </div>
    </AuthFrame>
  );
}
