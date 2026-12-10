// Phase A mockup helpers (throwaway: the real site is Next.js + shadcn/ui + Recharts).
tailwind.config = {
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"] },
      colors: { accent: { 50: "#EEF2FF", 100: "#E0E7FF", 200: "#C7D2FE", 500: "#6366F1", 600: "#4F46E5", 700: "#4338CA" } },
      boxShadow: { card: "0 1px 2px rgba(16,24,40,.04), 0 1px 3px rgba(16,24,40,.06)" },
    },
  },
};

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
// Tiny Markdown for the report text: **bold**, *italic*, [link](url), "- " bullets (2 levels).
function mdInline(s) {
  return esc(s)
    .replace(/\*\*(.+?)\*\*/g, "<strong class='font-semibold text-slate-900'>$1</strong>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>")
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "<a class='text-accent-600 hover:underline' href='$2'>$1</a>");
}
function md(text) {
  const lines = String(text).split("\n");
  let html = "", depth = 0;
  let table = null;
  const flushTable = () => {
    if (!table) return;
    const [head, ...body] = table.filter((r) => !/^[\s|:-]+$/.test(r.join("")));
    html += `<div class='mt-3 overflow-x-auto'><table class='min-w-[18rem] text-sm'><thead><tr>${head.map((c) => `<th class='py-1.5 pr-8 text-left text-xs font-medium text-slate-500'>${mdInline(c)}</th>`).join("")}</tr></thead><tbody class='divide-y divide-slate-100'>${body.map((r) => `<tr>${r.map((c) => `<td class='py-1.5 pr-8 tabular-nums'>${mdInline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    table = null;
  };
  for (const raw of lines) {
    const t = raw.trim().match(/^\|(.*)\|$/);
    if (t) { (table ||= []).push(t[1].split("|").map((c) => c.trim())); continue; }
    flushTable();
    const m = raw.match(/^(\s*)- (.*)$/);
    if (m) {
      const d = m[1].length >= 2 ? 2 : 1;
      while (depth < d) { html += `<ul class='${depth ? "mt-1.5 ml-5" : ""} space-y-1.5 list-disc pl-5 marker:text-slate-300'>`; depth++; }
      while (depth > d) { html += "</ul>"; depth--; }
      html += `<li>${mdInline(m[2])}</li>`;
    } else if (raw.trim()) {
      while (depth) { html += "</ul>"; depth--; }
      html += `<p class='mt-3'>${mdInline(raw)}</p>`;
    }
  }
  flushTable();
  while (depth) { html += "</ul>"; depth--; }
  return html;
}
// "26 of 88 (30%)" inside AI sentences gets a quiet highlight.
const countChips = (s) => mdInline(s).replace(/(\d+ of \d+ \(\d+%\))/g, "<span class='whitespace-nowrap rounded-md bg-accent-50 px-1.5 py-0.5 font-medium text-accent-700'>$1</span>");

function logo() {
  return `<a href="welcome.html" class="flex items-center gap-2.5 font-semibold text-slate-900">
    <span class="grid h-8 w-8 place-items-center rounded-lg bg-accent-600 text-white">
      <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2.4"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/></svg>
    </span>ICP Finder</a>`;
}
function tip(word, text) {
  return `<span class="tip relative cursor-help border-b border-dotted border-slate-400" tabindex="0">${word}<span role="tooltip"
    class="tipbox pointer-events-none absolute right-0 top-full z-20 mt-2 w-56 sm:right-auto sm:left-1/2 sm:w-64 sm:-translate-x-1/2 rounded-lg bg-slate-900 px-3 py-2 text-left text-xs font-normal leading-relaxed text-white opacity-0 shadow-lg transition">${text}</span></span>`;
}

// Horizontal bar chart: one hue; "unknown" grey; weak (< 5) lighter + the word "weak".
function bars(table, { max = 8, note = "" } = {}) {
  const rows = table.rows.slice(0, max);
  const top = Math.max(...rows.map((r) => r.count), 1);
  const items = rows.map((r) => {
    const unknown = r.value === "unknown";
    const w = Math.max((r.count / top) * 100, r.count ? 1.5 : 0);
    const fill = unknown ? "bg-slate-300" : r.weak ? "bg-accent-200" : "bg-accent-500";
    const ex = (r.examples || []).map((e) => e.customer).join(", ");
    return `<div class="group grid grid-cols-[minmax(0,13rem)_1fr] items-center gap-3 rounded-md px-1 py-1 hover:bg-slate-50" title="${esc(r.value)}: ${esc(r.label)}${ex ? " · e.g. " + esc(ex) : ""}">
      <div class="text-sm leading-snug ${unknown ? "italic text-slate-500" : "text-slate-700"}">${esc(r.value)}</div>
      <div class="flex items-center gap-2">
        <div class="h-2.5 flex-1"><div class="h-2.5 rounded-r ${fill}" style="width:${w}%"></div></div>
        <div class="w-32 shrink-0 text-right text-xs tabular-nums text-slate-600">${esc(r.label)}${r.weak && !unknown ? ' <span class="ml-1 rounded bg-slate-100 px-1 py-px text-[10px] font-medium uppercase tracking-wide text-slate-500">weak</span>' : ""}</div>
      </div></div>`;
  }).join("");
  const more = table.rows.length > max ? `<button class="mt-2 text-xs font-medium text-accent-600 hover:underline">Show all ${table.rows.length}</button>` : "";
  return `<div class="space-y-0.5">${items}</div>${more}${note ? `<p class="mt-3 text-xs text-slate-500">${note}</p>` : ""}`;
}
function card(title, body, { sub = "", cls = "" } = {}) {
  return `<section class="rounded-xl border border-slate-200 bg-white p-5 shadow-card ${cls}">
    <div class="mb-4 flex items-baseline justify-between gap-3"><h3 class="text-sm font-semibold text-slate-900">${title}</h3>${sub ? `<span class="text-xs text-slate-500">${sub}</span>` : ""}</div>${body}</section>`;
}
