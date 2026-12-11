"use client";

import { useMemo, useState } from "react";
import type { CaseRow, Results, SwitchStory } from "@/lib/types";
import { Markdown } from "@/lib/text";
import { Tip } from "@/components/SiteChrome";
import { Bars, Card, SectionText, WeakTag } from "./parts";

const sec = (d: Results, key: string) => d.sections.find((s) => s.key === key);

/** Item 4: employee bands and the page's own size labels are two separate groups. */
export function SizeCard({ d }: { d: Results }) {
  const s = d.size;
  return (
    <Card
      className="xl:col-span-2"
      title="Company size"
      sub={
        <Tip word={`size known for ${d.size_known.label}`}>
          Most pages don&apos;t say how many employees the customer has. We never guess, so size advice is only strong when at least 60% of
          case studies have a size.
        </Tip>
      }
    >
      <div className="grid gap-6 md:grid-cols-2 md:gap-8">
        <div>
          <h4 className="text-xs font-semibold text-slate-800">Employees</h4>
          <p className="mb-2 text-xs text-slate-500">From a number on the page · {s.bands.known_label}</p>
          <Bars rows={s.bands.rows} max={10} compact />
        </div>
        <div>
          <h4 className="text-xs font-semibold text-slate-800">Size label</h4>
          <p className="mb-2 text-xs text-slate-500">The page&apos;s own tag, no number · {s.labels.known_label}</p>
          <Bars rows={s.labels.rows} max={10} compact />
        </div>
      </div>
      <p className="mt-4 text-xs text-slate-500">
        Each case study counts once: employees when the page gives a number, otherwise its size label. Size not stated:{" "}
        <span className="tabular-nums">{s.unknown_label}</span>.
      </p>
      <SectionText section={sec(d, "sizes")} />
    </Card>
  );
}

/** Item 6: only groups with 1-4 wins are openings; 0 wins = "not seen in this sample". */
export function OpportunitiesCard({ d }: { d: Results }) {
  const g = d.gaps;
  const chips = (xs: { value: string; count: number; label: string }[]) => (
    <ul className="flex flex-wrap gap-2">
      {xs.map((x) => (
        <li key={x.value} className="rounded-full border border-dashed border-slate-300 px-3 py-1 text-xs text-slate-700" title={x.label}>
          {x.value} <span className="tabular-nums text-slate-600">· {x.count}</span>
        </li>
      ))}
    </ul>
  );
  const unseen = [...g.not_seen_industries, ...g.not_seen_regions];
  return (
    <Card title="Opportunities: where competitors rarely win">
      <div className="space-y-4">
        <div>
          <h4 className="mb-2 text-xs font-semibold text-slate-800">Industries with few wins</h4>
          {g.industries.length ? chips(g.industries) : <p className="text-sm text-slate-500">None</p>}
        </div>
        <div>
          <h4 className="mb-2 text-xs font-semibold text-slate-800">Regions with few wins</h4>
          {g.regions.length ? chips(g.regions) : <p className="text-sm text-slate-500">None</p>}
        </div>
      </div>
      <p className="mt-4 text-xs text-slate-500">
        1 to {d.weak_min - 1} wins across all competitors: weak signals, worth a look, not proof.
        {unseen.length > 0 && (
          <>
            {" "}
            <span className="font-medium text-slate-600">Not seen in this sample:</span> {unseen.join(", ")} (no case studies at all, so we
            can&apos;t tell an opening from a gap in the sample).
          </>
        )}
      </p>
      <SectionText section={sec(d, "gaps")} />
    </Card>
  );
}

