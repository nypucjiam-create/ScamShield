"use client";

import { useEffect, useLayoutEffect, useRef } from "react";

export const EASE_OUT = "cubic-bezier(0.2, 0.8, 0.2, 1)";

export function calm(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Put the pill of a menu behind its current item. It jumps on the first call and glides after that. */
function place(box: HTMLElement | null) {
  const pill = box?.querySelector<HTMLElement>(".ss-glide");
  if (!box || !pill) return;
  const on = box.querySelector<HTMLElement>("[data-on]");
  if (!on || !on.offsetHeight) {
    delete pill.dataset.ready;
    return;
  }
  // While an item plays in, it is a containing block of its own: add up every step to the menu.
  let x = 0;
  let y = 0;
  for (let el: HTMLElement | null = on; el && el !== box; el = el.offsetParent as HTMLElement | null) {
    x += el.offsetLeft;
    y += el.offsetTop;
  }
  const moved = pill.dataset.ready && pill.dataset.at !== `${x},${y}`;
  const [px, py] = (pill.dataset.at ?? "0,0").split(",").map(Number);
  pill.style.translate = `${x}px ${y}px`;
  pill.style.width = `${on.offsetWidth}px`;
  pill.style.height = `${on.offsetHeight}px`;
  pill.dataset.at = `${x},${y}`;
  if (!pill.dataset.ready) {
    // Commit the first position before transitions are switched on.
    void pill.offsetWidth;
    pill.dataset.ready = "1";
  } else if (moved && !calm()) {
    const down = Math.abs(y - py) >= Math.abs(x - px);
    const mid = down ? "0.96 1.28" : "1.18 0.9";
    const end = down ? "1.015 0.95" : "0.98 1.03";
    pill.animate({ scale: ["1 1", mid, end, "1 1"], offset: [0, 0.35, 0.75, 1] }, { duration: 460, easing: "ease-out" });
  }
}

/** One highlight that slides between the items of a menu. The current item carries data-on; a .ss-glide is the highlight. */
export function useGlide<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  useLayoutEffect(() => place(ref.current));
  useEffect(() => {
    const box = ref.current;
    if (!box) return;
    const ro = new ResizeObserver(() => place(box));
    ro.observe(box);
    for (const el of box.children) if (!el.classList.contains("ss-glide")) ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return ref;
}

/**
 * Plays the page in when `path` changes: from below when the new section is further down the menu, from above when
 * it is higher, from the side inside one section. Nothing stays transformed afterwards.
 */
export function usePageEnter<T extends HTMLElement>(path: string, index = 0, first = true) {
  const ref = useRef<T>(null);
  const last = useRef<{ path: string; index: number } | null>(null);
  useLayoutEffect(() => {
    const was = last.current;
    last.current = { path, index };
    const box = ref.current;
    if (!box || was?.path === path || (!was && !first) || calm()) return;
    const step = !was || index > was.index ? 1 : index < was.index ? -1 : 0;
    const from = step ? `0 ${step * 28}px` : `${path.length >= (was?.path.length ?? 0) ? 28 : -28}px 0`;
    const parts = box.children.length === 1 && box.children[0].children.length > 1 ? box.children[0].children : box.children;
    [...parts].slice(0, 8).forEach((el, i) =>
      el.animate(
        [
          { opacity: 0, translate: from, filter: "blur(6px)" },
          { opacity: 1, translate: "0 0", filter: "blur(0)" },
        ],
        { duration: 480, delay: i * 55, easing: EASE_OUT, fill: "backwards" },
      ),
    );
  }, [path, index, first]);
  // Most pages show a spinner first: what replaces it comes in the same way.
  useEffect(() => {
    const box = ref.current;
    if (!box || !first || calm()) return;
    const mo = new MutationObserver((list) => {
      let i = 0;
      for (const m of list)
        for (const el of m.addedNodes)
          if (el instanceof HTMLElement && i < 8) el.animate([{ opacity: 0, translate: "0 18px" }, { opacity: 1, translate: "0 0" }], { duration: 460, delay: i++ * 55, easing: EASE_OUT, fill: "backwards" });
    });
    mo.observe(box, { childList: true });
    const stop = setTimeout(() => mo.disconnect(), 4000);
    return () => {
      clearTimeout(stop);
      mo.disconnect();
    };
  }, [path, first]);
  return ref;
}
