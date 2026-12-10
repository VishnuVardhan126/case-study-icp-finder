"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { Results } from "@/lib/types";
import { withCountChips } from "@/lib/text";
import { SiteFooter, SiteHeader, Tip } from "@/components/SiteChrome";
import { Card, DownloadMenu, SectionText, StatCard, TableBars, WEAK_NOTE } from "./parts";
import { CaseTable, CompetitorsCard, Confidence, OpportunitiesCard, SizeCard, SwitchStories } from "./sections";

const TOC: [string, string][] = [
  ["takeaways", "Key takeaways"],
  ["who-win", "Who they win"],
  ["who-buys", "Who buys"],
  ["why", "Why they buy"],
  ["proof", "Proof points"],
  ["competitors", "Competitors"],
  ["switch", "Switch stories"],
  ["table", "All case studies"],
  ["confidence", "How confident is this"],
];

function useActiveSection() {
  const [active, setActive] = useState(TOC[0][0]);
  useEffect(() => {
    const els = TOC.map(([id]) => document.getElementById(id)).filter(Boolean) as HTMLElement[];
    const obs = new IntersectionObserver(
      (entries) => {
        const vis = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (vis[0]) setActive(vis[0].target.id);
      },
      { rootMargin: "-80px 0px -60% 0px" },
    );
    els.forEach((el) => obs.observe(el));
    return () => obs.disconnect();
  }, []);
  return active;
}

function SectionHead({ title, lead }: { title: string; lead: string }) {
  return (
    <>
      <h2 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h2>
      <p className="mt-1 text-sm text-slate-500">{lead}</p>
    </>
  );
}

