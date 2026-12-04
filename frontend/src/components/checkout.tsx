"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Check, X } from "lucide-react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { useLoad } from "./app-pages";
import { Badge, Button, cx, ErrorBox, Field, Input, LinkButton, LoadingBlock, PageHeader, Panel, Segmented } from "./ui";
import "./checkout.css";

// A demonstration of paying. Any card details are accepted; only a summary (last four digits, length,
// expiry) is sent to check them, never the full number or the CVV, and nothing is stored.

type PaySession = {
  session_id: string;
  status: "pending" | "created" | "open" | "succeeded" | "failed" | "expired" | string;
  plan: string;
  plan_name: string;
  amount_kzt: number;
  organization: { id: string; name: string } | null;
};
type Method = "card" | "qr";
/** idle: waiting. fill: details appear. flip: the card shows its back. work: the bank "answers". */
type Phase = "idle" | "fill" | "flip" | "work";

/** The backend keeps a payment "pending" (or "created") until the signed webhook settles it. */
const isOpen = (status: string) => status === "pending" || status === "created" || status === "open";

type PayKeys = { errNumber: string; errExpiry: string; errMonth: string; errExpired: string; errCvv: string };
type CardErr = keyof PayKeys | null;
type Card = { number: string; exp: string; cvv: string };
type CardSummary = { last4: string; length: number; exp_month: number; exp_year: number };

const MIN_DIGITS = 13;
const MAX_DIGITS = 19;
/** The well-known test number that a payment provider declines. */
const DECLINE_NUMBER = "4000000000000002";
const groups = (v: string) => v.replace(/(.{4})(?=.)/g, "$1 ");

function numberError(n: string): CardErr {
  return n.length < MIN_DIGITS || n.length > MAX_DIGITS ? "errNumber" : null;
}
function expiryError(v: string, now = new Date()): CardErr {
  const m = /^(\d{2})\/(\d{2})$/.exec(v);
  if (!m) return "errExpiry";
  const month = Number(m[1]);
  const year = 2000 + Number(m[2]);
  if (month < 1 || month > 12) return "errMonth";
  // A card is valid through the last day of its expiry month.
  if (year < now.getFullYear() || (year === now.getFullYear() && month < now.getMonth() + 1)) return "errExpired";
  return null;
}
const cvvError = (v: string): CardErr => (/^\d{3,4}$/.test(v) ? null : "errCvv");
const cardErrors = (c: Card) => ({ number: numberError(c.number), exp: expiryError(c.exp), cvv: cvvError(c.cvv) });
function summary(c: Card): CardSummary {
  return { last4: c.number.slice(-4), length: c.number.length, exp_month: Number(c.exp.slice(0, 2)), exp_year: 2000 + Number(c.exp.slice(3)) };
}
function brand(n: string) {
  if (/^4/.test(n)) return "VISA";
  if (/^(5[1-5]|2[2-7])/.test(n)) return "Mastercard";
  return "";
}

const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, reducedMotion() ? Math.min(ms, 120) : ms));

