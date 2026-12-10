"use client";

import { useEffect, useRef, useState } from "react";
import type { CountRow, CountTable, Results, Section } from "@/lib/types";
import { withCountChips } from "@/lib/text";

export function Card({
  title,
  sub,
  className = "",
  children,
}: {
  title: React.ReactNode;
  sub?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white p-5 shadow-card ${className}`}>
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        {sub && <span className="text-xs text-slate-500">{sub}</span>}
      </div>
      {children}
    </section>
  );
}

export function WeakTag() {
  return <span className="ml-1 rounded bg-slate-100 px-1 py-px text-[10px] font-medium uppercase tracking-wide text-slate-500">weak</span>;
}

/** Horizontal bars, one hue. "unknown" = grey + italic; weak (< 5 rows) = lighter + the word "weak". */
export function Bars({
  rows,
  max = 8,
  hideZero = true,
  descriptions,
  compact = false,
}: {
  rows: CountRow[];
  max?: number;
  hideZero?: boolean;
  descriptions?: Record<string, string>;
  compact?: boolean; // short labels (sizes): a narrower label column leaves room for the bar
}) {
  const [all, setAll] = useState(false);
  const shown = rows.filter((r) => !(hideZero && r.count === 0));
  const visible = all ? shown : shown.slice(0, max);
  const top = Math.max(...shown.map((r) => r.count), 1);
  return (
    <div>
      <ul className="space-y-0.5">
        {visible.map((r) => {
          const unknown = r.value === "unknown";
          const w = Math.max((r.count / top) * 100, r.count ? 1.5 : 0);
          const fill = unknown ? "bg-slate-300" : r.weak ? "bg-accent-200" : "bg-accent-500";
          const ex = (r.examples ?? []).map((e) => e.customer).join(", ");
          const desc = descriptions?.[r.value];
          return (
            <li
              key={r.value}
              className={`grid items-center gap-3 rounded-md px-1 py-1 hover:bg-slate-50 ${
                compact ? "grid-cols-[7.5rem_1fr]" : "grid-cols-[minmax(0,10rem)_1fr] sm:grid-cols-[minmax(0,13rem)_1fr]"
              }`}
              title={`${r.value}: ${r.label}${desc ? ` · ${desc}` : ""}${ex ? ` · e.g. ${ex}` : ""}`}
            >
              <div className={`text-sm leading-snug ${unknown ? "italic text-slate-500" : "text-slate-700"}`}>
                {unknown ? "not stated" : r.value}
              </div>
              <div className="flex items-center gap-2">
                <div className="h-2.5 flex-1" aria-hidden>
                  <div className={`h-2.5 rounded-r ${fill}`} style={{ width: `${w}%` }} />
                </div>
                <div className="w-[7.5rem] shrink-0 text-right text-xs tabular-nums text-slate-600 sm:w-32">
                  {r.label}
                  {r.weak && !unknown && <WeakTag />}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
      {shown.length > max && (
        <button
          type="button"
          onClick={() => setAll((a) => !a)}
          aria-expanded={all}
          className="mt-2 rounded text-xs font-medium text-accent-600 hover:underline"
        >
          {all ? "Show fewer" : `Show all ${shown.length}`}
        </button>
      )}
    </div>
  );
}

export function TableBars({ table, max, note, descriptions }: { table: CountTable; max?: number; note?: string; descriptions?: Record<string, string> }) {
  return (
    <>
      <Bars rows={table.rows} max={max} descriptions={descriptions} />
      {note && <p className="mt-3 text-xs text-slate-500">{note}</p>}
    </>
  );
}

export const WEAK_NOTE = "Lighter bars marked “weak” = fewer than 5 case studies. Grey = the page didn’t say.";

/** Item 3: facts and suggestions are never mixed. */
export function SectionText({ section }: { section?: Section }) {
  if (!section || (!section.shows && !section.means)) return null;
  return (
    <div className="mt-5 space-y-3 border-t border-slate-100 pt-4">
      {section.shows && (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">What the data shows</h4>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{withCountChips(section.shows)}</p>
        </div>
      )}
      {section.means && (
        <div className="rounded-lg border border-accent-100 bg-accent-50/70 px-4 py-3">
          <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-accent-700">
            <svg className="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
              <path d="M10 2a6 6 0 0 0-3.5 10.9V15a1 1 0 0 0 1 1h5a1 1 0 0 0 1-1v-2.1A6 6 0 0 0 10 2Zm-2 16a1 1 0 0 1 1-1h2a1 1 0 1 1 0 2H9a1 1 0 0 1-1-1Z" />
            </svg>
            What this means for you
          </h4>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-700">{section.means}</p>
        </div>
      )}
    </div>
  );
}

export function StatCard({ label, value, sub }: { label: React.ReactNode; value: React.ReactNode; sub: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card sm:p-5">
      <div className="text-xs font-medium text-slate-500">{label}</div>
      <div className="mt-2 text-lg font-semibold leading-tight tracking-tight text-slate-900 sm:text-2xl">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{sub}</div>
    </div>
  );
}

export function DownloadMenu({ downloads, canPrint = false }: { downloads: Results["downloads"]; canPrint?: boolean }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  const printItem = canPrint && !downloads.some((d) => d.file === "report.pdf");
  if (!downloads.length && !printItem) return null;
  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="flex h-10 items-center gap-2 rounded-lg bg-accent-600 px-4 text-sm font-medium text-white shadow-sm hover:bg-accent-700"
      >
        <svg className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
          <path d="M10 3a1 1 0 0 1 1 1v7.6l2.3-2.3a1 1 0 1 1 1.4 1.4l-4 4a1 1 0 0 1-1.4 0l-4-4a1 1 0 1 1 1.4-1.4L9 11.6V4a1 1 0 0 1 1-1ZM4 15a1 1 0 0 1 1 1v1h10v-1a1 1 0 1 1 2 0v2a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-2a1 1 0 0 1 1-1Z" />
        </svg>
        Download
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-40 mt-2 w-60 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg">
          {printItem && (
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setOpen(false);
                setTimeout(() => window.print(), 50);
              }}
              className="block w-full rounded-lg px-3 py-2 text-left hover:bg-slate-50 focus:bg-slate-50"
            >
              <div className="text-sm font-medium text-slate-800">PDF report</div>
              <div className="text-xs text-slate-500">Print this page, or choose &ldquo;Save as PDF&rdquo;</div>
            </button>
          )}
          {downloads.map((d) => (
            <a
              key={d.file}
              role="menuitem"
              href={d.url}
              download={d.file}
              onClick={() => setOpen(false)}
              className="block rounded-lg px-3 py-2 hover:bg-slate-50 focus:bg-slate-50"
            >
              <div className="text-sm font-medium text-slate-800">{d.label}</div>
              <div className="text-xs text-slate-500">{d.desc}</div>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
