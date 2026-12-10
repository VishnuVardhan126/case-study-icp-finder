import type { Metadata } from "next";
import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
import { Wizard } from "@/components/wizard/Wizard";

export const metadata: Metadata = { title: "New analysis" };

// company → competitors → settings → running (Phase C). The key was checked on the welcome page.
export default function NewAnalysis() {
  return (
    <>
      <SiteHeader />
      <main className="w-full flex-1 bg-slate-50/60">
        <Wizard />
      </main>
      <SiteFooter />
    </>
  );
}
