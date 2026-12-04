"use client";

import { useId, useRef, useState, useSyncExternalStore } from "react";
import { Volume2, VolumeX } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { calm } from "./motion";
import { cx } from "./ui";
import "./mood.css";

/* The theme switch: day and night on one track. A knob is thrown between them and the page is repainted with it. */

export const MOODS = ["light", "dark"] as const;
export type Mood = (typeof MOODS)[number];

function subscribe(onChange: () => void) {
  const mo = new MutationObserver(onChange);
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => mo.disconnect();
}

/** The theme on <html>. null until the page has loaded. */
export function useMood(): Mood | null {
  return useSyncExternalStore(
    subscribe,
    () => (MOODS.find((m) => m === document.documentElement.dataset.theme) ?? "light") as Mood,
    () => null,
  );
}

let swap: ReturnType<typeof setTimeout> | undefined;

function setMood(next: Mood) {
  const root = document.documentElement;
  if (!calm()) {
    // While this class is on, the colour tokens themselves are animated (see mood.css).
    root.classList.add("mood-swap");
    void root.offsetWidth;
    clearTimeout(swap);
    swap = setTimeout(() => root.classList.remove("mood-swap"), 750);
  }
  root.dataset.theme = next;
  try {
    localStorage.setItem("ss_theme", next);
  } catch {
    /* private mode */
  }
}

/* ------------------------------------------------------------------ sound */

const SOUND_EVENT = "ss-sound";

function soundOn(): boolean {
  try {
    return localStorage.getItem("ss_sound") !== "off";
  } catch {
    return true;
  }
}

function subscribeSound(onChange: () => void) {
  window.addEventListener(SOUND_EVENT, onChange);
  return () => window.removeEventListener(SOUND_EVENT, onChange);
}

// Two soft notes: rising for day, falling for night.
const NOTES: Record<Mood, [number, number]> = { light: [659.3, 987.8], dark: [587.3, 392] };
let audio: AudioContext | undefined;

function chime(mood: Mood) {
  if (!soundOn()) return;
  try {
    audio ??= new AudioContext();
    void audio.resume();
    const t0 = audio.currentTime + 0.02;
    NOTES[mood].forEach((hz, i) => {
      const osc = audio!.createOscillator();
      const vol = audio!.createGain();
      const t = t0 + i * 0.16;
      osc.type = "sine";
      osc.frequency.value = hz;
      vol.gain.setValueAtTime(0.0001, t);
      vol.gain.exponentialRampToValueAtTime(0.05, t + 0.015);
      vol.gain.exponentialRampToValueAtTime(0.0001, t + 0.38);
      osc.connect(vol).connect(audio!.destination);
      osc.start(t);
      osc.stop(t + 0.4);
    });
  } catch {
    /* no audio device */
  }
}

/* The cue at the end of a wait: a check or an assistant reply that took a moment.
   Bright and rising for a calm result, two low notes for a risky one, one dull note for an error. */
const CUES = {
  ok: { wave: "sine", notes: [784, 988, 1319], gap: 0.09, vol: 0.06 },
  warn: { wave: "triangle", notes: [523.3, 392], gap: 0.2, vol: 0.09 },
  error: { wave: "triangle", notes: [233.1], gap: 0, vol: 0.08 },
} as const;
export type Cue = keyof typeof CUES;

function play(cue: Cue) {
  try {
    audio ??= new AudioContext();
    void audio.resume();
    const { wave, notes, gap, vol: peak } = CUES[cue];
    const t0 = audio.currentTime + 0.02;
    notes.forEach((hz, i) => {
      const osc = audio!.createOscillator();
      const vol = audio!.createGain();
      const t = t0 + i * gap;
      osc.type = wave;
      osc.frequency.value = hz;
      vol.gain.setValueAtTime(0.0001, t);
      vol.gain.exponentialRampToValueAtTime(peak, t + 0.02);
      vol.gain.exponentialRampToValueAtTime(0.0001, t + 0.5);
      osc.connect(vol).connect(audio!.destination);
      osc.start(t);
      osc.stop(t + 0.55);
    });
  } catch {
    /* no audio device */
  }
}

/** Call when a wait ends. Silent for instant answers, unless the tab is in the background. */
export function doneCue(cue: Cue, startedAt: number) {
  if (!soundOn()) return;
  if (performance.now() - startedAt < 700 && !document.hidden) return;
  play(cue);
}

/** Which cue a finished check gets. */
export function cueFor(risk: string): Cue {
  return risk === "low" || risk === "moderate" ? "ok" : "warn";
}

export function SoundToggle({ className }: { className?: string }) {
  const { d } = useI18n();
  const on = useSyncExternalStore(subscribeSound, soundOn, () => true);
  const label = on ? d.common.soundOn : d.common.soundOff;
  return (
    <button
      type="button"
      className={cx("inline-flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-full text-muted transition-colors hover:bg-surface-2 hover:text-fg", className)}
      onClick={() => {
        try {
          localStorage.setItem("ss_sound", on ? "off" : "on");
        } catch {
          /* private mode */
        }
        window.dispatchEvent(new Event(SOUND_EVENT));
        if (!on) play("ok"); // a sample of what will be heard
      }}
      aria-label={label}
      title={label}
    >
      <span key={String(on)} className="mood-pop">
        {on ? <Volume2 className="size-5" aria-hidden /> : <VolumeX className="size-5" aria-hidden />}
      </span>
    </button>
  );
}

