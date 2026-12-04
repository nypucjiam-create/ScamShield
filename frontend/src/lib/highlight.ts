import type { Indicator } from "./api";

/** Finds the fragments of a checked text that the risk indicators point at. Pure: no DOM, no React. */

export type Tone = "danger" | "caution";
export type Segment = { text: string; mark?: { n: number; index: number; tone: Tone } };
/** `numbers` maps an indicator's index in the list passed in to the number printed beside its mark. */
export type Annotation = { segments: Segment[]; numbers: Map<number, number> };
export type Fragment = { value: string; hostOnly: boolean; minLen: number };

const MIN_LEN = 3;
const DANGER_FROM = 15;
// Placeholders the engine puts in place of masked values; they never occur in the user's text.
const PLACEHOLDER = /urltoken|phonetoken|numtoken/;

/** Same-length folding: every character maps to exactly one character, so offsets stay valid. */
function fold(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; i++) {
    const low = s[i].toLowerCase();
    const c = low.length === 1 ? low : s[i];
    out += c === "ё" ? "е" : c;
  }
  return out;
}

export function evidenceFragments(ind: Indicator): Fragment[] {
  const ev = ind.evidence;
  if (!ev || typeof ev !== "object" || Array.isArray(ev)) return [];
  const e = ev as Record<string, unknown>;
  const out: Fragment[] = [];
  const add = (v: unknown, hostOnly: boolean, prefix = "", minLen = MIN_LEN) => {
    if (typeof v !== "string") return;
    const value = fold(v.trim());
    if (!value || PLACEHOLDER.test(value)) return;
    const full = prefix && !value.startsWith(prefix) ? prefix + value : value;
    if (full.length >= minLen) out.push({ value: full, hostOnly, minLen });
  };
  add(e.match, false);
  const kw = e.keywords;
  for (const k of Array.isArray(kw) ? kw : typeof kw === "string" ? kw.split(/,\s*/) : []) add(k, false);
  add(e.label, true);
  add(e.tld, true, ".", 2);
  add(e.host, true);
  return out;
}

/** Spans of `text` that are host names, in URLs or written bare. */
function hostSpans(text: string): [number, number][] {
  const spans: [number, number][] = [];
  const re = /(?:[a-z][a-z0-9+.-]*:\/\/(?:[^\s/@]*@)?)?([\p{L}\p{N}-]+(?:\.[\p{L}\p{N}-]+)+)/giu;
  for (let m = re.exec(text); m; m = re.exec(text)) {
    const end = m.index + m[0].length;
    spans.push([end - m[1].length, end]);
  }
  return spans;
}

const isWord = (c: string | undefined) => !!c && /[\p{L}\p{N}]/u.test(c);

function locate(hay: string, f: Fragment, hosts: [number, number][]): [number, number] | null {
  for (let i = hay.indexOf(f.value); i !== -1; i = hay.indexOf(f.value, i + 1)) {
    const end = i + f.value.length;
    if (f.hostOnly) {
      const host = hosts.find(([a, b]) => i >= a && end <= b);
      if (!host) continue;
      // A TLD counts only as the end of the host name.
      if (f.value.startsWith(".") && end !== host[1]) continue;
      return [i, end];
    }
    if (f.value.length < 5 && (isWord(hay[i - 1]) || isWord(hay[end]))) continue;
    // Rules match word stems: widen to whole words, so a mark never cuts one in half.
    let a = i;
    let b = end;
    if (isWord(hay[a])) while (isWord(hay[a - 1])) a--;
    if (isWord(hay[b - 1])) while (isWord(hay[b])) b++;
    return [a, b];
  }
  return null;
}

export function annotate(text: string, indicators: Indicator[]): Annotation {
  const hay = fold(text);
  const hosts = hostSpans(text);
  const taken: { from: number; to: number; index: number; tone: Tone }[] = [];
  const order = indicators
    .map((ind, index) => ({ ind, index, w: ind.contribution ?? 0 }))
    .filter((x) => x.ind.kind === "risk")
    .sort((a, b) => b.w - a.w || a.index - b.index);

  for (const { ind, index, w } of order) {
    for (const f of evidenceFragments(ind)) {
      const span = locate(hay, f, hosts);
      // A heavier indicator already owns this spot: try this one's next fragment.
      if (!span || taken.some((t) => span[0] < t.to && span[1] > t.from)) continue;
      taken.push({ from: span[0], to: span[1], index, tone: w >= DANGER_FROM ? "danger" : "caution" });
      break;
    }
  }

  taken.sort((a, b) => a.from - b.from);
  const segments: Segment[] = [];
  const numbers = new Map<number, number>();
  let pos = 0;
  taken.forEach((t, i) => {
    if (t.from > pos) segments.push({ text: text.slice(pos, t.from) });
    segments.push({ text: text.slice(t.from, t.to), mark: { n: i + 1, index: t.index, tone: t.tone } });
    numbers.set(t.index, i + 1);
    pos = t.to;
  });
  if (pos < text.length) segments.push({ text: text.slice(pos) });
  return { segments, numbers };
}
