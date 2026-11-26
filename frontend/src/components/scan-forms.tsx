"use client";

import { useRef, useState } from "react";
import { ImageUp, Lock, X } from "lucide-react";
import { api, ApiError, type ScanResponse, type ScanType } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { canUse, useSession } from "@/lib/session";
import { Button, cx, ErrorBox, Field, Input, LinkButton, Notice, Segmented, Select, Textarea } from "./ui";
import { VerdictScale } from "./verdict";

const MAX_IMAGE = 5 * 1024 * 1024;
const MAX_EML = 2 * 1024 * 1024;

function FileDrop({
  accept,
  file,
  onFile,
  label,
  hint,
  maxBytes,
}: {
  accept: string;
  file: File | null;
  onFile: (f: File | null) => void;
  label: string;
  hint?: string;
  maxBytes: number;
}) {
  const { d, t } = useI18n();
  const ref = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [tooBig, setTooBig] = useState(false);
  const pick = (f: File | undefined | null) => {
    if (!f) return;
    if (f.size > maxBytes) {
      setTooBig(true);
      return;
    }
    setTooBig(false);
    onFile(f);
  };
  return (
    <Field label={label} hint={hint} error={tooBig ? d.errors.file_too_large : null}>
      {file ? (
        <div className="flex items-center justify-between gap-3 rounded-lg border border-line bg-surface-2 px-3 py-2.5 text-sm">
          <span className="truncate text-fg">{t(d.scan.chosen, { f: file.name })}</span>
          <button
            type="button"
            className="rounded p-1 text-muted hover:text-fg"
            onClick={() => {
              onFile(null);
              if (ref.current) ref.current.value = "";
            }}
            aria-label={d.scan.removeFile}
          >
            <X className="size-4" />
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => ref.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            pick(e.dataTransfer.files?.[0]);
          }}
          className={cx(
            "flex w-full flex-col items-center justify-center gap-2 rounded-xl border border-dashed px-4 py-8 text-sm transition",
            over ? "border-accent bg-accent-soft text-fg" : "border-line-strong bg-surface text-muted hover:border-accent",
          )}
        >
          <ImageUp className="size-6" aria-hidden />
          {d.scan.dropHint}
        </button>
      )}
      <input ref={ref} type="file" accept={accept} className="sr-only" tabIndex={-1} onChange={(e) => pick(e.target.files?.[0])} />
    </Field>
  );
}

export function LockedModule() {
  const { d, href } = useI18n();
  return (
    <div className="flex flex-col items-start gap-3 rounded-2xl border border-line bg-surface px-6 py-8 shadow-panel">
      <div className="rounded-xl bg-accent-soft p-2.5 text-accent">
        <Lock className="size-5" aria-hidden />
      </div>
      <div>
        <p className="font-semibold text-fg">{d.scan.lockedTitle}</p>
        <p className="mt-1 max-w-lg text-sm text-muted">{d.scan.lockedText}</p>
      </div>
      <LinkButton href={href("/app/billing")}>{d.common.upgrade}</LinkButton>
    </div>
  );
}