function fmtDate(iso: string) {
  const d = new Date(iso + "T00:00:00");
  return isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function ResultsView({ data: d, isDemo = false, canPrint = false }: { data: Results; isDemo?: boolean; canPrint?: boolean }) {
  const active = useActiveSection();
  const sec = (k: string) => d.sections.find((s) => s.key === k);
  const t = d.tables;
  const read = Object.keys(d.per_competitor).length;
  const topInd = t.industry.rows.find((r) => r.value !== "unknown");
  const sk = d.size_known;
  const skPct = sk.label.match(/\((\d+%)\)/)?.[1] ?? "";

  return (
    <>
      <SiteHeader sticky>
        <Link href="/new" className="hidden rounded-md px-3 py-2 text-slate-600 hover:bg-slate-50 hover:text-slate-900 sm:block">
          New analysis
        </Link>
      </SiteHeader>
      <div className="w-full bg-slate-50/60">
        <div className="mx-auto max-w-7xl px-5 py-8 lg:py-10">
          {/* Page header */}
          <div className="flex flex-wrap items-end justify-between gap-5">
            <div className="min-w-0">
              {isDemo && (
                <div className="flex items-center gap-2 text-xs font-medium">
                  <span className="rounded-full bg-accent-50 px-2.5 py-1 text-accent-700">Demo</span>
                  <span className="text-slate-500">Saved analysis · no key needed</span>
                </div>
              )}
              <h1 className="mt-3 text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">Who {d.company}&apos;s competitors win</h1>
              <p className="mt-2 text-sm text-slate-500">
                {d.n} public case studies · {Object.entries(d.per_competitor).map(([c, n]) => `${c} ${n}`).join(" · ")} · made{" "}
                {fmtDate(d.made_at)}
              </p>
            </div>
            <div className="no-print flex items-center gap-2">
              <Link href={isDemo ? "/" : "/new"} className="h-10 rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium leading-10 text-slate-800 hover:bg-slate-50">
                {isDemo ? "Start your own" : "New analysis"}
              </Link>
              <DownloadMenu downloads={d.downloads} canPrint={canPrint} />
            </div>
          </div>

          {d.blocked.length > 0 && (
            <div className="mt-6 flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-sm text-amber-900" role="note">
              <svg className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
                <path fillRule="evenodd" d="M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Zm-7-4a1 1 0 1 1-2 0 1 1 0 0 1 2 0ZM9 9a1 1 0 0 0 0 2v3a1 1 0 0 0 1 1h1a1 1 0 1 0 0-2v-3a1 1 0 0 0-1-1H9Z" />
              </svg>
              <p>
                <b className="font-semibold">{d.blocked.map((b) => b.competitor).join(", ")} {d.blocked.length === 1 ? "was" : "were"} skipped.</b>{" "}
                {d.blocked.length === 1 ? "Its website doesn't" : "Their websites don't"} allow automated visitors, so we left{" "}
                {d.blocked.length === 1 ? "it" : "them"} alone. {d.blocked.length === 1 ? "Its" : "Their"} customers are not in these numbers.
              </p>
            </div>
          )}

          <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-[13rem_minmax(0,1fr)]">
            <nav className="hidden lg:block" aria-label="Sections">
              <ul className="sticky top-24 space-y-0.5 text-sm">
                {TOC.map(([id, label]) => (
                  <li key={id}>
                    <a
                      href={`#${id}`}
                      aria-current={active === id ? "true" : undefined}
                      className={`block rounded-md px-3 py-1.5 ${
                        active === id ? "bg-white font-medium text-slate-900 shadow-card ring-1 ring-slate-200" : "text-slate-600 hover:text-slate-900"
                      }`}
                    >
                      {label}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>

            <main className="min-w-0 space-y-12">
              <section id="takeaways" aria-label="Key takeaways">
                <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
                  <StatCard label="Case studies analyzed" value={d.n} sub="public customer stories" />
                  <StatCard
                    label="Competitors read"
                    value={`${read} of ${d.competitors.length}`}
                    sub={d.blocked.length ? `${d.blocked.map((b) => b.competitor).join(", ")} blocked visitors` : "all read"}
                  />
                  <StatCard label="Top industry" value={topInd?.value ?? "—"} sub={topInd?.label ?? ""} />
                  <StatCard
                    label={
                      <Tip word="Company size known">
                        Most pages don&apos;t say how many employees the customer has. We never guess, so size advice is only strong when 60% of
                        case studies have a size.
                      </Tip>
                    }
                    value={`${sk.count} of ${sk.n}`}
                    sub={`${skPct}${sk.enough_for_strong_advice ? "" : " · too thin for strong size advice"}`}
                  />
                </div>
                <div className="mt-4 rounded-xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
                  <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
                    <h2 className="font-semibold text-slate-900">Key takeaways</h2>
                    <span className="text-xs text-slate-500">Counted by code · worded by AI · every number checked</span>
                  </div>
                  <ol className="mt-4 space-y-3">
                    {d.summary.map((s, i) => (
                      <li key={i} className="flex gap-3 text-[15px] leading-relaxed text-slate-700">
                        <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-slate-100 text-xs font-semibold text-slate-600">
                          {i + 1}
                        </span>
                        <span>{withCountChips(s)}</span>
                      </li>
                    ))}
                  </ol>
                </div>
              </section>

              <section id="who-win">
                <SectionHead title="Who they win" lead="Industries, company sizes and regions of the customers in their case studies." />
                <div className="mt-5 grid gap-4 xl:grid-cols-2">
                  <Card title="Industries" sub={`${d.n} case studies`} className="xl:col-span-2">
                    <TableBars table={t.industry} max={12} note={WEAK_NOTE} />
                    <SectionText section={sec("industries")} />
                  </Card>
                  <SizeCard d={d} />
                  <Card title="Regions">
                    <TableBars table={t.region} />
                    <SectionText section={sec("regions")} />
                  </Card>
                  <OpportunitiesCard d={d} />
                </div>
              </section>

              <section id="who-buys">
                <SectionHead title="Who buys" lead="The team and seniority of the person quoted in each story." />
                <div className="mt-5 grid gap-4 xl:grid-cols-2">
                  <Card title="Buyer team">
                    <TableBars table={t.department} />
                  </Card>
                  <Card title="Seniority">
                    <TableBars table={t.seniority} />
                  </Card>
                  <Card title="Buyer personas" className="xl:col-span-2">
                    <p className="text-xs text-slate-500">Most common job titles:</p>
                    <ul className="mt-2 flex flex-wrap gap-2">
                      {t.job_titles.rows
                        .filter((r) => r.value !== "unknown")
                        .slice(0, 6)
                        .map((r) => (
                          <li key={r.value} className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700">
                            {r.value} <span className="tabular-nums text-slate-400">· {r.count}</span>
                          </li>
                        ))}
                    </ul>
                    <SectionText section={sec("personas")} />
                  </Card>
                </div>
              </section>

              <section id="why">
                <SectionHead title="Why they buy" lead="The problem before, and what made them act. Themes named by AI from a fixed list, counted by code." />
                <div className="mt-5 grid gap-4 xl:grid-cols-2">
                  <Card title="Problems before">
                    <TableBars table={t.problem_theme} descriptions={d.theme_descriptions.problem} />
                  </Card>
                  <Card title="What made them act">
                    <TableBars table={t.trigger_theme} descriptions={d.theme_descriptions.trigger} />
                  </Card>
                  <Card title="Pain points and triggers" className="xl:col-span-2">
                    <SectionText section={sec("pains")} />
                  </Card>
                </div>
              </section>

              <section id="proof">
                <SectionHead title="Proof points" lead="The kinds of results competitors put in front of buyers, and the tools customers left." />
                <div className="mt-5 grid gap-4 xl:grid-cols-2">
                  <Card title="Result types" sub="a story can show several">
                    <TableBars table={t.metric_types} />
                  </Card>
                  <Card title="Switched from">
                    <TableBars table={t.previous_tool} />
                  </Card>
                  <Card title="How they prove it" className="xl:col-span-2">
                    <SectionText section={sec("proof")} />
                  </Card>
                </div>
              </section>

              <section id="competitors">
                <SectionHead title="Competitors" lead="What each competitor's own case studies show most often." />
                <div className="mt-5">
                  <CompetitorsCard d={d} />
                </div>
              </section>

              <section id="switch">
                <SectionHead title="Switch stories" lead="Customers who moved from you or another competitor. The most useful rows for sales." />
                <div className="mt-5">
                  <SwitchStories d={d} />
                </div>
              </section>

              <section id="table">
                <SectionHead title="All case studies" lead="Every customer behind the numbers, with a link to the original page." />
                <div className="mt-5">
                  <CaseTable rows={d.rows} />
                </div>
              </section>

              <section id="confidence">
                <SectionHead title="How confident is this" lead="What the sample covers, and what it can't tell you." />
                <div className="mt-5">
                  <Confidence d={d} />
                </div>
              </section>
            </main>
          </div>
        </div>
      </div>
      <SiteFooter />
    </>
  );
}
