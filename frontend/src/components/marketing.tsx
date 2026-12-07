"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useId, useState } from "react";
import { ArrowUpRight, Check, Globe, Link2, Mail, Megaphone, MessageSquareText, Minus, Phone, Plus, QrCode } from "lucide-react";
import { api, type Indicator, type Plan, type ScanResponse, type ScanType } from "@/lib/api";
import { annotate } from "@/lib/highlight";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { AnnotatedText, MarkNumber } from "./annotated";
import { GuestScanner } from "./scan-forms";
import { Badge, Button, cx, ErrorBox, Field, Input, LinkButton, Notice, Select, Textarea } from "./ui";
import { VerdictBand, VerdictScale } from "./verdict";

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
    <div className="max-w-2xl pb-10 pt-12 sm:pt-16">
      <h1 className="hyphens-auto text-[2rem] font-semibold leading-[1.1] tracking-tight text-fg [overflow-wrap:anywhere] sm:text-[2.75rem]">{title}</h1>
      {intro ? <p className="mt-4 text-lg text-muted">{intro}</p> : null}
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h2 className="max-w-[24ch] text-[1.75rem] font-semibold text-fg sm:text-[2rem]">{children}</h2>;
}

function ModuleList({ types }: { types: ScanType[] }) {
  const { d, href } = useI18n();
  return (
    <ul className="divide-y divide-line border-y border-line">
      {types.map((tp) => {
        const Icon = SCAN_ICONS[tp];
        return (
          <li key={tp}>
            <Link href={href(`/app/scan/${tp}`)} className="group grid grid-cols-[1.5rem_minmax(0,1fr)_auto] gap-x-4 py-5">
              <Icon className="mt-0.5 size-5 text-accent" />
              <span>
                <span className="block text-lg font-semibold leading-snug text-fg decoration-accent underline-offset-4 group-hover:underline">
                  {d.scanTypes[tp].long}
                </span>
                <span className="mt-1 block max-w-[55ch] text-muted">{d.scanTypes[tp].text}</span>
              </span>
              <ArrowUpRight className="mt-1 size-5 text-muted transition-colors group-hover:text-accent" aria-hidden />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function ModuleGrid({ as: H = "h3" }: { as?: "h2" | "h3" }) {
  const { d } = useI18n();
  const types = Object.keys(d.scanTypes) as ScanType[];
  const pro = types.filter((tp) => !FREE_TYPES.includes(tp));
  return (
    <div className="grid gap-x-14 gap-y-10 lg:grid-cols-2">
      <div>
        <H className="mb-3 font-medium text-muted">{d.landing.modulesFree}</H>
        <ModuleList types={FREE_TYPES} />
      </div>
      <div>
        <H className="mb-3 font-medium text-muted">{d.landing.modulesPro}</H>
        <ModuleList types={pro} />
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ landing */

/** A written sample shown before the first check: the product's idea, without a claimed score. */
function SampleSheet() {
  const { d, locale } = useI18n();
  const marks: Indicator[] = d.landing.sampleMarks.map((s, i) => ({
    code: `sample_${i}`,
    category: "sample",
    kind: "risk",
    title: s.t,
    description: s.d,
    source: "rules",
    evidence: { match: s.m },
    contribution: i === 0 ? 10 : 20,
  }));
  const ann = annotate(d.landing.exampleMessage, marks);
  return (
    <>
      <h2 className="font-medium text-muted">{d.landing.sampleTitle}</h2>
      <div lang={locale === "kk" ? "kk" : "ru"} className="mt-3">
        <AnnotatedText segments={ann.segments} className="text-xl sm:text-2xl sm:leading-[1.75]" />
      </div>
      <ol className="mt-6 divide-y divide-line border-t border-line">
        {marks.map((m, i) => {
          const n = ann.numbers.get(i);
          return (
            <li key={m.code} className="flex gap-4 py-3.5">
              {n ? <MarkNumber n={n} tone={(m.contribution ?? 0) >= 15 ? "danger" : "caution"} /> : null}
              <div>
                <p className="font-semibold text-fg">{m.title}</p>
                <p className="mt-0.5 text-muted">{m.description}</p>
              </div>
            </li>
          );
        })}
      </ol>
      <p className="border-t border-line pt-3.5 text-sm text-muted">{d.landing.sampleNote}</p>
    </>
  );
}

/** The guest's own result: verdict, marked text, the heaviest reasons and the first next step. */
function GuestResult({ res, source }: { res: ScanResponse; source: string }) {
  const { d } = useI18n();
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const r = res.result;
  const risks = r.indicators.filter((i) => i.kind === "risk");
  const ann = annotate(source, risks);
  const rows = risks
    .map((ind, i) => ({ ind, n: ann.numbers.get(i) }))
    .sort((a, b) => (a.n ?? 999) - (b.n ?? 999))
    .slice(0, Math.max(4, ann.numbers.size));
  return (
    <div>
      <VerdictBand score={r.risk_score} category={r.risk_category} />
      <div className="px-1 pt-5">
        <AnnotatedText segments={ann.segments} idPrefix={uid} className="max-h-72 overflow-y-auto" />
        {rows.length ? (
          <ul className="mt-5 divide-y divide-line border-t border-line">
            {rows.map(({ ind, n }) => (
              <li key={ind.code} id={n ? `${uid}-${n}` : undefined} tabIndex={n ? -1 : undefined} className="ss-target flex gap-4 py-3.5">
                {n ? <MarkNumber n={n} tone={(ind.contribution ?? 0) >= 15 ? "danger" : "caution"} /> : null}
                <div>
                  <p className="font-semibold text-fg">{ind.title}</p>
                  {ind.description ? <p className="mt-0.5 text-muted">{ind.description}</p> : null}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-4 text-muted">{d.result.nothingFound}</p>
        )}
        {r.recommendations?.[0] ? (
          <div className="border-t border-line pt-4">
            <p className="font-semibold text-fg">{d.result.todo}</p>
            <p className="mt-1 text-fg">{r.recommendations[0].text}</p>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function Landing() {
  const { d, href } = useI18n();
  const [shown, setShown] = useState<{ res: ScanResponse; source: string } | null>(null);
  return (
    <>
      <section>
        <Container className="grid gap-x-14 gap-y-12 pb-16 pt-10 sm:pt-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:pb-24">
          <div>
            <h1 className="text-[2.25rem] font-bold leading-[1.08] tracking-[-0.025em] text-fg sm:text-[2.75rem] xl:text-[3.25rem]">
              {d.landing.heroTitle}
            </h1>
            <p className="mt-4 max-w-[48ch] text-lg text-muted">{d.landing.heroText}</p>
            <GuestScanner
              className="mt-8"
              note={d.landing.guestNote}
              onResult={(res, source) => setShown(res ? { res, source } : null)}
            />
          </div>
          <div aria-live="polite" className="min-w-0 self-start rounded-lg border border-line bg-surface p-5 sm:p-7">
            {shown ? <GuestResult key={shown.source} res={shown.res} source={shown.source} /> : <SampleSheet />}
          </div>
        </Container>
      </section>

      <section className="border-t border-line">
        <Container className="py-16 sm:py-20">
          <SectionTitle>{d.landing.howTitle}</SectionTitle>
          <ol className="mt-8 grid gap-8 md:grid-cols-3 md:gap-10">
            {d.landing.how.map((s, i) => (
              <li key={s.t}>
                <p className="text-lg font-semibold text-fg">
                  {i + 1}. {s.t}
                </p>
                <p className="mt-1.5 text-muted">{s.d}</p>
              </li>
            ))}
          </ol>
        </Container>
      </section>

      <section className="border-t border-line bg-surface">
        <Container className="py-16 sm:py-20">
          <SectionTitle>{d.landing.modulesTitle}</SectionTitle>
          <div className="mt-8">
            <ModuleGrid />
          </div>
        </Container>
      </section>

      <section className="bg-accent text-accent-ink dark:bg-surface-2 dark:text-fg">
        <Container className="grid gap-x-14 gap-y-8 py-16 sm:py-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
          <h2 className="max-w-[18ch] text-[1.75rem] font-semibold sm:text-[2rem]">{d.landing.kzTitle}</h2>
          <ul className="space-y-5 text-lg">
            {d.landing.kz.map((x) => (
              <li key={x} className="max-w-[60ch]">
                {x}
              </li>
            ))}
          </ul>
        </Container>
      </section>

      <section>
        <Container className="grid gap-x-14 gap-y-8 py-16 sm:py-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
          <SectionTitle>{d.landing.honestTitle}</SectionTitle>
          <div>
            <p className="max-w-[60ch] text-lg text-fg">{d.landing.honestText}</p>
            <div className="mt-8 max-w-xl">
              <VerdictScale score={null} />
              <p className="mt-4 font-semibold text-fg">{d.risk.verdicts.low}</p>
              <p className="mt-1 text-muted">{d.risk.notGuarantee}</p>
            </div>
          </div>
        </Container>
      </section>

      <section className="border-t border-line">
        <Container className="flex flex-col items-start gap-8 pt-16 sm:pt-20 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl">
            <SectionTitle>{d.landing.ctaTitle}</SectionTitle>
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
      <dl className="divide-y divide-line border-y border-line">
        {d.features.items.map((f) => (
          <div key={f.t} className="grid gap-x-14 gap-y-1 py-5 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
            <dt className="text-lg font-semibold text-fg">{f.t}</dt>
            <dd className="max-w-[65ch] text-muted">{f.d}</dd>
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
      <ModuleGrid as="h2" />
    </Container>
  );
}

/* ------------------------------------------------------------------ pricing */

const FALLBACK_PRICES: Record<string, number> = { free: 0, pro: 2990, business: 19990 };
const PLAN_CODES = ["free", "pro", "business"] as const;
type PlanCode = (typeof PLAN_CODES)[number];

function YesNo({ on }: { on: boolean }) {
  const { d } = useI18n();
  return (
    <>
      {on ? <Check className="size-5 text-accent" aria-hidden /> : <Minus className="size-5 text-muted" aria-hidden />}
      <span className="sr-only">{on ? d.common.yes : d.common.no}</span>
    </>
  );
}

export function PricingPage() {
  const { d, t, href, kzt, num } = useI18n();
  const { me } = useSession();
  const [plans, setPlans] = useState<Plan[] | null>(null);
  useEffect(() => {
    api<Plan[]>("/billing/plans", { personal: true })
      .then(setPlans)
      .catch(() => setPlans(null));
  }, []);

  const c = d.pricing.compare;
  const cols = PLAN_CODES.map((code) => {
    const plan = plans?.find((p) => p.code === code);
    return {
      code,
      plan,
      name: plan?.name ?? code[0].toUpperCase() + code.slice(1),
      price: plan?.price_kzt ?? FALLBACK_PRICES[code],
      current: me?.plan.code === code,
      copy: d.pricing.plans[code],
    };
  });
  const ready = cols.every((x) => x.plan);

  const number = (v: number | undefined) => (v ? num(v) : <YesNo on={false} />);
  const modules = (m: string[] | undefined) =>
    (m?.length ?? 0) >= Object.keys(d.scanTypes).length ? c.all : (m ?? []).map((x) => d.scanTypes[x as ScanType]?.name ?? x).join(", ");
  const rows: { label: string; cell: (p: Plan) => React.ReactNode }[] = [
    { label: c.rows.daily, cell: (p) => number(p.entitlements.daily_scan_limit) },
    { label: c.rows.modules, cell: (p) => modules(p.entitlements.modules) },
    { label: c.rows.history, cell: (p) => number(p.entitlements.history_days) },
    { label: c.rows.seats, cell: (p) => number(p.entitlements.seats) },
    { label: c.rows.pdf, cell: (p) => <YesNo on={!!p.entitlements.pdf_reports} /> },
    { label: c.rows.bulk, cell: (p) => number(p.entitlements.bulk_max) },
    { label: c.rows.api, cell: (p) => <YesNo on={!!p.entitlements.api_access} /> },
    { label: c.rows.org, cell: (p) => <YesNo on={!!p.entitlements.org_reports} /> },
  ];

  const choose = (code: PlanCode, name: string) =>
    code === "free" ? (
      <LinkButton href={href(me ? "/app" : "/register")} variant="secondary" className="w-full">
        {me ? d.nav.openApp : d.common.startFree}
      </LinkButton>
    ) : (
      <LinkButton href={href(me ? "/app/billing" : `/register?plan=${code}`)} variant={code === "pro" ? "primary" : "secondary"} className="w-full">
        {t(d.pricing.choose, { plan: name })}
      </LinkButton>
    );
  const points = (list: string[]) => (
    <ul className="space-y-2">
      {list.map((p) => (
        <li key={p} className="flex gap-2.5 text-fg">
          <Check className="mt-1 size-4 shrink-0 text-accent" aria-hidden />
          {p}
        </li>
      ))}
    </ul>
  );

  return (
    <Container>
      <PageTitle title={d.pricing.title} intro={d.pricing.intro} />

      <table className="hidden w-full table-fixed border-collapse text-left md:table">
        <caption className="sr-only">{c.title}</caption>
        <thead>
          <tr className="align-top">
            {/* The label column is matched by an empty one on the right, so the three plans sit in the middle of the page. */}
            <td className="w-[15%]" />
            {cols.map((x) => (
              <th key={x.code} scope="col" className="px-5 pb-5 font-normal">
                <span className="flex min-h-8 flex-wrap items-center gap-2">
                  <span className="text-xl font-semibold text-fg">{x.name}</span>
                  {x.current ? <Badge tone="accent">{d.pricing.current}</Badge> : null}
                </span>
                <span className="mt-1 block text-sm text-muted">{x.copy.tagline}</span>
              </th>
            ))}
            <td className="w-[15%]" aria-hidden />
          </tr>
          <tr>
            <td />
            {cols.map((x) => (
              <td key={x.code} className="px-5 pb-6">
                <p>
                  <span className="text-[2rem] font-semibold leading-none tabular-nums text-fg">{kzt(x.price)}</span>{" "}
                  <span className="text-sm text-muted">{d.common.perMonth}</span>
                </p>
                <div className="mt-5">{choose(x.code, x.name)}</div>
              </td>
            ))}
            <td aria-hidden />
          </tr>
        </thead>
        <tbody>
          {ready ? (
            rows.map((r) => (
              <tr key={r.label} className="border-t border-line">
                <th scope="row" className="py-3.5 pr-4 font-normal text-muted">
                  {r.label}
                </th>
                {cols.map((x) => (
                  <td key={x.code} className="px-5 py-3.5 text-fg">
                    {x.plan ? r.cell(x.plan) : null}
                  </td>
                ))}
                <td aria-hidden />
              </tr>
            ))
          ) : (
            <tr className="border-t border-line align-top">
              <th scope="row" className="py-5 pr-4 font-normal text-muted">
                {c.title}
              </th>
              {cols.map((x) => (
                <td key={x.code} className="px-5 py-5">
                  {points(x.copy.points)}
                </td>
              ))}
              <td aria-hidden />
            </tr>
          )}
        </tbody>
      </table>

      <div className="divide-y divide-line border-y border-line md:hidden">
        {cols.map((x) => (
          <section key={x.code} className="py-7">
            <h2 className="flex flex-wrap items-center gap-2 text-xl font-semibold text-fg">
              {x.name}
              {x.current ? <Badge tone="accent">{d.pricing.current}</Badge> : null}
            </h2>
            <p className="mt-1 text-muted">{x.copy.tagline}</p>
            <p className="mt-4">
              <span className="text-[2rem] font-semibold leading-none tabular-nums text-fg">{kzt(x.price)}</span>{" "}
              <span className="text-sm text-muted">{d.common.perMonth}</span>
            </p>
            {x.plan?.entitlements.daily_scan_limit ? (
              <p className="mt-1 text-muted">{t(d.pricing.perDay, { n: x.plan.entitlements.daily_scan_limit })}</p>
            ) : null}
            <div className="mt-5">{points(x.copy.points)}</div>
            <div className="mt-6">{choose(x.code, x.name)}</div>
          </section>
        ))}
      </div>

      <Notice tone="info" className="mt-8">
        {d.pricing.sandboxNote}
      </Notice>
      <section className="mt-16 max-w-3xl">
        <SectionTitle>{d.pricing.faqTitle}</SectionTitle>
        <Faq items={d.pricing.faq} className="mt-6" />
      </section>
    </Container>
  );
}

function Faq({ items, className }: { items: { q: string; a: string }[]; className?: string }) {
  return (
    <div className={cx("divide-y divide-line border-y border-line", className)}>
      {items.map((f) => (
        <details key={f.q} className="group">
          <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-3 text-lg font-medium text-fg hover:text-accent [&::-webkit-details-marker]:hidden">
            {f.q}
            <Plus className="size-5 shrink-0 text-muted transition-transform duration-150 group-open:rotate-45" aria-hidden />
          </summary>
          <p className="max-w-[65ch] pb-5 text-muted">{f.a}</p>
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
      <div className="prose-ss text-lg text-fg">
        {d.about.body.map((p) => (
          <p key={p}>{p}</p>
        ))}
        <h2>{d.about.dataTitle}</h2>
        <p>{d.about.dataText}</p>
        <p className="text-base text-muted">{d.landing.disclaimer}</p>
      </div>
    </Container>
  );
}

export function HelpPage() {
  const { d, href } = useI18n();
  return (
    <Container>
      <PageTitle title={d.help.title} intro={d.help.intro} />
      <div className="grid gap-x-14 gap-y-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        {/* Someone who has just lost money needs this before the questions. */}
        <aside className="space-y-6 lg:order-2">
          <div className="rounded-lg bg-danger-soft p-5">
            <h2 className="flex items-center gap-2 text-lg font-semibold text-fg">
              <Phone className="size-5 shrink-0 text-danger" aria-hidden />
              {d.help.urgentTitle}
            </h2>
            <p className="mt-2 text-fg">{d.help.urgentText}</p>
          </div>
          <LinkButton href={href("/contact")} variant="secondary">
            {d.nav.contact}
          </LinkButton>
        </aside>
        <Faq items={d.help.faq} className="lg:order-1 lg:self-start" />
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
      <Notice tone="warn" className="max-w-3xl">
        {d.common.draftBanner}
      </Notice>
      <div className="prose-ss text-fg">
        {sections.map((s) => (
          <section key={s.h}>
            <h2>{s.h}</h2>
            <p>{s.p}</p>
          </section>
        ))}
      </div>
    </Container>
  );
}

/* ------------------------------------------------------------------ contact */

export function ContactPage() {
  const { d, t, locale, href } = useI18n();
  const { me } = useSession();
  const params = useSearchParams();
  const [form, setForm] = useState(() => {
    // "This result is wrong" on a scan result links here with the topic and the scan ID filled in.
    const asked = params.get("topic") ?? "";
    const topic = asked in d.contact.topics ? asked : "general";
    const scan = (params.get("scan") ?? "").replace(/[^A-Za-z0-9-]/g, "").slice(0, 64);
    const message = topic === "false_positive" && scan ? t(d.contact.fpTemplate, { id: scan }) : "";
    return { name: "", email: "", topic, message };
  });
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
      <div className="max-w-xl" aria-live="polite">
        {sent ? (
          <Notice tone="info" title={d.contact.sent}>
            {d.contact.sentText}
            {me ? (
              <span className="mt-2 block">
                <Link href={href("/app/support")} className="font-medium text-accent underline-offset-4 hover:underline">
                  {d.support.title}
                </Link>
              </span>
            ) : null}
          </Notice>
        ) : (
          <form onSubmit={submit} className="space-y-5">
            <div className="grid gap-5 sm:grid-cols-2">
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
            <Button type="submit" size="lg" loading={busy} className="max-sm:w-full">
              {d.contact.send}
            </Button>
          </form>
        )}
      </div>
    </Container>
  );
}
