import type { Metadata } from "next";
import Link from "next/link";
import { SiteFooter, SiteHeader } from "@/components/SiteChrome";

export const metadata: Metadata = { title: "New analysis" };

// Phase B placeholder: the step-by-step setup (company → competitors → run) arrives with
// the backend in Phase C. The key was already checked on the welcome page.
export default function NewAnalysis() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-xl px-5 py-20 text-center">
        <span className="mx-auto grid h-11 w-11 place-items-center rounded-full bg-emerald-50 text-emerald-600">
          <svg className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
            <path fillRule="evenodd" d="M16.7 5.3a1 1 0 0 1 0 1.4l-8 8a1 1 0 0 1-1.4 0l-4-4a1 1 0 1 1 1.4-1.4L8 12.6l7.3-7.3a1 1 0 0 1 1.4 0Z" />
          </svg>
        </span>
        <h1 className="mt-5 text-2xl font-semibold tracking-tight text-slate-900">Your key works</h1>
        <p className="mt-3 text-slate-600">
          New analyses are coming to this website very soon. Until then, explore the demo to see what a finished report looks like.
        </p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <Link href="/demo" className="h-10 rounded-lg bg-accent-600 px-4 text-sm font-medium leading-10 text-white hover:bg-accent-700">
            Explore the demo
          </Link>
          <Link href="/" className="h-10 rounded-lg border border-slate-300 px-4 text-sm font-medium leading-10 text-slate-800 hover:bg-slate-50">
            Back to start
          </Link>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
