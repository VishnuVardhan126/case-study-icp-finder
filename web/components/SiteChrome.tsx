import Link from "next/link";
import { SITE } from "@/lib/site";

export { Tip } from "./Tip";

export function Logo() {
  return (
    <Link href="/" className="flex items-center gap-2.5 font-semibold text-slate-900">
      <span className="grid h-8 w-8 place-items-center rounded-lg bg-accent-600 text-white" aria-hidden>
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.4">
          <circle cx="12" cy="12" r="8" />
          <circle cx="12" cy="12" r="3" />
        </svg>
      </span>
      {SITE.name}
    </Link>
  );
}

export function GitHubIcon({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.3-3.4-1.3-.4-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.4 1.1 2.9.8.1-.7.4-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .8-.3 2.8 1a9.6 9.6 0 0 1 5 0c1.9-1.3 2.8-1 2.8-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.3 4.7-4.6 5 .4.3.7.9.7 1.9v2.8c0 .3.2.6.7.5A10 10 0 0 0 12 2Z" />
    </svg>
  );
}

export function SiteHeader({ sticky = false, children }: { sticky?: boolean; children?: React.ReactNode }) {
  return (
    <header className={`${sticky ? "sticky top-0 z-30 bg-white/90 backdrop-blur" : "bg-white"} border-b border-slate-200/80`}>
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5">
        <Logo />
        <nav className="flex items-center gap-1 text-sm" aria-label="Main">
          {children}
          <a
            href={SITE.repo}
            aria-label="Source code on GitHub"
            className="rounded-md p-2 text-slate-500 hover:bg-slate-50 hover:text-slate-900"
          >
            <GitHubIcon />
          </a>
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  const links = [
    ["GitHub", SITE.links.github],
    ["LinkedIn", SITE.links.linkedin],
    ["Portfolio", SITE.links.portfolio],
  ].filter(([, href]) => href);
  return (
    <footer className="mt-auto border-t border-slate-200/80 bg-white">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-5 py-6 text-sm text-slate-500 sm:flex-row sm:items-center sm:justify-between">
        <p>
          Built by <span className="font-medium text-slate-800">{SITE.author}</span>
          <span className="mx-2 text-slate-300">·</span>
          <span className="text-xs">Reads only public pages, obeys robots.txt and waits between requests.</span>
        </p>
        <ul className="flex flex-wrap items-center gap-4">
          {links.map(([label, href]) => (
            <li key={label}>
              <a href={href} target="_blank" rel="noopener noreferrer" className="font-medium text-slate-600 hover:text-accent-700">
                {label}
              </a>
            </li>
          ))}
          <li>
            <a href={SITE.repo} target="_blank" rel="noopener noreferrer" className="font-medium text-slate-600 hover:text-accent-700">
              Source code
            </a>
          </li>
        </ul>
      </div>
    </footer>
  );
}