export function CompetitorsCard({ d }: { d: Results }) {
  const h = d.industry_by_competitor;
  const max = Math.max(...h.counts.flat(), 1);
  const rows = h.rows.map((r, i) => ({ r, c: h.counts[i] })).filter((x) => x.c.some((v) => v > 0));
  const facts: [string, keyof Results["competitor_tops"][string]][] = [
    ["Top industry", "industry"],
    ["Top buyer team", "department"],
    ["Top region", "region"],
    ["Top size", "size"],
  ];
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-3">
        {Object.entries(d.competitor_tops).map(([name, t]) => (
          <Card key={name} title={name} sub={`${t.n} case studies`}>
            <dl className="space-y-2.5 text-sm">
              {facts.map(([label, k]) => {
                const v = t[k] as Results["competitor_tops"][string]["industry"];
                return (
                  <div key={label}>
                    <dt className="text-xs text-slate-500">{label}</dt>
                    <dd className="text-slate-800">
                      {v ? (
                        <>
                          {v.value} <span className="text-xs tabular-nums text-slate-500">{v.label}</span>
                          {v.weak && <WeakTag />}
                        </>
                      ) : (
                        <span className="text-slate-500">not stated</span>
                      )}
                    </dd>
                  </div>
                );
              })}
            </dl>
          </Card>
        ))}
      </div>
      <Card title="Industries by competitor" sub="number of case studies">
        <div className="overflow-x-auto rounded-md focus-visible:outline-2 focus-visible:outline-accent-600" tabIndex={0} role="region" aria-label="Industries by competitor (scrolls sideways)">
          <table className="w-full min-w-[30rem] text-sm">
            <thead>
              <tr>
                <th className="py-2 pr-3 text-left text-xs font-medium text-slate-500">Industry</th>
                {h.cols.map((c) => (
                  <th key={c} className="px-1 py-2 text-center text-xs font-medium text-slate-500">
                    {c} <span className="font-normal text-slate-500">({h.col_n[c]})</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(({ r, c }) => (
                <tr key={r}>
                  <td className="py-0.5 pr-3 text-slate-700">{r}</td>
                  {c.map((v, j) => (
                    <td key={j} className="p-0.5">
                      <div
                        className={`grid h-8 place-items-center rounded-md text-xs tabular-nums ${v ? (v / max > 0.5 ? "text-white" : "text-slate-800") : "text-slate-300"}`}
                        style={{ background: v ? `rgba(79,70,229,${0.12 + 0.88 * (v / max)})` : "#f8fafc" }}
                        title={`${r} · ${h.cols[j]}: ${v} of ${h.col_n[h.cols[j]]}`}
                      >
                        {v || "·"}
                      </div>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <SectionText section={sec(d, "competitors")} />
      </Card>
    </div>
  );
}

export function SwitchStories({ d }: { d: Results }) {
  const [all, setAll] = useState(false);
  const sorted = useMemo(() => [...d.switch].sort((a, b) => Number(b.from_you) - Number(a.from_you)), [d.switch]);
  const list = all ? sorted : sorted.slice(0, 6);
  if (!sorted.length) return <p className="text-sm text-slate-500">No case study names a tool they switched from that matches you or a competitor.</p>;
  return (
    <>
      <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {list.map((s: SwitchStory) => (
          <li key={s.customer + s.won_by}>
            <a
              href={s.url}
              target="_blank"
              rel="noopener noreferrer"
              className={`group block h-full rounded-xl border bg-white p-4 shadow-card hover:border-slate-300 ${s.from_you ? "border-accent-200 ring-1 ring-accent-100" : "border-slate-200"}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="font-semibold text-slate-900">{s.customer}</div>
                {s.from_you && (
                  <span className="shrink-0 rounded-full bg-accent-50 px-2 py-0.5 text-[11px] font-medium text-accent-700">Left {d.company}</span>
                )}
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-x-2 text-sm">
                <span className="text-slate-500">{s.switched_from}</span>
                <span aria-label="moved to" className="text-slate-500">→</span>
                <span className="font-medium text-slate-800">{s.won_by}</span>
              </div>
              <div className="mt-3 text-xs text-slate-500">
                {[s.industry, s.size, s.region].map((v) => (v === "unknown" ? "—" : v)).join(" · ")}
              </div>
              <div className="mt-3 text-xs font-medium text-accent-600 group-hover:underline">Read the case study ↗</div>
            </a>
          </li>
        ))}
      </ul>
      {sorted.length > 6 && (
        <p className="mt-3 text-xs text-slate-500">
          Showing {list.length} of {sorted.length}.{" "}
          <button type="button" onClick={() => setAll((a) => !a)} className="font-medium text-accent-600 hover:underline" aria-expanded={all}>
            {all ? "Show fewer" : "Show all"}
          </button>
        </p>
      )}
    </>
  );
}

const PAGE = 10;
const show = (v: string) => (!v || v === "unknown" ? <span className="text-slate-500">unknown</span> : v);

/** Item 7: long titles wrap (full text on hover), a "Read story" link per row, cards on phones. */
export function CaseTable({ rows }: { rows: CaseRow[] }) {
  const [q, setQ] = useState("");
  const [comp, setComp] = useState("");
  const [page, setPage] = useState(0);
  const comps = useMemo(() => [...new Set(rows.map((r) => r.competitor))].sort(), [rows]);
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return rows
      .filter((r) => !comp || r.competitor === comp)
      .filter(
        (r) =>
          !needle ||
          [r.customer_name, r.industry_category, r.buyer_job_title, r.region, r.size_group, r.buyer_department]
            .join(" ")
            .toLowerCase()
            .includes(needle),
      )
      .sort((a, b) => a.customer_name.localeCompare(b.customer_name));
  }, [rows, q, comp]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE));
  const p = Math.min(page, pages - 1);
  const slice = filtered.slice(p * PAGE, p * PAGE + PAGE);
  const story = (r: CaseRow) => (
    <a href={r.url} target="_blank" rel="noopener noreferrer" className="whitespace-nowrap font-medium text-accent-600 hover:underline">
      Read story ↗<span className="sr-only"> about {r.customer_name}</span>
    </a>
  );
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-3">
        <label className="relative min-w-[12rem] flex-1">
          <span className="sr-only">Search case studies</span>
          <svg className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
            <path fillRule="evenodd" d="M9 3.5a5.5 5.5 0 1 0 3.4 9.8l3.4 3.4a1 1 0 0 0 1.4-1.4l-3.4-3.4A5.5 5.5 0 0 0 9 3.5ZM5.5 9a3.5 3.5 0 1 1 7 0 3.5 3.5 0 0 1-7 0Z" />
          </svg>
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(0);
            }}
            placeholder="Search customers, industries, buyers…"
            className="h-9 w-full rounded-lg border border-slate-300 pl-9 pr-3 text-sm outline-none focus:border-accent-500 focus:ring-4 focus:ring-accent-500/20"
          />
        </label>
        <label>
          <span className="sr-only">Filter by competitor</span>
          <select
            value={comp}
            onChange={(e) => {
              setComp(e.target.value);
              setPage(0);
            }}
            className="h-9 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-700"
          >
            <option value="">All competitors</option>
            {comps.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
      </div>

      {/* Phones: one card per case study */}
      <ul className="divide-y divide-slate-100 md:hidden">
        {slice.map((r) => (
          <li key={r.competitor + r.customer_name} className="p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="font-medium text-slate-900">{r.customer_name}</div>
                <div className="text-xs text-slate-500">Won by {r.competitor}</div>
              </div>
              {story(r)}
            </div>
            <dl className="mt-3 grid grid-cols-[5.5rem_1fr] gap-x-3 gap-y-1 text-sm">
              <dt className="text-xs text-slate-500">Industry</dt>
              <dd className="text-slate-700">{show(r.industry_category)}</dd>
              <dt className="text-xs text-slate-500">Size</dt>
              <dd className="text-slate-700">{show(r.size_group)}</dd>
              <dt className="text-xs text-slate-500">Region</dt>
              <dd className="text-slate-700">{show(r.region)}</dd>
              <dt className="text-xs text-slate-500">Buyer</dt>
              <dd className="text-slate-700">{show(r.buyer_job_title)}</dd>
            </dl>
          </li>
        ))}
      </ul>

      {/* Tablets and laptops: a table */}
      <div className="hidden md:block">
        <table className="w-full table-fixed text-left text-sm">
          <colgroup>
            <col className="w-[17%]" />
            <col className="w-[11%]" />
            <col className="w-[19%]" />
            <col className="w-[11%]" />
            <col className="w-[12%]" />
            <col className="w-[19%]" />
            <col className="w-[11%]" />
          </colgroup>
          <thead className="bg-slate-50 text-xs font-medium text-slate-500">
            <tr>
              {["Customer", "Won by", "Industry", "Size", "Region", "Buyer"].map((t) => (
                <th key={t} scope="col" className="px-4 py-2.5">
                  {t}
                </th>
              ))}
              <th scope="col" className="px-4 py-2.5">
                <span className="sr-only">Link</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {slice.map((r) => (
              <tr key={r.competitor + r.customer_name} className="align-top hover:bg-slate-50/70">
                <td className="px-4 py-2.5 font-medium text-slate-900">{r.customer_name}</td>
                <td className="px-4 py-2.5 text-slate-600">{r.competitor}</td>
                <td className="px-4 py-2.5 text-slate-600">{show(r.industry_category)}</td>
                <td className="px-4 py-2.5 text-slate-600">{show(r.size_group)}</td>
                <td className="px-4 py-2.5 text-slate-600">{show(r.region)}</td>
                <td className="px-4 py-2.5 text-slate-600" title={r.buyer_job_title}>
                  <span className="line-clamp-2 break-words">{show(r.buyer_job_title)}</span>
                </td>
                <td className="px-4 py-2.5 text-right">{story(r)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!slice.length && <p className="p-6 text-center text-sm text-slate-500">No case study matches.</p>}

      <div className="flex items-center justify-between border-t border-slate-200 px-4 py-2.5 text-xs text-slate-500">
        <span aria-live="polite">
          {filtered.length ? `Showing ${p * PAGE + 1}–${p * PAGE + slice.length} of ${filtered.length}` : "0 results"}
        </span>
        <div className="flex gap-1">
          <button
            type="button"
            disabled={p === 0}
            onClick={() => setPage(p - 1)}
            className="rounded-md border border-slate-300 px-2.5 py-1 text-slate-700 disabled:border-slate-200 disabled:text-slate-400"
          >
            Previous
          </button>
          <button
            type="button"
            disabled={p >= pages - 1}
            onClick={() => setPage(p + 1)}
            className="rounded-md border border-slate-300 px-2.5 py-1 text-slate-700 disabled:border-slate-200 disabled:text-slate-400"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}

/** Item 5: plain-English points first; field names, files and flags only in the details. */
export function Confidence({ d }: { d: Results }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-card">
      <ul className="space-y-3">
        {d.confidence.points.map((p) => (
          <li key={p} className="flex gap-3 text-[15px] leading-relaxed text-slate-700">
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-accent-500" aria-hidden />
            <span>{p}</span>
          </li>
        ))}
      </ul>
      <details className="group mt-5 rounded-lg border border-slate-200 bg-slate-50/60">
        <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-medium text-slate-700">
          Show technical details
          <svg className="h-4 w-4 text-slate-400 transition group-open:rotate-180" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
            <path fillRule="evenodd" d="M5.2 7.2a1 1 0 0 1 1.4 0L10 10.6l3.4-3.4a1 1 0 1 1 1.4 1.4l-4.1 4.1a1 1 0 0 1-1.4 0L5.2 8.6a1 1 0 0 1 0-1.4Z" />
          </svg>
        </summary>
        <div className="border-t border-slate-200 px-4 pb-4 text-sm leading-relaxed text-slate-600">
          <Markdown text={d.confidence.technical_md} />
        </div>
      </details>
    </div>
  );
}
