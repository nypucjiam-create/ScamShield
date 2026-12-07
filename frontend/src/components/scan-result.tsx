"use client";

import { useId, useMemo, useState } from "react";
import { FileDown, Flag, MessageCircleQuestion, ShieldCheck, Trash2 } from "lucide-react";
import { api, download, type Indicator, type ScanResult } from "@/lib/api";
import { annotate } from "@/lib/highlight";
import { LOCALE_LABELS, LOCALES, useI18n, type Locale } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { AnnotatedText, MarkNumber } from "./annotated";
import { Badge, Button, ConfirmDialog, cx, ErrorBox, LinkButton, Notice, Panel, Select } from "./ui";
import { RiskBadge, VerdictBand } from "./verdict";

function SourceLabel({ ind }: { ind: Indicator }) {
  const { d } = useI18n();
  const sources = d.result.sources as Record<string, string>;
  if (ind.verified) {
    // Own span, not <Badge>: Badge never shrinks, and this label is long enough in kk to
    // overflow a narrow result column. Here it may shrink and wrap under the icon's line.
    return (
      <span className="inline-flex min-w-0 max-w-full items-start gap-1 rounded bg-accent-soft px-2 py-0.5 text-sm font-medium text-accent">
        <ShieldCheck className="mt-[0.2em] size-3.5 shrink-0" aria-hidden />
        <span className="min-w-0">{d.result.verified}</span>
      </span>
    );
  }
  return <Badge>{sources[ind.source] ?? ind.source}</Badge>;
}

// Internal codes, or facts the page already shows elsewhere (model version, TLS row in the checks).
const HIDDEN_EVIDENCE = new Set(["model_version", "url_indicators", "technique", "display_hint", "note", "assumed_scheme", "tls"]);

/** Evidence as "label: value". A quoted match is left out when its place is already marked in the text. */
function evidenceParts(ev: unknown, labels: Record<string, string>, yesNo: [string, string], marked: boolean): string[] {
  if (!ev || typeof ev !== "object") return [];
  const parts: string[] = [];
  for (const [k, v] of Object.entries(ev as Record<string, unknown>)) {
    if (v === null || v === undefined || v === "" || HIDDEN_EVIDENCE.has(k) || (k === "match" && marked)) continue;
    const val = Array.isArray(v)
      ? v.slice(0, 6).join(", ")
      : typeof v === "object"
        ? JSON.stringify(v)
        : typeof v === "boolean"
          ? yesNo[v ? 0 : 1]
          : String(v);
    parts.push(`${labels[k] ?? k.replace(/_/g, " ")}: ${val}`);
    if (parts.length >= 4) break;
  }
  return parts;
}

function IndicatorRow({ ind, n, id }: { ind: Indicator; n?: number; id?: string }) {
  const { d, t } = useI18n();
  const ev = evidenceParts(ind.evidence, d.result.evidenceKeys, [d.common.yes, d.common.no], !!n);
  const pts = typeof ind.contribution === "number" && ind.contribution > 0 ? Math.round(ind.contribution) : null;
  return (
    <li id={id} tabIndex={id ? -1 : undefined} className="ss-target flex gap-4 px-5 py-4 transition-colors duration-200">
      {n ? <MarkNumber n={n} tone={(ind.contribution ?? 0) >= 15 ? "danger" : "caution"} /> : null}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h3 className="font-semibold tracking-normal text-fg">{ind.title}</h3>
          {pts && ind.kind === "risk" ? <span className="text-sm font-medium tabular-nums text-muted">{t(d.result.points, { n: pts })}</span> : null}
        </div>
        {ind.description ? <p className="mt-1 max-w-[65ch] text-muted">{ind.description}</p> : null}
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          <SourceLabel ind={ind} />
          {ev.length ? (
            <p className="text-sm text-muted [overflow-wrap:anywhere]">
              <span className="sr-only">{d.result.evidence}: </span>
              {ev.join("; ")}
            </p>
          ) : null}
        </div>
      </div>
    </li>
  );
}

type QrPayload = { type: string; payload: string };
type LinkArt = {
  url: string;
  risk_score: number;
  risk_category: ScanResult["risk_category"];
  opened?: boolean;
  final_url?: string | null;
  title?: string | null;
};
type HttpArt = { final_url?: string; status?: number; redirects?: number };
type PageArt = { title?: string | null; forms?: number; asks?: string[]; external_domains?: string[] };
type TlsArt = { valid?: boolean | null; issuer?: string | null };

const RISKY_ASKS = new Set(["password", "card", "otp", "iin", "seed"]);