/* ------------------------------------------------------------------ drawings */

const RAYS = [0, 1, 2, 3, 4, 5, 6, 7];

/** Outline icons on the track. */
function Stop({ mood }: { mood: Mood }) {
  return (
    <svg viewBox="0 0 24 24" className="mood-line" aria-hidden>
      {mood === "light" ? (
        <>
          <circle cx="12" cy="12" r="4.2" />
          {RAYS.map((k) => (
            <path key={k} d="M12 1.8v2.8" transform={`rotate(${k * 45} 12 12)`} />
          ))}
        </>
      ) : (
        <path d="M20.5 14.2A8.8 8.8 0 1 1 9.8 3.5a7 7 0 0 0 10.7 10.7Z" />
      )}
    </svg>
  );
}

/** The painted drawing inside the knob. Both are there, one is shown. */
function Scene() {
  const id = useId();
  return (
    <svg viewBox="0 0 40 40" className="mood-scene" aria-hidden>
      <defs>
        <radialGradient id={`${id}s`} cx="0.35" cy="0.3" r="0.8">
          <stop stopColor="#ffdfa3" />
          <stop offset="1" stopColor="#e99d5c" />
        </radialGradient>
        <linearGradient id={`${id}m`} x2="0.3" y2="1">
          <stop stopColor="#ffffff" />
          <stop offset="1" stopColor="#b497f0" />
        </linearGradient>
      </defs>
      <g className="mood-art" data-art="light">
        <g className="mood-rays">
          {RAYS.map((k) => (
            <g key={k} transform={`rotate(${k * 45} 20 20)`}>
              <path className="mood-ray" style={{ "--k": k } as React.CSSProperties} d="M20 8.6v3.2" />
            </g>
          ))}
        </g>
        <circle className="mood-sun" cx="20" cy="20" r="5.4" fill={`url(#${id}s)`} />
      </g>
      <g className="mood-art" data-art="dark">
        <path className="mood-moon" d="M17.6 13.6a7.4 7.4 0 1 0 9.6 9.6 7 7 0 0 1-9.6-9.6Z" fill={`url(#${id}m)`} />
        <path className="mood-star" style={{ "--k": 0 } as React.CSSProperties} d="M27.6 9.2q.4 2 2.2 2.4-1.8.4-2.2 2.4-.4-2-2.2-2.4 1.8-.4 2.2-2.4Z" />
        <circle className="mood-star" style={{ "--k": 1 } as React.CSSProperties} cx="30.4" cy="17.4" r="0.75" />
        <circle className="mood-star" style={{ "--k": 2 } as React.CSSProperties} cx="24.2" cy="16.4" r="0.5" />
        <circle className="mood-star" style={{ "--k": 3 } as React.CSSProperties} cx="29.8" cy="24.4" r="0.6" />
      </g>
    </svg>
  );
}

/* ------------------------------------------------------------------ switch */

export function MoodToggle({ className }: { className?: string }) {
  const { d } = useI18n();
  const mood = useMood();
  const knob = useRef<HTMLSpanElement>(null);
  const stops = useRef<(HTMLButtonElement | null)[]>([]);
  // Drawings assemble themselves after a change, not on every page load.
  const [live, setLive] = useState(false);
  const names: Record<Mood, string> = { light: d.common.light, dark: d.common.dark };

  function pick(next: Mood) {
    if (next === mood) return;
    setLive(true);
    setMood(next);
    chime(next);
    if (!calm()) {
      knob.current?.animate(
        { scale: ["1 1", "1.06 0.93", "1.24 0.76", "0.97 1.05", "1.01 0.99", "1 1"], offset: [0, 0.15, 0.45, 0.75, 0.9, 1] },
        { duration: 640, easing: "ease-in-out" },
      );
    }
  }

  function onKeyDown(e: React.KeyboardEvent) {
    const i = MOODS.indexOf(mood ?? "light");
    const to = ({ ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: MOODS.length - 1 } as Record<string, number>)[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const next = (to + MOODS.length) % MOODS.length;
    pick(MOODS[next]);
    stops.current[next]?.focus();
  }

  return (
    <div className={cx("mood", className)} role="radiogroup" aria-label={d.common.theme} data-mood={mood ?? undefined} data-live={live || undefined} onKeyDown={onKeyDown}>
      {MOODS.map((m) => (
        <span key={m} className="mood-sky" data-sky={m} aria-hidden />
      ))}
      <span className="mood-slide" aria-hidden>
        <span className="mood-knob" ref={knob}>
          <Scene />
        </span>
      </span>
      {MOODS.map((m, i) => (
        <button
          key={m}
          type="button"
          role="radio"
          ref={(el) => {
            stops.current[i] = el;
          }}
          className="mood-stop"
          aria-checked={mood === m}
          tabIndex={(mood ?? "light") === m ? 0 : -1}
          aria-label={names[m]}
          title={names[m]}
          onClick={() => pick(m)}
        >
          <Stop mood={m} />
        </button>
      ))}
    </div>
  );
}