export function CheckoutPage({ sessionId }: { sessionId: string }) {
  const { d, t, href, kzt, date } = useI18n();
  const { refresh } = useSession();
  const router = useRouter();
  const p = d.billing.pay;
  const path = `/sandbox-pay/sessions/${sessionId}`;
  const ps = useLoad(() => api<PaySession>(path, { personal: true }), [sessionId]);
  const [method, setMethod] = useState<Method>("card");
  const [phase, setPhase] = useState<Phase>("idle");
  const [step, setStep] = useState(0);
  const [paidAt, setPaidAt] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [card, setCard] = useState<Card>({ number: "", exp: "", cvv: "" });
  const [touched, setTouched] = useState({ number: false, exp: false, cvv: false });
  const [tooLong, setTooLong] = useState(false);
  const [cvvFocus, setCvvFocus] = useState(false);
  const numberRef = useRef<HTMLInputElement>(null);
  const expRef = useRef<HTMLInputElement>(null);
  const cvvRef = useRef<HTMLInputElement>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  /** Asks the sandbox for the outcome and waits for its webhook to settle the payment. */
  async function settle(outcome: "success" | "failure", details?: CardSummary) {
    await api(`${path}/complete`, { method: "POST", body: { outcome, ...(details ? { card: details } : {}) }, personal: true });
    let s = await api<PaySession>(path, { personal: true });
    for (let i = 0; i < 10 && isOpen(s.status); i++) {
      await new Promise((r) => setTimeout(r, 600));
      s = await api<PaySession>(path, { personal: true });
    }
    return s;
  }

  async function pay() {
    let outcome: "success" | "failure" = "success";
    let details: CardSummary | undefined;
    if (method === "card") {
      const errs = cardErrors(card);
      setTouched({ number: true, exp: true, cvv: true });
      const first = (["number", "exp", "cvv"] as const).find((k) => errs[k]);
      if (first) {
        ({ number: numberRef, exp: expRef, cvv: cvvRef })[first].current?.focus();
        return;
      }
      details = summary(card);
      if (card.number === DECLINE_NUMBER) outcome = "failure";
    }
    setErr(null);
    setStep(0);
    setPhase("fill");
    try {
      await sleep(method === "card" ? 1100 : 1700);
      if (!mounted.current) return;
      if (method === "card") {
        setPhase("flip");
        await sleep(1700);
        if (!mounted.current) return;
      }
      setPhase("work");
      const [done] = await Promise.all([settle(outcome, details), sleep(1100).then(() => mounted.current && setStep(1)).then(() => sleep(1100))]);
      if (!mounted.current) return;
      if (done.status === "succeeded") {
        setStep(2);
        await sleep(1000);
        if (!mounted.current) return;
        setStep(3);
        await sleep(500);
        if (!mounted.current) return;
      }
      setPaidAt(new Date().toISOString());
      ps.setData(done);
      await refresh();
    } catch (e) {
      if (mounted.current) {
        setErr(e);
        void ps.reload();
      }
    } finally {
      if (mounted.current) setPhase("idle");
    }
  }

  /** A declined payment is closed for good, so trying again opens a new one. */
  async function retry(s: PaySession) {
    setRetrying(true);
    setErr(null);
    try {
      const out = await api<{ session_id: string }>("/billing/checkout", {
        method: "POST",
        body: { plan: s.plan, ...(s.organization ? { organization_id: s.organization.id } : {}) },
        headers: { "Idempotency-Key": crypto.randomUUID() },
      });
      router.replace(href(`/app/billing/checkout/${out.session_id}`));
    } catch (e) {
      setErr(e);
      setRetrying(false);
    }
  }

  const s = ps.data;
  if (!s) {
    return (
      <div className="mx-auto max-w-5xl">
        <PageHeader title={d.billing.checkoutTitle} intro={p.intro} action={<Badge tone="warn">{p.demo}</Badge>} />
        {ps.error ? <ErrorBox error={ps.error} onRetry={ps.reload} /> : <LoadingBlock rows={5} />}
      </div>
    );
  }

  const open = isOpen(s.status);
  const busy = phase !== "idle";
  const planCopy = (d.pricing.plans as Record<string, { tagline: string; points: readonly string[] }>)[s.plan];
  const steps = p.steps.map((x) => t(x, { plan: s.plan_name }));
  const live = phase === "work" ? steps[Math.min(step, 2)] : busy ? p.reading : "";

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader title={d.billing.checkoutTitle} intro={p.intro} action={<Badge tone="warn">{p.demo}</Badge>} />
      <p className="sr-only" role="status">
        {live}
      </p>
      {err ? (
        <div className="mb-5">
          <ErrorBox error={err} />
        </div>
      ) : null}

      {open ? (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem] lg:items-start">
          <div className="min-w-0">
            <div className={cx("transition-opacity duration-300", busy && "opacity-40")} inert={busy}>
              <Segmented<Method>
                value={method}
                onChange={setMethod}
                label={p.method}
                options={[
                  { value: "card", label: p.card },
                  { value: "qr", label: p.qr },
                ]}
              />
            </div>
            <div className="pay-stage">{method === "card" ? <PayCard phase={phase === "idle" && cvvFocus ? "flip" : phase} card={card} /> : <PayQr phase={phase} />}</div>
            {method === "card" ? (
              <form
                className={cx("pay-appear mx-auto grid max-w-[27rem] gap-4 transition-opacity duration-300 sm:grid-cols-2", busy && "opacity-40")}
                inert={busy}
                noValidate
                onSubmit={(e) => {
                  e.preventDefault();
                  void pay();
                }}
              >
                <div className="sm:col-span-2">
                  <Field
                    label={p.cardNumber}
                    htmlFor="pay-number"
                    error={touched.number && numberError(card.number) ? p[numberError(card.number)!] : null}
                    hint={tooLong ? p.errNumberLong : undefined}
                  >
                    <Input
                      ref={numberRef}
                      id="pay-number"
                      inputMode="numeric"
                      autoComplete="off"
                      placeholder="0000 0000 0000 0000"
                      value={groups(card.number)}
                      onChange={(e) => {
                        const digits = e.target.value.replace(/\D/g, "");
                        setTooLong(digits.length > MAX_DIGITS);
                        setCard((c) => ({ ...c, number: digits.slice(0, MAX_DIGITS) }));
                      }}
                      onBlur={() => setTouched((x) => ({ ...x, number: true }))}
                      className="tabular-nums"
                    />
                  </Field>
                </div>
                <Field label={p.expiry} htmlFor="pay-exp" error={touched.exp && expiryError(card.exp) ? p[expiryError(card.exp)!] : null}>
                  <Input
                    ref={expRef}
                    id="pay-exp"
                    inputMode="numeric"
                    autoComplete="off"
                    placeholder={p.mmyy}
                    maxLength={5}
                    value={card.exp}
                    onChange={(e) => {
                      let digits = e.target.value.replace(/\D/g, "").slice(0, 4);
                      if (digits.length === 1 && digits > "1") digits = `0${digits}`;
                      setCard((c) => ({ ...c, exp: digits.length > 2 ? `${digits.slice(0, 2)}/${digits.slice(2)}` : digits }));
                    }}
                    onBlur={() => setTouched((x) => ({ ...x, exp: true }))}
                    className="tabular-nums"
                  />
                </Field>
                <Field label={p.cvv} htmlFor="pay-cvv" error={touched.cvv && cvvError(card.cvv) ? p[cvvError(card.cvv)!] : null}>
                  <Input
                    ref={cvvRef}
                    id="pay-cvv"
                    type="password"
                    inputMode="numeric"
                    autoComplete="off"
                    placeholder="•••"
                    maxLength={4}
                    value={card.cvv}
                    onChange={(e) => setCard((c) => ({ ...c, cvv: e.target.value.replace(/\D/g, "").slice(0, 4) }))}
                    onFocus={() => setCvvFocus(true)}
                    onBlur={() => {
                      setCvvFocus(false);
                      setTouched((x) => ({ ...x, cvv: true }));
                    }}
                    className="tabular-nums"
                  />
                </Field>
                <p className="text-sm text-muted sm:col-span-2">{p.testHint}</p>
                <button type="submit" hidden tabIndex={-1} />
              </form>
            ) : null}
          </div>

          <Panel className="p-5 sm:p-6">
            <h2 className="text-xl font-semibold text-fg">{t(d.billing.payFor, { plan: s.plan_name })}</h2>
            <p className="mt-1 text-muted">{s.organization ? s.organization.name : planCopy?.tagline}</p>
            <div className="mt-5 min-h-44">
              {phase === "work" ? (
                <Steps current={step} labels={steps} />
              ) : (
                <ul className="pay-appear space-y-2.5">
                  {(planCopy?.points ?? []).map((x) => (
                    <li key={x} className="flex gap-2.5 text-fg">
                      <Check className="mt-1 size-4 shrink-0 text-accent" aria-hidden />
                      {x}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className="mt-5 flex items-baseline justify-between gap-4 border-t border-line pt-5">
              <span className="text-muted">{p.total}</span>
              <span className="text-2xl font-semibold tabular-nums text-fg">{kzt(s.amount_kzt)}</span>
            </div>
            <Button size="lg" className="mt-5 w-full" onClick={() => void pay()} loading={busy}>
              {busy ? p.working : t(p.pay, { sum: kzt(s.amount_kzt) })}
            </Button>
          </Panel>
        </div>
      ) : s.status === "succeeded" ? (
        <Outcome good title={d.billing.successTitle} text={t(d.billing.successText, { plan: s.plan_name })}>
          <div className="pay-receipt mt-8 w-full max-w-sm text-left">
            <div className="pay-paper bg-surface px-6 pb-9 pt-6">
              <h3 className="text-lg font-semibold text-fg">{p.receipt}</h3>
              <dl className="mt-4 space-y-3 border-t border-dashed border-line-strong pt-4">
                <Row label={d.admin.plan} value={s.plan_name} />
                {s.organization ? <Row label={p.org} value={s.organization.name} /> : null}
                <Row label={p.term} value={p.month} />
                {paidAt ? <Row label={d.common.date} value={date(paidAt, true)} /> : null}
                <Row label={p.number} value={s.session_id.slice(-8).toUpperCase()} />
                <div className="flex items-baseline justify-between gap-4 border-t border-dashed border-line-strong pt-4">
                  <dt className="text-fg">{p.total}</dt>
                  <dd className="text-2xl font-semibold tabular-nums text-fg">{kzt(s.amount_kzt)}</dd>
                </div>
              </dl>
              <p className="mt-4 text-sm text-muted">{p.safe}</p>
            </div>
          </div>
          <div className="pay-late mt-8 flex flex-wrap justify-center gap-3">
            <LinkButton href={href("/app")} size="lg">
              {p.start}
            </LinkButton>
            <LinkButton href={href("/app/billing")} variant="secondary" size="lg">
              {d.billing.toBilling}
            </LinkButton>
          </div>
        </Outcome>
      ) : (
        <Outcome title={d.billing.failedTitle} text={d.billing.failedText}>
          <div className="pay-late mt-8 flex flex-wrap justify-center gap-3">
            <Button size="lg" onClick={() => retry(s)} loading={retrying}>
              {d.common.retry}
            </Button>
            <LinkButton href={href("/app/billing")} variant="secondary" size="lg">
              {d.billing.toBilling}
            </LinkButton>
          </div>
        </Outcome>
      )}
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <dt className="text-muted">{label}</dt>
      <dd className="min-w-0 text-right font-medium text-fg [overflow-wrap:anywhere]">{value}</dd>
    </div>
  );
}

function Steps({ current, labels }: { current: number; labels: string[] }) {
  return (
    <ol className="pay-appear space-y-4">
      {labels.map((label, i) => {
        const state = i < current ? "done" : i === current ? "now" : "next";
        return (
          <li key={label} className={cx("flex items-center gap-3 transition-colors duration-300", state === "next" ? "text-muted" : "text-fg")}>
            <span className="pay-step" data-state={state} aria-hidden>
              <svg viewBox="0 0 24 24" className="size-4">
                <path d="M5 12.5l4.5 4.5L19 7.5" pathLength={1} />
              </svg>
            </span>
            {label}
          </li>
        );
      })}
    </ol>
  );
}

/** The card preview: it shows what is typed. The outer layer leans towards the pointer, the inner one flips. */
function PayCard({ phase, card }: { phase: Phase; card: Card }) {
  const { d } = useI18n();
  const p = d.billing.pay;
  const ref = useRef<HTMLDivElement>(null);

  function lean(e: React.PointerEvent) {
    const el = ref.current;
    if (!el || e.pointerType !== "mouse" || reducedMotion()) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--lean-y", `${(((e.clientX - r.left) / r.width - 0.5) * 14).toFixed(2)}deg`);
    el.style.setProperty("--lean-x", `${(((e.clientY - r.top) / r.height - 0.5) * -11).toFixed(2)}deg`);
  }
  function rest() {
    ref.current?.style.removeProperty("--lean-x");
    ref.current?.style.removeProperty("--lean-y");
  }

  const shown = groups(card.number.padEnd(Math.max(16, card.number.length), "•"));
  const mark = brand(card.number);
  return (
    <div ref={ref} className="pay-lean" onPointerMove={lean} onPointerLeave={rest} aria-hidden>
      <div className="pay-card" data-phase={phase}>
        <div className="pay-face">
          <div className="flex items-start justify-between gap-3">
            <span className="text-lg font-semibold">ScamShield KZ</span>
            {mark ? <span className="pay-appear text-lg font-bold italic tracking-wide">{mark}</span> : null}
          </div>
          <svg viewBox="0 0 48 36" className="mt-auto w-11">
            <rect width="48" height="36" rx="6" fill="#ffd9a0" />
            <path d="M0 12h16v12H0M48 12H32v12h16M16 0v36M32 0v36" fill="none" stroke="#b07a2a" strokeWidth="1.5" />
          </svg>
          <div className="pay-number">{shown}</div>
          <div className="pay-soft flex items-end justify-between text-sm" data-filled={!!card.exp}>
            <span>{p.holder}</span>
            <span className="tabular-nums">{card.exp || p.mmyy}</span>
          </div>
        </div>
        <div className="pay-face pay-back">
          <div className="-mx-[1.6rem] h-[20%] bg-black/55" />
          <div className="mt-[6%] flex items-center gap-3">
            <div className="h-9 flex-1 rounded bg-white/80" />
            <span className="pay-cvc min-w-[3.5rem] rounded bg-white px-3 py-1.5 text-center font-semibold tabular-nums text-[#0e1d1b]">{card.cvv || "•••"}</span>
          </div>
          <p className="mt-auto text-sm">{p.back}</p>
        </div>
        <span className="pay-sheen" />
      </div>
    </div>
  );
}

// A pattern that looks like a QR code and encodes nothing, so a phone cannot read a payment out of it.
const QR_SIZE = 21;
const QR_CELLS = (() => {
  const cells: { x: number; y: number }[] = [];
  const inFinder = (x: number, y: number) => (x < 8 && y < 8) || (x > 12 && y < 8) || (x < 8 && y > 12);
  let seed = 7;
  for (let y = 0; y < QR_SIZE; y++)
    for (let x = 0; x < QR_SIZE; x++) {
      seed = (seed * 48271) % 2147483647;
      const centre = x > 6 && x < 14 && y > 7 && y < 13;
      if (!inFinder(x, y) && !centre && seed % 100 < 52) cells.push({ x, y });
    }
  return cells;
})();

function PayQr({ phase }: { phase: Phase }) {
  const { d } = useI18n();
  const p = d.billing.pay;
  return (
    <div className="pay-appear flex flex-col items-center gap-5">
      <div className="pay-qr" data-phase={phase} aria-hidden>
        <svg viewBox="0 0 21 21" className="w-full">
          {[
            [0, 0],
            [14, 0],
            [0, 14],
          ].map(([x, y]) => (
            <g key={`${x}-${y}`} className="pay-qr-cell" style={{ "--i": x + y } as React.CSSProperties}>
              <rect x={x + 0.5} y={y + 0.5} width="6" height="6" rx="1.4" fill="none" stroke="currentColor" />
              <rect x={x + 2} y={y + 2} width="3" height="3" rx="0.8" />
            </g>
          ))}
          {QR_CELLS.map((c) => (
            <rect key={`${c.x}-${c.y}`} className="pay-qr-cell" style={{ "--i": c.x + c.y } as React.CSSProperties} x={c.x + 0.08} y={c.y + 0.08} width="0.84" height="0.84" rx="0.28" />
          ))}
        </svg>
        <span className="pay-qr-demo">{p.demo}</span>
        <span className="pay-scan" />
      </div>
      <p className="max-w-xs text-center text-muted">{p.qrHint}</p>
    </div>
  );
}

function Outcome({ good = false, title, text, children }: { good?: boolean; title: string; text: string; children: React.ReactNode }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    ref.current?.focus({ preventScroll: true });
    ref.current?.closest("main")?.scrollIntoView({ block: "start" });
  }, []);
  return (
    <div className="flex flex-col items-center pb-6 pt-2 text-center">
      <div className={cx("pay-seal", good ? "text-ok" : "text-danger")} data-good={good} aria-hidden>
        <svg viewBox="0 0 96 96" className="size-24">
          <circle className="pay-seal-ring" cx="48" cy="48" r="44" pathLength={1} />
          {good ? <path className="pay-seal-mark" d="M29 49.5l13 13 25-27" pathLength={1} /> : null}
        </svg>
        {good ? null : <X className="pay-seal-x size-11" strokeWidth={2.5} />}
      </div>
      <h2 ref={ref} tabIndex={-1} className="pay-late mt-6 text-[1.75rem] font-semibold text-fg outline-none">
        {title}
      </h2>
      <p className="pay-late mt-1 text-lg text-muted">{text}</p>
      {children}
    </div>
  );
}