/** What the isolated fetch actually saw: where the link ended up and what the page asks for. */
function PageFacts({ art }: { art: Record<string, unknown> }) {
  const { d, t } = useI18n();
  const P = d.result.page;
  const http = (art.http ?? null) as HttpArt | null;
  const page = (art.page ?? null) as PageArt | null;
  const tls = (art.tls ?? null) as TlsArt | null;
  const age = typeof art.domain_age_days === "number" ? art.domain_age_days : null;
  if (!http && !page && !tls && age === null) return null;
  const fields = P.fields as Record<string, string>;
  const asks = (page?.asks ?? []).filter((a) => RISKY_ASKS.has(a));
  const rows: { k: string; v: React.ReactNode }[] = [];
  const add = (k: string, v: React.ReactNode) => rows.push({ k, v });
  if (http?.final_url) {
    add(
      P.opened,
      <>
        <span className="[overflow-wrap:anywhere]">{http.final_url}</span>
        {http.redirects ? <span className="text-muted">{`, ${P.redirects.toLowerCase()}: ${http.redirects}`}</span> : null}
      </>,
    );
  }
  if (typeof http?.status === "number") add(P.status, <span className="tabular-nums">{http.status}</span>);
  if (page?.title) add(P.pageTitle, <span className="[overflow-wrap:anywhere]">{page.title}</span>);
  if (page) {
    add(
      P.asks,
      asks.length ? (
        <span className="flex flex-wrap gap-1.5">
          {asks.map((a) => (
            <Badge key={a} tone="danger">
              {fields[a] ?? a}
            </Badge>
          ))}
        </span>
      ) : (
        <span className="text-muted">{P.asksNone}</span>
      ),
    );
    if (typeof page.forms === "number") add(P.forms, <span className="tabular-nums">{page.forms}</span>);
    if (page.external_domains?.length) add(P.external, <span className="[overflow-wrap:anywhere]">{page.external_domains.slice(0, 5).join(", ")}</span>);
  }
  if (age !== null) add(P.domainAge, <span className="tabular-nums">{t(P.days, { n: age })}</span>);
  if (tls && typeof tls.valid === "boolean") {
    add(
      P.tls,
      <span className={tls.valid ? undefined : "text-danger"}>
        {tls.valid ? P.tlsValid : P.tlsInvalid}
        {tls.issuer ? <span className="text-muted">, {tls.issuer}</span> : null}
      </span>,
    );
  }
  return (
    <section>
      <h2 className="text-lg font-semibold text-fg">{P.title}</h2>
      <Panel as="div" className="mt-3 px-5 py-2">
        <dl className="divide-y divide-line">
          {rows.map(({ k, v }) => (
            <div key={k} className="grid gap-x-6 gap-y-0.5 py-3 sm:grid-cols-[11rem_minmax(0,1fr)]">
              <dt className="text-sm text-muted">{k}</dt>
              <dd className="min-w-0 text-fg">{v}</dd>
            </div>
          ))}
        </dl>
      </Panel>
    </section>
  );
}

