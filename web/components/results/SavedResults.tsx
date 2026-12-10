"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
import { getRun } from "@/lib/store";
import type { Results } from "@/lib/types";
import { ResultsView } from "./ResultsView";

/** A finished analysis from this browser's storage; downloads come from the stored files. */
export function SavedResults() {
  const { id } = useParams<{ id: string }>();
  const [state, setState] = useState<{ data?: Results; missing?: boolean }>({});

  useEffect(() => {
    let urls: string[] = [];
    getRun(id)
      .then((run) => {
        if (!run) return setState({ missing: true });
        const downloads = run.payload.downloads
          .filter((d) => run.files[d.file])
          .map((d) => {
            const url = URL.createObjectURL(run.files[d.file]);
            urls.push(url);
            return { ...d, url };
          });
        setState({ data: { ...run.payload, downloads } });
      })
      .catch(() => setState({ missing: true }));
    return () => {
      urls.forEach((u) => URL.revokeObjectURL(u));
      urls = [];
    };
  }, [id]);

  if (state.data) return <ResultsView data={state.data} canPrint />;
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-xl flex-1 px-5 py-20 text-center">
        {state.missing ? (
          <>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">This analysis isn&apos;t in this browser</h1>
            <p className="mt-3 text-slate-600">
              Results are saved only in the browser that ran them (we keep nothing on our server). Open it there, or run a new analysis.
            </p>
            <div className="mt-8 flex justify-center gap-3">
              <Link href="/new" className="h-10 rounded-lg bg-accent-600 px-4 text-sm font-medium leading-10 text-white hover:bg-accent-700">
                New analysis
              </Link>
              <Link href="/demo" className="h-10 rounded-lg border border-slate-300 px-4 text-sm font-medium leading-10 text-slate-800 hover:bg-slate-50">
                See the demo
              </Link>
            </div>
          </>
        ) : (
          <p className="text-slate-500">Opening your analysis…</p>
        )}
      </main>
      <SiteFooter />
    </>
  );
}