/** Authenticated scanner form for one module. Calls onResult with the API response. */
export function ScanForm({ type, onResult }: { type: ScanType; onResult: (r: ScanResponse) => void }) {
  const { d, t, locale } = useI18n();
  const { me, refresh } = useSession();
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [category, setCategory] = useState("marketplace");
  const [price, setPrice] = useState("");
  const [market, setMarket] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);

  if (!canUse(me, type)) return <LockedModule />;

  const limit = me?.plan.entitlements.daily_scan_limit;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    const hasText = text.trim().length > 0;
    if ((type === "url" || type === "website" || type === "message") && !hasText) return setErr(new ApiError(422, { code: "empty_input" }));
    if (type === "qr" && !file) return setErr(new ApiError(422, { code: "empty_input" }));
    if ((type === "email" || type === "ad") && !hasText && !file) return setErr(new ApiError(422, { code: "empty_input" }));
    setBusy(true);
    try {
      let res: ScanResponse;
      if (type === "url" || type === "website") {
        res = await api<ScanResponse>(`/scans/${type}`, { method: "POST", body: { url: text.trim(), locale } });
      } else if (type === "message") {
        res = await api<ScanResponse>("/scans/message", { method: "POST", body: { text, locale } });
      } else {
        const fd = new FormData();
        fd.set("locale", locale);
        if (type === "qr" && file) fd.set("file", file);
        if (type === "email") {
          if (hasText) fd.set("raw", text);
          if (file) fd.set("file", file);
        }
        if (type === "ad") {
          if (hasText) fd.set("text", text);
          fd.set("category", category);
          if (price) fd.set("price", price);
          if (market) fd.set("market_price", market);
          if (file) fd.set("file", file);
        }
        res = await api<ScanResponse>(`/scans/${type}`, { method: "POST", form: fd });
      }
      onResult(res);
      void refresh();
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  const id = `scan-${type}`;
  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      {type === "url" ? (
        <Field label={d.scan.urlLabel} htmlFor={id}>
          <Input id={id} type="url" inputMode="url" autoComplete="off" spellCheck={false} placeholder={d.scan.urlPlaceholder} value={text} onChange={(e) => setText(e.target.value)} maxLength={2048} />
        </Field>
      ) : null}
      {type === "website" ? (
        <Field label={d.scan.websiteLabel} htmlFor={id} hint={d.scan.websiteNote}>
          <Input id={id} type="url" inputMode="url" autoComplete="off" spellCheck={false} placeholder={d.scan.urlPlaceholder} value={text} onChange={(e) => setText(e.target.value)} maxLength={2048} />
        </Field>
      ) : null}
      {type === "message" ? (
        <Field label={d.scan.messageLabel} htmlFor={id}>
          <Textarea id={id} placeholder={d.scan.messagePlaceholder} value={text} onChange={(e) => setText(e.target.value)} maxLength={5000} />
        </Field>
      ) : null}
      {type === "qr" ? <FileDrop accept="image/png,image/jpeg,image/webp" file={file} onFile={setFile} label={d.scan.qrLabel} hint={d.scan.qrHint} maxBytes={MAX_IMAGE} /> : null}
      {type === "email" ? (
        <>
          <Field label={d.scan.emailRaw} htmlFor={id}>
            <Textarea id={id} className="min-h-48 font-mono text-xs" placeholder={d.scan.emailPlaceholder} value={text} onChange={(e) => setText(e.target.value)} maxLength={200000} />
          </Field>
          <FileDrop accept=".eml,message/rfc822" file={file} onFile={setFile} label={d.scan.emailFile} maxBytes={MAX_EML} />
        </>
      ) : null}
      {type === "ad" ? (
        <>
          <Field label={d.scan.adCategory} htmlFor={`${id}-cat`}>
            <Select id={`${id}-cat`} value={category} onChange={(e) => setCategory(e.target.value)}>
              {Object.entries(d.scan.adCategories).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={d.scan.adText} htmlFor={id} optional>
            <Textarea id={id} placeholder={d.scan.adPlaceholder} value={text} onChange={(e) => setText(e.target.value)} maxLength={5000} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={d.scan.price} htmlFor={`${id}-p`} optional>
              <Input id={`${id}-p`} type="number" min={0} inputMode="numeric" value={price} onChange={(e) => setPrice(e.target.value)} />
            </Field>
            <Field label={d.scan.marketPrice} htmlFor={`${id}-m`} optional>
              <Input id={`${id}-m`} type="number" min={0} inputMode="numeric" value={market} onChange={(e) => setMarket(e.target.value)} />
            </Field>
          </div>
          <FileDrop accept="image/png,image/jpeg,image/webp" file={file} onFile={setFile} label={d.scan.adImage} maxBytes={MAX_IMAGE} />
        </>
      ) : null}

      {err ? <ErrorBox error={err} /> : null}

      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" size="lg" loading={busy}>
          {busy ? d.scan.checking : d.scan.submit}
        </Button>
        {me && typeof limit === "number" ? (
          <span className="text-sm text-muted">{t(d.scan.quota, { used: me.usage_today, limit })}</span>
        ) : null}
      </div>
      <p className="text-xs text-muted">{d.scan.privacy}</p>
    </form>
  );
}

