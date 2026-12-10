import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "ICP Finder: who your competitors win", template: "%s · ICP Finder" },
  description:
    "Type your company. ICP Finder reads your competitors' public case studies and turns them into an ideal customer profile report: industries, sizes, buyers, problems and gaps.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col bg-white font-sans text-slate-700">{children}</body>
    </html>
  );
}
