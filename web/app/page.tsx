import Link from "next/link";
import { KeyCard } from "@/components/KeyCard";
import { SiteFooter, SiteHeader, Tip } from "@/components/SiteChrome";

const STEPS = [
  ["Tell us your company", "Name, and optionally your website and what you sell. We suggest 3–5 competitors; you can edit the list."],
  ["We read their case studies", "Their public customer stories are found and read, politely. AI pulls out industry, size, buyer, problem and results."],
  ["Get your ICP report", "Charts and a plain-English report: who they win, who buys, why, and the gaps they leave open for you."],
];

const Check = () => (
  <svg className="h-4 w-4 text-slate-400" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
    <path fillRule="evenodd" d="M16.7 5.3a1 1 0 0 1 0 1.4l-8 8a1 1 0 0 1-1.4 0l-4-4a1 1 0 1 1 1.4-1.4L8 12.6l7.3-7.3a1 1 0 0 1 1.4 0Z" />
  </svg>
);

export default function Welcome() {
  return (
    <>
      <SiteHeader>
        <a href="#how" className="hidden rounded-md px-3 py-2 text-slate-600 hover:bg-slate-50 hover:text-slate-900 sm:block">
          How it works
        </a>
        <Link href="/demo" className="rounded-md px-3 py-2 text-slate-600 hover:bg-slate-50 hover:text-slate-900">
          Demo
        </Link>
      </SiteHeader>
      <main className="mx-auto w-full max-w-7xl px-5">
        <section className="grid items-start gap-12 py-14 lg:grid-cols-[1.1fr_1fr] lg:py-20">
          <div className="pt-2">
            <span className="inline-flex items-center gap-2 rounded-full border border-slate-200 px-3 py-1 text-xs font-medium text-slate-600">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Free and open source · works for any B2B company
            </span>
            <h1 className="mt-5 text-4xl font-semibold leading-[1.1] tracking-tight text-slate-900 sm:text-5xl">
              Learn who your competitors win, from their own case studies.
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-slate-600">
              Type your company. We find your competitors, read their public customer stories and turn them into an{" "}
              <Tip word="ICP">
                <b>Ideal Customer Profile</b>: the kind of company most likely to buy from you (industry, size, who signs, what
                problem they have).
              </Tip>{" "}
              report: the industries, company sizes, buyers and problems behind every win.
            </p>
            <ul className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-slate-500">
              {["Every number counted by code", "Links to every source page", "A few minutes per run"].map((t) => (
                <li key={t} className="flex items-center gap-1.5">
                  <Check />
                  {t}
                </li>
              ))}
            </ul>
          </div>
          <KeyCard />
        </section>

        <section id="how" className="border-t border-slate-100 py-16">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-accent-600">How it works</h2>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">Three steps, a few minutes.</p>
          <ol className="mt-8 grid gap-5 md:grid-cols-3">
            {STEPS.map(([t, d], i) => (
              <li key={t} className="rounded-xl border border-slate-200 p-6">
                <span className="grid h-8 w-8 place-items-center rounded-lg bg-accent-50 text-sm font-semibold text-accent-700">{i + 1}</span>
                <h3 className="mt-4 font-semibold text-slate-900">{t}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{d}</p>
              </li>
            ))}
          </ol>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
