"use client";

import Link from "next/link";
import { useState } from "react";
import { CheckCircle2, CircleDashed, FileDown, MessageCircleQuestion, ShieldCheck, Trash2, TriangleAlert } from "lucide-react";
import { api, download, type Indicator, type ScanResult } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import { Badge, Button, ConfirmDialog, cx, ErrorBox, Notice, Panel } from "./ui";
import { RiskBadge, VerdictHeadline, VerdictScale } from "./verdict";

const SOURCE_TONE: Record<string, "accent" | "neutral" | "warn" | "ok"> = {
  rule: "neutral",
  ml: "warn",
  external: "accent",
  header: "neutral",
  ai: "warn",
};

function SourceChip({ ind }: { ind: Indicator }) {
  const { d } = useI18n();
  const sources = d.result.sources as Record<string, string>;
  if (ind.verified) {
    return (
      <Badge tone="ok">
        <ShieldCheck className="size-3" aria-hidden />
        {d.result.verified}
      </Badge>
    );
  }
  return <Badge tone={SOURCE_TONE[ind.source] ?? "neutral"}>{sources[ind.source] ?? ind.source}</Badge>;
}

function evidenceText(ev: unknown): string | null {
  if (!ev || typeof ev !== "object") return null;
  const parts: string[] = [];
  for (const [k, v] of Object.entries(ev as Record<string, unknown>)) {
    if (v === null || v === undefined || v === "") continue;
    const val = Array.isArray(v) ? v.slice(0, 6).join(", ") : typeof v === "object" ? JSON.stringify(v) : String(v);
    parts.push(`${k.replace(/_/g, " ")}: ${val}`);
    if (parts.length >= 4) break;
  }
  return parts.length ? parts.join(" · ") : null;
}

function IndicatorRow({ ind }: { ind: Indicator }) {
  const { d, t } = useI18n();
  const ev = evidenceText(ind.evidence);
  const pts = typeof ind.contribution === "number" && ind.contribution > 0 ? Math.round(ind.contribution) : null;
  const mitigation = ind.kind !== "risk";
  return (
    <li className="flex gap-3 px-5 py-4">
      <div className={cx("mt-0.5 shrink-0", mitigation ? "text-ok" : "text-warn")}>
        {mitigation ? <CheckCircle2 className="size-5" aria-hidden /> : <TriangleAlert className="size-5" aria-hidden />}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-medium text-fg">{ind.title}</p>
          <SourceChip ind={ind} />
          {pts ? <span className="text-xs tabular-nums text-muted">{t(d.result.points, { n: pts })}</span> : null}
        </div>
        {ind.description ? <p className="mt-1 text-sm text-muted">{ind.description}</p> : null}
        {ev ? (
          <p className="mt-1.5 break-words font-mono text-xs text-muted/90">
            <span className="sr-only">{d.result.evidence}: </span>
            {ev}
          </p>
        ) : null}
      </div>
    </li>
  );
}

type QrPayload = { type: string; payload: string };
type LinkArt = { url: string; risk_score: number; risk_category: ScanResult["risk_category"] };

