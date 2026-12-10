import type { Metadata } from "next";
import { Suspense } from "react";
import { SavedResults } from "@/components/results/SavedResults";

export const metadata: Metadata = { title: "Your analysis" };

// The results live in this browser (IndexedDB), so the page reads them on the client.
export default function ResultsPage() {
  return (
    <Suspense fallback={<p className="px-5 py-20 text-center text-slate-500">Opening your analysis…</p>}>
      <SavedResults />
    </Suspense>
  );
}
