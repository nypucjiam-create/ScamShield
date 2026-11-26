"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, AtSign, Check, Globe, Link2, Mail, Megaphone, MessageSquareText, Phone, QrCode } from "lucide-react";
import { api, type Plan, type ScanType } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { GuestScanner } from "./scan-forms";
import { Badge, Button, cx, ErrorBox, Field, Input, LinkButton, Notice, Panel, Select, Textarea } from "./ui";

export const SCAN_ICONS: Record<ScanType, React.ComponentType<{ className?: string }>> = {
  url: Link2,
  message: MessageSquareText,
  qr: QrCode,
  website: Globe,
  email: Mail,
  ad: Megaphone,
};
const FREE_TYPES: ScanType[] = ["url", "message", "qr"];

function Container({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cx("mx-auto max-w-6xl px-4 sm:px-6", className)}>{children}</div>;
}

function PageTitle({ title, intro }: { title: string; intro?: string }) {
  return (
    <div className="max-w-2xl pb-10 pt-14 sm:pt-20">
      <h1 className="font-display text-3xl font-semibold leading-tight text-fg sm:text-4xl">{title}</h1>
      {intro ? <p className="mt-4 text-lg text-muted">{intro}</p> : null}
    </div>
  );
}

function ModuleList({ types }: { types: ScanType[] }) {
  const { d, href } = useI18n();
  return (
    <ul className="divide-y divide-line border-y border-line">
      {types.map((tp) => {
        const Icon = SCAN_ICONS[tp];
        return (
          <li key={tp}>
            <Link
              href={href(`/app/scan/${tp}`)}
              className="group grid grid-cols-[2.5rem_minmax(0,1fr)_auto] items-start gap-x-4 py-5 transition-colors hover:bg-surface/60 sm:px-2"
            >
              <span className="flex size-10 items-center justify-center rounded-lg border border-line bg-surface text-accent">
                <Icon className="size-[18px]" />
              </span>
              <span>
                <span className="block font-semibold text-fg">{d.scanTypes[tp].long}</span>
                <span className="mt-1 block text-sm text-muted">{d.scanTypes[tp].text}</span>
              </span>
              <ArrowUpRight className="mt-1 size-4 text-muted transition group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-accent" aria-hidden />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function ModuleGrid() {
  const { d } = useI18n();
  const types = Object.keys(d.scanTypes) as ScanType[];
  const pro = types.filter((tp) => !FREE_TYPES.includes(tp));
  return (
    <div className="grid gap-x-12 gap-y-10 lg:grid-cols-2">
      <div>
        <h3 className="mb-3 flex items-center gap-2 text-sm font-medium text-fg">
          <span className="size-2 rounded-full bg-ok" aria-hidden />
          {d.landing.modulesFree}
        </h3>
        <ModuleList types={FREE_TYPES} />
      </div>
      <div>
        <h3 className="mb-3 flex items-center gap-2 text-sm font-medium text-fg">
          <span className="size-2 rounded-full bg-accent" aria-hidden />
          {d.landing.modulesPro}
        </h3>
        <ModuleList types={pro} />
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ landing */

export function Landing() {
  const { d, href } = useI18n();
  return (
    <>
      <section className="hero-ground relative overflow-hidden border-b border-line">
        <Container className="relative grid gap-10 pb-16 pt-12 sm:pt-16 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-center lg:gap-14 lg:pb-24 lg:pt-20">
          <div>
            <h1 className="text-balance font-display text-[1.9rem] font-semibold leading-[1.12] tracking-[-0.02em] text-fg sm:text-[2.4rem] xl:text-[2.75rem]">{d.landing.heroTitle}</h1>
            <p className="mt-5 max-w-xl text-pretty text-lg text-muted">{d.landing.heroText}</p>
            <ul className="mt-8 grid max-w-xl gap-3 text-sm text-fg sm:grid-cols-3 sm:gap-4">
              {d.landing.facts.map((x) => (
                <li key={x} className="flex items-start gap-2 border-t border-line pt-3">
                  <Check className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
                  <span>{x}</span>
                </li>
              ))}
            </ul>
          </div>
          <GuestScanner />
        </Container>
      </section>

      <section>
        <Container className="py-16 sm:py-20">
          <h2 className="font-display text-2xl font-semibold text-fg">{d.landing.howTitle}</h2>
          <ol className="mt-8 grid gap-8 md:grid-cols-3">
            {d.landing.how.map((s, i) => (
              <li key={s.t} className="flex gap-4">
                <span className="flex size-8 shrink-0 items-center justify-center rounded-full border border-accent/40 font-display text-sm text-accent">{i + 1}</span>
                <div>
                  <p className="font-semibold text-fg">{s.t}</p>
                  <p className="mt-1 text-sm text-muted">{s.d}</p>
                </div>
              </li>
            ))}
          </ol>
        </Container>
      </section>

      <section>
        <Container className="pb-16 sm:pb-20">
          <h2 className="mb-8 max-w-2xl font-display text-2xl font-semibold text-fg">{d.landing.modulesTitle}</h2>
          <ModuleGrid />
        </Container>
      </section>

      <section className="border-y border-line bg-surface/50">
        <Container className="grid gap-12 py-16 sm:py-20 lg:grid-cols-2">
          <div>
            <h2 className="font-display text-2xl font-semibold text-fg">{d.landing.kzTitle}</h2>
            <ul className="mt-6 space-y-4">
              {d.landing.kz.map((x) => (
                <li key={x} className="flex gap-3 text-fg">
                  <Check className="mt-1 size-4 shrink-0 text-accent" aria-hidden />
                  <span>{x}</span>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h2 className="font-display text-2xl font-semibold text-fg">{d.landing.honestTitle}</h2>
            <p className="mt-6 text-muted">{d.landing.honestText}</p>
            <div className="mt-6 rounded-xl border border-line bg-surface p-4">
              <p className="text-sm font-medium text-fg">{d.risk.verdicts.low}</p>
              <p className="mt-1 text-sm text-muted">{d.risk.notGuarantee}</p>
            </div>
          </div>
        </Container>
      </section>

      <section>
        <Container className="py-16 sm:py-20">
          <div className="flex flex-col items-start gap-8 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-2xl">
              <h2 className="text-balance font-display text-2xl font-semibold leading-tight text-fg sm:text-3xl">{d.landing.ctaTitle}</h2>
              <p className="mt-3 text-lg text-muted">{d.landing.ctaText}</p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-3">
              <LinkButton href={href("/register")} size="lg">
                {d.common.startFree}
              </LinkButton>
              <LinkButton href={href("/pricing")} variant="secondary" size="lg">
                {d.nav.pricing}
              </LinkButton>
            </div>
          </div>
        </Container>
      </section>
    </>
  );
}

/* ------------------------------------------------------------------ features / tools */

export function FeaturesPage() {
  const { d } = useI18n();
  return (
    <Container>
      <PageTitle title={d.features.title} intro={d.features.intro} />
      <dl className="grid gap-x-12 gap-y-10 md:grid-cols-2">
        {d.features.items.map((f) => (
          <div key={f.t} className="border-t border-line pt-5">
            <dt className="font-semibold text-fg">{f.t}</dt>
            <dd className="mt-2 text-muted">{f.d}</dd>
          </div>
        ))}
      </dl>
    </Container>
  );
}

export function ToolsPage() {
  const { d } = useI18n();
  return (
    <Container>
      <PageTitle title={d.tools.title} intro={d.tools.intro} />
      <ModuleGrid />
    </Container>
  );
}

/* ------------------------------------------------------------------ pricing */

const FALLBACK_PRICES: Record<string, number> = { free: 0, pro: 2990, business: 19990 };

export function PricingPage() {
  const { d, t, href, kzt } = useI18n();
  const { me } = useSession();
  const [plans, setPlans] = useState<Plan[] | null>(null);
  useEffect(() => {
    api<Plan[]>("/billing/plans", { personal: true })
      .then(setPlans)
      .catch(() => setPlans(null));
  }, []);
  const codes = ["free", "pro", "business"] as const;
  return (
    <Container>
      <PageTitle title={d.pricing.title} intro={d.pricing.intro} />
      <div className="grid gap-5 lg:grid-cols-3">
        {codes.map((code) => {
          const plan = plans?.find((p) => p.code === code);
          const price = plan?.price_kzt ?? FALLBACK_PRICES[code];
          const limit = plan?.entitlements.daily_scan_limit;
          const current = me?.plan.code === code;
          const featured = code === "pro";
          const copy = d.pricing.plans[code];
          return (
            <Panel key={code} className={cx("flex flex-col p-6", featured && "border-accent/60")}>
              <div className="flex items-center justify-between">
                <h2 className="font-display text-lg font-semibold text-fg">{plan?.name ?? code[0].toUpperCase() + code.slice(1)}</h2>
                {current ? <Badge tone="accent">{d.pricing.current}</Badge> : null}
              </div>
              <p className="mt-1 text-sm text-muted">{copy.tagline}</p>
              <p className="mt-6 flex items-baseline gap-1.5">
                <span className="font-display text-3xl font-semibold tabular-nums text-fg">{kzt(price)}</span>
                <span className="text-sm text-muted">{d.common.perMonth}</span>
              </p>
              {typeof limit === "number" ? <p className="mt-1 text-sm text-muted">{t(d.pricing.perDay, { n: limit })}</p> : null}
              <ul className="mt-6 flex-1 space-y-2.5 text-sm">
                {copy.points.map((p) => (
                  <li key={p} className="flex gap-2.5 text-fg">
                    <Check className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
                    {p}
                  </li>
                ))}
              </ul>
              <div className="mt-8">
                {code === "free" ? (
                  <LinkButton href={href(me ? "/app" : "/register")} variant="secondary" className="w-full">
                    {me ? d.nav.openApp : d.common.startFree}
                  </LinkButton>
                ) : (
                  <LinkButton href={href(me ? "/app/billing" : `/register?plan=${code}`)} variant={featured ? "primary" : "secondary"} className="w-full">
                    {t(d.pricing.choose, { plan: plan?.name ?? code })}
                  </LinkButton>
                )}
              </div>
            </Panel>
          );
        })}
      </div>
      <Notice tone="info" className="mt-6">
        {d.pricing.sandboxNote}
      </Notice>
      <section className="mt-16 max-w-3xl">
        <h2 className="font-display text-xl font-semibold text-fg">{d.pricing.faqTitle}</h2>
        <Faq items={d.pricing.faq} />
      </section>
    </Container>
  );
}

function Faq({ items }: { items: { q: string; a: string }[] }) {
  return (
    <div className="mt-6 divide-y divide-line border-y border-line">
      {items.map((f) => (
        <details key={f.q} className="group py-4">
          <summary className="cursor-pointer list-none font-medium text-fg marker:hidden">
            <span className="flex items-center justify-between gap-4">
              {f.q}
              <span className="text-muted transition group-open:rotate-45" aria-hidden>
                +
              </span>
            </span>
          </summary>
          <p className="mt-2 text-muted">{f.a}</p>
        </details>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ about / help */

export function AboutPage() {
  const { d } = useI18n();
  return (
    <Container>
      <PageTitle title={d.about.title} />
      <div className="prose-ss max-w-2xl text-lg text-fg">
        {d.about.body.map((p) => (
          <p key={p}>{p}</p>
        ))}
      </div>
      <div className="mt-12 max-w-2xl rounded-2xl border border-line bg-surface p-6">
        <h2 className="font-semibold text-fg">{d.about.dataTitle}</h2>
        <p className="mt-2 text-muted">{d.about.dataText}</p>
      </div>
      <p className="mt-8 max-w-2xl text-sm text-muted">{d.landing.disclaimer}</p>
    </Container>
  );
}

export function HelpPage() {
  const { d, href } = useI18n();
  return (
    <Container>
      <PageTitle title={d.help.title} intro={d.help.intro} />
      <div className="grid gap-12 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Faq items={d.help.faq} />
        <aside className="space-y-4">
          <div className="rounded-2xl border border-danger/40 bg-danger-soft p-5">
            <p className="flex items-center gap-2 font-semibold text-fg">
              <Phone className="size-4 text-danger" aria-hidden />
              {d.help.urgentTitle}
            </p>
            <p className="mt-2 text-sm text-fg/90">{d.help.urgentText}</p>
          </div>
          <Link href={href("/contact")} className="flex items-center gap-2 rounded-2xl border border-line bg-surface p-5 text-fg hover:border-line-strong">
            <AtSign className="size-4 text-accent" aria-hidden />
            {d.nav.contact}
          </Link>
        </aside>
      </div>
    </Container>
  );
}

/* ------------------------------------------------------------------ legal drafts */

export function LegalPage({ kind }: { kind: "privacy" | "terms" }) {
  const { d } = useI18n();
  const sections = kind === "privacy" ? d.legal.privacy : d.legal.terms;
  return (
    <Container>
      <PageTitle title={kind === "privacy" ? d.legal.privacyTitle : d.legal.termsTitle} intro={d.legal.updated} />
      <Notice tone="warn" className="mb-10 max-w-3xl">
        {d.common.draftBanner}
      </Notice>
      <div className="prose-ss max-w-3xl text-fg">
        {sections.map((s) => (
          <section key={s.h}>
            <h2>{s.h}</h2>
            <p className="text-muted">{s.p}</p>
          </section>
        ))}
      </div>
    </Container>
  );
}

/* ------------------------------------------------------------------ contact */

export function ContactPage() {
  const { d, locale } = useI18n();
  const { me } = useSession();
  const [form, setForm] = useState({ name: "", email: "", topic: "general", message: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [sent, setSent] = useState(false);
  const [prefilled, setPrefilled] = useState(false);
  if (me && !prefilled) {
    setPrefilled(true);
    setForm((f) => ({ ...f, email: f.email || me.user.email, name: f.name || me.user.full_name }));
  }
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await api("/public/contact", { method: "POST", body: { ...form, locale }, personal: true });
      setSent(true);
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Container>
      <PageTitle title={d.contact.title} intro={d.contact.intro} />
      <div className="max-w-xl">
        {sent ? (
          <Notice tone="info" title={d.contact.sent}>
            {d.contact.sentText}
          </Notice>
        ) : (
          <form onSubmit={submit} className="space-y-4 rounded-2xl border border-line bg-surface p-6 shadow-panel">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={d.contact.name} htmlFor="c-name">
                <Input id="c-name" value={form.name} onChange={set("name")} maxLength={120} autoComplete="name" />
              </Field>
              <Field label={d.contact.email} htmlFor="c-email">
                <Input id="c-email" type="email" required value={form.email} onChange={set("email")} autoComplete="email" />
              </Field>
            </div>
            <Field label={d.contact.topic} htmlFor="c-topic">
              <Select id="c-topic" value={form.topic} onChange={set("topic")}>
                {Object.entries(d.contact.topics).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={d.contact.message} htmlFor="c-msg">
              <Textarea id="c-msg" required value={form.message} onChange={set("message")} maxLength={4000} />
            </Field>
            {err ? <ErrorBox error={err} /> : null}
            <Button type="submit" loading={busy}>
              {d.contact.send}
            </Button>
          </form>
        )}
      </div>
    </Container>
  );
}