export function ScanResultView({
  result,
  scanId,
  stored,
  canDelete,
  onDeleted,
  excerpt,
}: {
  result: ScanResult;
  scanId?: string | null;
  stored?: boolean;
  canDelete?: boolean;
  onDeleted?: () => void;
  excerpt?: string;
}) {
  const { d, t, href, locale, date } = useI18n();
  const { me } = useSession();
  const [pdfBusy, setPdfBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [confirm, setConfirm] = useState(false);
  const [delBusy, setDelBusy] = useState(false);

  const risks = result.indicators.filter((i) => i.kind === "risk");
  const mitig = result.indicators.filter((i) => i.kind !== "risk");
  const art = result.artifacts ?? {};
  const payloads = Array.isArray(art.payloads) ? (art.payloads as QrPayload[]) : [];
  const links = Array.isArray(art.links) ? (art.links as LinkArt[]) : [];
  const ocr = typeof art.ocr_text === "string" ? art.ocr_text : null;
  const checks = result.checks;
  const pdfAllowed = !!me?.plan.entitlements.pdf_reports;
  const ds = d.result.dsStatus as Record<string, string>;
  const explSource = result.explanation_source?.startsWith("llm") ? d.result.explanationSource.llm : d.result.explanationSource.template;

  async function makePdf() {
    if (!scanId) return;
    setPdfBusy(true);
    setErr(null);
    try {
      const rep = await api<{ id: string }>(`/reports/scans/${scanId}/pdf`, { method: "POST", query: { locale } });
      await download(`/reports/${rep.id}/download`, `scamshield-${scanId.slice(0, 8)}.pdf`);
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
    <div className="space-y-5">
      <Panel className="overflow-hidden">
        <div className="space-y-6 px-5 py-6 sm:px-7">
          <VerdictHeadline score={result.risk_score} category={result.risk_category} />
          <VerdictScale score={result.risk_score} category={result.risk_category} />
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
            <span className="text-muted">
              {d.risk.coverage}:{" "}
              <span className="font-medium text-fg">{d.risk.coverageLevels[result.evidence_coverage]}</span>
              {checks ? <span className="text-muted"> · {t(d.result.checksDone, { c: checks.completed, p: checks.planned })}</span> : null}
            </span>
            {result.assessed_at ? (
              <span className="text-muted">
                {d.result.assessedAt}: {date(result.assessed_at, true)}
              </span>
            ) : null}
          </div>
          <p className="text-xs text-muted">{d.risk.coverageHint}</p>
        </div>
        <div className="border-t border-line bg-surface-2/50 px-5 py-3 text-sm text-muted sm:px-7">{d.risk.notGuarantee}</div>
      </Panel>

      {excerpt ? (
        <Panel className="px-5 py-4">
          <p className="text-sm text-muted">{d.history.input}</p>
          <p className="mt-1 break-words font-mono text-sm text-fg">{excerpt}</p>
        </Panel>
      ) : null}

      {result.explanation ? (
        <Panel className="px-5 py-5">
          <h2 className="font-semibold text-fg">{d.result.summary}</h2>
          <p className="mt-2 whitespace-pre-line leading-relaxed text-fg">{result.explanation}</p>
          <p className="mt-2 text-xs text-muted">{explSource}</p>
        </Panel>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-5">
          <Panel>
            <h2 className="border-b border-line px-5 py-4 font-semibold text-fg">{d.result.found}</h2>
            {risks.length ? (
              <ul className="divide-y divide-line">
                {risks.map((i) => (
                  <IndicatorRow key={i.code} ind={i} />
                ))}
              </ul>
            ) : (
              <p className="px-5 py-5 text-sm text-muted">{d.result.nothingFound}</p>
            )}
          </Panel>

          {mitig.length ? (
            <Panel>
              <h2 className="border-b border-line px-5 py-4 font-semibold text-fg">{d.result.reassuring}</h2>
              <ul className="divide-y divide-line">
                {mitig.map((i) => (
                  <IndicatorRow key={i.code} ind={i} />
                ))}
              </ul>
            </Panel>
          ) : null}

          {payloads.length ? (
            <Panel className="px-5 py-4">
              <h2 className="font-semibold text-fg">{d.result.qrPayload}</h2>
              <ul className="mt-2 space-y-2">
                {payloads.map((p, i) => (
                  <li key={i} className="rounded-lg border border-line bg-surface-2 px-3 py-2">
                    <span className="mr-2 text-xs text-muted">{p.type}</span>
                    <span className="break-all font-mono text-sm text-fg">{p.payload}</span>
                  </li>
                ))}
              </ul>
            </Panel>
          ) : null}

          {ocr ? (
            <Panel className="px-5 py-4">
              <h2 className="font-semibold text-fg">{d.result.ocrText}</h2>
              <p className="mt-2 whitespace-pre-line break-words text-sm text-muted">{ocr}</p>
            </Panel>
          ) : null}

          {links.length ? (
            <Panel>
              <h2 className="border-b border-line px-5 py-4 font-semibold text-fg">{d.result.links}</h2>
              <ul className="divide-y divide-line">
                {links.map((l, i) => (
                  <li key={i} className="flex items-center justify-between gap-3 px-5 py-3">
                    <span className="min-w-0 break-all font-mono text-sm text-fg">{l.url}</span>
                    <RiskBadge category={l.risk_category} score={l.risk_score} />
                  </li>
                ))}
              </ul>
            </Panel>
          ) : null}
        </div>

        <div className="space-y-5">
          {result.recommendations?.length ? (
            <Panel className="px-5 py-4">
              <h2 className="font-semibold text-fg">{d.result.todo}</h2>
              <ul className="mt-3 space-y-2.5">
                {result.recommendations.map((r) => (
                  <li key={r.key} className="flex gap-2.5 text-sm text-fg">
                    <span className="mt-2 size-1.5 shrink-0 rounded-full bg-accent" aria-hidden />
                    <span>{r.text}</span>
                  </li>
                ))}
              </ul>
            </Panel>
          ) : null}

          {result.limitations?.length ? (
            <Panel className="px-5 py-4">
              <h2 className="font-semibold text-fg">{d.result.limitations}</h2>
              <ul className="mt-3 space-y-2">
                {result.limitations.map((l) => (
                  <li key={l.key} className="flex gap-2.5 text-sm text-muted">
                    <CircleDashed className="mt-0.5 size-4 shrink-0" aria-hidden />
                    <span>{l.text}</span>
                  </li>
                ))}
              </ul>
            </Panel>
          ) : null}

          {result.data_sources?.length ? (
            <Panel className="px-5 py-4">
              <h2 className="font-semibold text-fg">{d.result.checks}</h2>
              <ul className="mt-3 space-y-1.5 text-sm">
                {result.data_sources.map((s, i) => (
                  <li key={`${s.name}-${i}`} className="flex items-center justify-between gap-3">
                    <span className="text-fg">{s.name.replace(/_/g, " ")}</span>
                    <span className={cx("text-xs", s.status === "ok" ? "text-ok" : "text-muted")}>{ds[s.status] ?? s.status}</span>
                  </li>
                ))}
              </ul>
              {result.engine_version ? (
                <p className="mt-3 text-xs text-muted">
                  {t(d.result.versions, { e: result.engine_version, m: result.model_version ?? "—" })}
                </p>
              ) : null}
            </Panel>
          ) : null}
        </div>
      </div>

      {err ? <ErrorBox error={err} /> : null}

      {stored && scanId ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" onClick={makePdf} loading={pdfBusy} disabled={!pdfAllowed} title={pdfAllowed ? undefined : d.result.pdfLocked}>
            <FileDown className="size-4" aria-hidden />
            {pdfBusy ? d.result.pdfPreparing : d.result.pdf}
          </Button>
          <Link
            href={href(`/app/assistant?scan=${scanId}`)}
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-line bg-surface-2 px-4 text-sm font-medium text-fg hover:border-line-strong"
          >
            <MessageCircleQuestion className="size-4" aria-hidden />
            {d.result.ask}
          </Link>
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
