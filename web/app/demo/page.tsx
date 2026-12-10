import type { Metadata } from "next";
import { ResultsView } from "@/components/results/ResultsView";
import type { Results } from "@/lib/types";
// The frozen demo: the same files the live Streamlit app shows (scripts/export_demo.py).
import demo from "@/public/demo/freshdesk/results.json";

export const metadata: Metadata = {
  title: "Demo: who Freshdesk's competitors win",
  description: "A finished ICP report built from 88 public case studies by Zendesk, Intercom and HubSpot.",
};

export default function DemoPage() {
  return <ResultsView data={demo as unknown as Results} isDemo />;
}