function SideSection({ title, children, className }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={className}>
      <h2 className="text-lg font-semibold text-fg">{title}</h2>
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function ScanResultView({
  result,
  scanId,
  stored,
  canDelete,
  onDeleted,
  excerpt,
  sourceText,
}: {
  result: ScanResult;
  scanId?: string | null;
  stored?: boolean;
  canDelete?: boolean;
  onDeleted?: () => void;
  /** Stored, already masked text of a past check. */
  excerpt?: string;
  /** The text as the user typed it, kept in memory for this screen only. */
  sourceText?: string;
}) {
  const { d, t, href, locale, date } = useI18n();
  const { me } = useSession();
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const [lang, setLang] = useState<Locale>(locale);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [confirm, setConfirm] = useState(false);
  const [delBusy, setDelBusy] = useState(false);

  const risks = useMemo(() => result.indicators.filter((i) => i.kind === "risk"), [result.indicators]);
  const mitig = result.indicators.filter((i) => i.kind === "mitigation");
  const info = result.indicators.filter((i) => i.kind === "info");
  const art = result.artifacts ?? {};
  const payloads = Array.isArray(art.payloads) ? (art.payloads as QrPayload[]) : [];
  const links = Array.isArray(art.links) ? (art.links as LinkArt[]) : [];
  const ocr = typeof art.ocr_text === "string" ? art.ocr_text : null;
  const text = sourceText?.trim() || excerpt || "";
  const ann = useMemo(() => annotate(text, risks), [text, risks]);
  const row = (i: Indicator, idx: number) => ({ ind: i, n: ann.numbers.get(idx) });
  // Marked rows first, in reading order; the rest keep the engine's order.
  const rows = risks.map(row).sort((a, b) => (a.n ?? 999) - (b.n ?? 999));
  const checks = result.checks;
  const pdfAllowed = !!me?.plan.entitlements.pdf_reports;
  const ds = d.result.dsStatus as Record<string, string>;
  const checkNames = d.result.checkNames as Record<string, string>;
  const explSource = result.explanation_source?.startsWith("llm") ? d.result.explanationSource.llm : d.result.explanationSource.template;

  async function makePdf() {
    if (!scanId) return;
    setPdfBusy(true);
    setErr(null);
    try {
      const rep = await api<{ id: string }>(`/reports/scans/${scanId}/pdf`, { method: "POST", query: { locale: lang } });
      await download(`/reports/${rep.id}/download`, `scamshield-${scanId.slice(0, 8)}-${lang}.pdf`);
    } catch (e) {
      setErr(e);
    } finally {
      setPdfBusy(false);
    }
  }

  async function remove() {
    if (!scanId) return;
    setDelBusy(true);
    try {
      await api(`/scans/${scanId}`, { method: "DELETE" });
      setConfirm(false);
      onDeleted?.();
    } catch (e) {
      setErr(e);
      setConfirm(false);
    } finally {
      setDelBusy(false);
    }
  }

  return (
    <div className="space-y-8">
      <VerdictBand score={result.risk_score} category={result.risk_category} />

      <div className="grid gap-x-10 gap-y-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
        {/* On a phone the next steps come right after the verdict. */}
        {result.recommendations?.length ? (
          <SideSection title={d.result.todo} className="lg:col-start-2 lg:row-start-1">
            <ul className="space-y-3">
              {result.recommendations.map((r) => (
                <li key={r.key} className="max-w-[60ch] border-t border-line pt-3 text-fg first:border-0 first:pt-0">
                  {r.text}
                </li>
              ))}
            </ul>
          </SideSection>
        ) : null}

        <div className="min-w-0 space-y-8 lg:col-start-1 lg:row-span-3 lg:row-start-1">
          {text ? (
            <Panel className="px-5 py-5">
              <h2 className="text-lg font-semibold text-fg">{d.history.input}</h2>
              <AnnotatedText segments={ann.segments} idPrefix={uid} className="mt-3 max-h-[28rem] overflow-y-auto" />
              {ann.numbers.size ? <p className="mt-4 text-sm text-muted">{d.result.marksNote}</p> : null}
            </Panel>
          ) : null}

          {result.explanation ? (
            <section>
              <h2 className="text-lg font-semibold text-fg">{d.result.summary}</h2>
              <p className="mt-2 max-w-[68ch] whitespace-pre-line text-fg">{result.explanation}</p>
              <p className="mt-2 text-sm text-muted">{explSource}</p>
            </section>
          ) : null}

          <section>
            <h2 className="text-lg font-semibold text-fg">{d.result.found}</h2>
            {rows.length ? (
              <Panel as="div" className="mt-3 overflow-hidden">
                <ul className="divide-y divide-line">
                  {rows.map(({ ind, n }) => (
                    <IndicatorRow key={ind.code} ind={ind} n={n} id={n ? `${uid}-${n}` : undefined} />
                  ))}
                </ul>
              </Panel>
            ) : (
              <p className="mt-2 max-w-[65ch] text-muted">{d.result.nothingFound}</p>
            )}
          </section>

          {mitig.length ? (
            <section>
              <h2 className="text-lg font-semibold text-fg">{d.result.reassuring}</h2>
              <Panel as="div" className="mt-3">
                <ul className="divide-y divide-line">
                  {mitig.map((i) => (
                    <IndicatorRow key={i.code} ind={i} />
                  ))}
                </ul>
              </Panel>
            </section>
          ) : null}

          {info.length ? (
            <section>
              <h2 className="text-lg font-semibold text-fg">{d.result.forInfo}</h2>
              <Panel as="div" className="mt-3">
                <ul className="divide-y divide-line">
                  {info.map((i) => (
                    <IndicatorRow key={i.code} ind={i} />
                  ))}
                </ul>
              </Panel>
            </section>
          ) : null}

          <PageFacts art={art} />

          {payloads.length ? (
            <section>
              <h2 className="text-lg font-semibold text-fg">{d.result.qrPayload}</h2>
              <ul className="mt-3 divide-y divide-line border-y border-line">
                {payloads.map((p, i) => (
                  <li key={i} className="py-3">
                    <span className="mr-3 text-sm text-muted">{p.type}</span>
                    <span className="text-fg [overflow-wrap:anywhere]">{p.payload}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {ocr ? (
            <section>
              <h2 className="text-lg font-semibold text-fg">{d.result.ocrText}</h2>
              <p className="mt-2 max-w-[68ch] whitespace-pre-line text-muted [overflow-wrap:anywhere]">{ocr}</p>
            </section>
          ) : null}

          {links.length ? (
            <section>
              <h2 className="text-lg font-semibold text-fg">{d.result.links}</h2>
              <ul className="mt-3 divide-y divide-line border-y border-line">
                {links.map((l, i) => (
                  <li key={i} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="text-fg [overflow-wrap:anywhere]">{l.url}</p>
                      {l.final_url && l.final_url !== l.url ? (
                        <p className="mt-0.5 text-sm text-muted [overflow-wrap:anywhere]">
                          {d.result.page.leadsTo}: {l.final_url}
                        </p>
                      ) : null}
                      {l.title ? <p className="mt-0.5 text-sm text-muted [overflow-wrap:anywhere]">«{l.title}»</p> : null}
                    </div>
                    <RiskBadge category={l.risk_category} score={l.risk_score} />
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </div>

        <div className="space-y-8 lg:col-start-2">
          <SideSection title={d.risk.coverage}>
            <p className="text-fg">
              {d.risk.coverageLevels[result.evidence_coverage]}
              {checks ? <span className="text-muted">, {t(d.result.checksDone, { c: checks.completed, p: checks.planned })}</span> : null}
            </p>
            <p className="mt-1 text-sm text-muted">{d.risk.coverageHint}</p>
            {result.assessed_at ? (
              <p className="mt-2 text-sm text-muted">
                {d.result.assessedAt}: {date(result.assessed_at, true)}
              </p>
            ) : null}
          </SideSection>

          {result.limitations?.length ? (
            <SideSection title={d.result.limitations}>
              <ul className="space-y-2 text-sm text-muted">
                {result.limitations.map((l) => (
                  <li key={l.key}>{l.text}</li>
                ))}
              </ul>
            </SideSection>
          ) : null}

          {result.data_sources?.length ? (
            <SideSection title={d.result.checks}>
              <ul className="space-y-1.5 text-sm">
                {result.data_sources.map((s, i) => (
                  <li key={`${s.name}-${i}`} className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0 text-fg [overflow-wrap:anywhere]">{checkNames[s.name] ?? s.name.replace(/_/g, " ")}</span>
                    <span className={cx("shrink-0", s.status === "error" || s.status === "timeout" ? "text-warn" : "text-muted")}>{ds[s.status] ?? s.status}</span>
                  </li>
                ))}
              </ul>
              {result.engine_version ? (
                <p className="mt-3 text-sm text-muted">{t(d.result.versions, { e: result.engine_version, m: result.model_version ?? "-" })}</p>
              ) : null}
            </SideSection>
          ) : null}
        </div>
      </div>

      {err ? <ErrorBox error={err} /> : null}

      {stored && scanId ? (
        <div className="flex flex-wrap items-center gap-3 border-t border-line pt-5">
          {pdfAllowed ? (
            <>
              <label htmlFor={`${uid}-lang`} className="sr-only">
                {d.common.language}
              </label>
              <Select id={`${uid}-lang`} value={lang} onChange={(e) => setLang(e.target.value as Locale)} className="w-40">
                {LOCALES.map((l) => (
                  <option key={l} value={l}>
                    {LOCALE_LABELS[l]}
                  </option>
                ))}
              </Select>
            </>
          ) : null}
          <Button variant="secondary" onClick={makePdf} loading={pdfBusy} disabled={!pdfAllowed}>
            <FileDown className="size-4" aria-hidden />
            {pdfBusy ? d.result.pdfPreparing : d.result.pdf}
          </Button>
          <LinkButton href={href(`/app/assistant?scan=${scanId}`)} variant="secondary">
            <MessageCircleQuestion className="size-4" aria-hidden />
            {d.result.ask}
          </LinkButton>
          <LinkButton href={href(`/contact?topic=false_positive&scan=${scanId}`)} variant="ghost">
            <Flag className="size-4" aria-hidden />
            {d.result.wrong}
          </LinkButton>
          {canDelete ? (
            <Button variant="ghost" onClick={() => setConfirm(true)}>
              <Trash2 className="size-4" aria-hidden />
              {d.result.deleteScan}
            </Button>
          ) : null}
          {!pdfAllowed ? <span className="text-sm text-muted">{d.result.pdfLocked}</span> : null}
        </div>
      ) : stored === false ? (
        <Notice tone="info">{d.result.guest}</Notice>
      ) : null}

      <ConfirmDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        onConfirm={remove}
        busy={delBusy}
        title={d.result.deleteScan}
        text={d.history.confirmDelete}
        confirmLabel={d.common.delete}
      />
    </div>
  );
}
