import { Fragment, type ReactNode } from "react";

const COUNT_RE = /(\d+ of \d+ \(\d+%\)(?: each)?)/g;
const SAFE_URL = /^https?:\/\//i;

/** AI sentences with every "X of N (P%)" shown as a quiet chip. Plain text only (React escapes it). */
export function withCountChips(text: string): ReactNode {
  return text.split(COUNT_RE).map((part, i) =>
    i % 2 === 1 ? (
      <span key={i} className="whitespace-nowrap rounded-md bg-accent-50 px-1.5 py-0.5 font-medium text-accent-700">
        {part}
      </span>
    ) : (
      <Fragment key={i}>{part}</Fragment>
    ),
  );
}

/** Tiny inline Markdown: **bold**, *italic*, `code`, [text](https://...). Unsafe links become plain text. */
export function inlineMd(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /\*\*(.+?)\*\*|\*(.+?)\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let k = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1] !== undefined) out.push(<strong key={k++} className="font-semibold text-slate-900">{m[1]}</strong>);
    else if (m[2] !== undefined) out.push(<em key={k++}>{m[2]}</em>);
    else if (m[3] !== undefined)
      out.push(<code key={k++} className="rounded bg-slate-100 px-1 py-px text-[0.85em] text-slate-700">{m[3]}</code>);
    else if (m[4] !== undefined)
      out.push(
        SAFE_URL.test(m[5]) ? (
          <a key={k++} href={m[5]} target="_blank" rel="noopener noreferrer" className="text-accent-600 hover:underline">
            {m[4]}
          </a>
        ) : (
          m[4]
        ),
      );
    last = re.lastIndex;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Block Markdown used by the technical details: paragraphs, "- " lists (2 levels), | tables |. */
export function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  const lines = text.split("\n");
  let i = 0;
  let key = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*\|.*\|\s*$/.test(line)) {
      const rows: string[][] = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
        const cells = lines[i].trim().slice(1, -1).split("|").map((c) => c.trim());
        if (!cells.every((c) => /^:?-+:?$/.test(c))) rows.push(cells);
        i++;
      }
      const [head, ...body] = rows;
      blocks.push(
        <div key={key++} className="mt-3 overflow-x-auto">
          <table className="min-w-[18rem] text-sm">
            <thead>
              <tr>{head.map((c, j) => <th key={j} className="py-1.5 pr-8 text-left text-xs font-medium text-slate-500">{inlineMd(c)}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {body.map((r, ri) => (
                <tr key={ri}>{r.map((c, j) => <td key={j} className="py-1.5 pr-8 tabular-nums">{inlineMd(c)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (/^\s*- /.test(line)) {
      const items: { depth: number; text: string }[] = [];
      while (i < lines.length && /^\s*- /.test(lines[i])) {
        const m = lines[i].match(/^(\s*)- (.*)$/)!;
        items.push({ depth: m[1].length >= 2 ? 1 : 0, text: m[2] });
        i++;
      }
      const tree: { text: string; children: string[] }[] = [];
      for (const it of items) {
        if (it.depth === 1 && tree.length) tree[tree.length - 1].children.push(it.text);
        else tree.push({ text: it.text, children: [] });
      }
      blocks.push(
        <ul key={key++} className="mt-3 list-disc space-y-1.5 pl-5 marker:text-slate-300">
          {tree.map((t, j) => (
            <li key={j}>
              {inlineMd(t.text)}
              {t.children.length > 0 && (
                <ul className="mt-1.5 list-disc space-y-1 pl-5 marker:text-slate-300">
                  {t.children.map((c, ci) => <li key={ci}>{inlineMd(c)}</li>)}
                </ul>
              )}
            </li>
          ))}
        </ul>,
      );
      continue;
    }
    if (line.trim()) blocks.push(<p key={key++} className="mt-3">{inlineMd(line.replace(/^#+\s*/, ""))}</p>);
    i++;
  }
  return <>{blocks}</>;
}