/** Landing-page hero scanner: URL or message, guest-friendly, compact verdict. */
export function GuestScanner({ onResult }: { onResult?: (r: ScanResponse) => void }) {
  const { d, locale } = useI18n();
  const [mode, setMode] = useState<"url" | "message">("url");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [res, setRes] = useState<ScanResponse | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!value.trim()) return setErr(new ApiError(422, { code: "empty_input" }));
    setBusy(true);
    setErr(null);
    try {
      const r =
        mode === "url"
          ? await api<ScanResponse>("/scans/url", { method: "POST", body: { url: value.trim(), locale }, personal: true })
          : await api<ScanResponse>("/scans/message", { method: "POST", body: { text: value, locale }, personal: true });
      setRes(r);
      onResult?.(r);
    } catch (e2) {
      setErr(e2);
    } finally {
      setBusy(false);
    }
  }

  const r = res?.result;
  return (
    <div className="rounded-2xl border border-line bg-surface p-5 shadow-panel sm:p-6">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Segmented
            label={d.scan.title}
            value={mode}
            onChange={(m) => {
              setMode(m);
              setValue("");
              setRes(null);
              setErr(null);
            }}
            options={[
              { value: "url", label: d.landing.tabUrl },
              { value: "message", label: d.landing.tabMessage },
            ]}
          />
          <button
            type="button"
            className="text-sm font-medium text-accent underline-offset-2 hover:underline"
            onClick={() => setValue(mode === "url" ? d.landing.exampleUrl : d.landing.exampleMessage)}
          >
            {d.landing.example}
          </button>
        </div>
        {mode === "url" ? (
          <Input
            aria-label={d.scan.urlLabel}
            type="url"
            inputMode="url"
            spellCheck={false}
            autoComplete="off"
            className="h-12 font-mono text-sm"
            placeholder={d.scan.urlPlaceholder}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            maxLength={2048}
          />
        ) : (
          <Textarea
            aria-label={d.scan.messageLabel}
            className="min-h-28"
            placeholder={d.scan.messagePlaceholder}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            maxLength={5000}
          />
        )}
        <div className="flex flex-wrap items-center gap-4">
          <Button type="submit" size="lg" loading={busy}>
            {busy ? d.scan.checking : d.scan.submit}
          </Button>
          <span className="text-sm text-muted">{d.landing.guestNote}</span>
        </div>
      </form>

      <div className="mt-6 border-t border-line pt-5" aria-live="polite">
        <VerdictScale score={r ? r.risk_score : null} category={r?.risk_category} />
        {err ? (
          <div className="mt-4">
            <ErrorBox error={err} />
          </div>
        ) : null}
        {r ? (
          <div className="mt-4 space-y-3">
            <p className="text-lg font-semibold text-fg">
              <span className="tabular-nums">{r.risk_score}/100</span> · {d.risk.verdicts[r.risk_category]}
            </p>
            {r.indicators.filter((i) => i.kind === "risk").length ? (
              <ul className="space-y-1.5 text-sm text-fg">
                {r.indicators
                  .filter((i) => i.kind === "risk")
                  .slice(0, 4)
                  .map((i) => (
                    <li key={i.code} className="flex gap-2">
                      <span className="mt-2 size-1.5 shrink-0 rounded-full bg-warn" aria-hidden />
                      {i.title}
                    </li>
                  ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{d.result.nothingFound}</p>
            )}
            {r.recommendations?.[0] ? <Notice tone="info">{r.recommendations[0].text}</Notice> : null}
            <p className="text-xs text-muted">{d.risk.notGuarantee}</p>
          </div>
        ) : null}
      </div>
    </div>
  );
}
