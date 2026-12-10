"use client";

import { useId, useRef, useState } from "react";

const WIDTH = 256;
const GAP = 8;

/** A word with a dotted underline and a short explanation on hover, keyboard focus or tap.
 * The box is only in the page while open, at a fixed spot kept inside the screen, so it
 * can never make a phone page wider than the screen. */
export function Tip({ word, children }: { word: React.ReactNode; children: React.ReactNode }) {
  const id = useId();
  const ref = useRef<HTMLSpanElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number; width: number } | null>(null);
  const open = () => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const width = Math.min(WIDTH, window.innerWidth - 2 * GAP);
    const left = Math.min(Math.max(r.left, GAP), window.innerWidth - width - GAP);
    setPos({ top: r.bottom + GAP, left, width });
  };
  const close = () => setPos(null);
  return (
    <span
      ref={ref}
      tabIndex={0}
      aria-describedby={pos ? id : undefined}
      onMouseEnter={open}
      onMouseLeave={close}
      onFocus={open}
      onBlur={close}
      onKeyDown={(e) => e.key === "Escape" && close()}
      className="cursor-help border-b border-dotted border-slate-400"
    >
      {word}
      {pos && (
        <span
          id={id}
          role="tooltip"
          style={{ top: pos.top, left: pos.left, width: pos.width }}
          className="pointer-events-none fixed z-50 rounded-lg bg-slate-900 px-3 py-2 text-left text-xs font-normal leading-relaxed text-white shadow-lg"
        >
          {children}
        </span>
      )}
    </span>
  );
}
