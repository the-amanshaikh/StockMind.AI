"use client";

import React from "react";

interface FormattedAnswerProps {
  text: string;
  onCitationClick?: (citationIndex: number) => void;
}

function renderInline(
  line: string,
  keyPrefix: string,
  onCitationClick?: (idx: number) => void
): React.ReactNode[] {
  // Tokenize bold (**...**), inline code (`...`), and citation tags ([1])
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\[\d+\])/g;
  const parts = line.split(pattern);

  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={key} className="font-bold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={key}
          className="px-1.5 py-0.5 rounded bg-cyan-500/10 border border-cyan-500/20 text-cyan-200 text-[0.85em] font-mono"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    const citeMatch = part.match(/^\[(\d+)\]$/);
    if (citeMatch) {
      const citNum = Number(citeMatch[1]);
      return (
        <button
          key={key}
          type="button"
          onClick={() => onCitationClick?.(citNum)}
          title={`View source [${citNum}]`}
          className="inline-flex items-center justify-center align-baseline mx-0.5 px-1.5 py-0 text-[11px] font-bold rounded-md bg-cyan-500/20 text-cyan-300 border border-cyan-400/30 hover:bg-cyan-500/35 hover:text-white transition-colors cursor-pointer"
        >
          {citNum}
        </button>
      );
    }
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}

function isTableSeparator(line: string): boolean {
  return /^\|?[\s:-]+\|[\s|:-]+\|?$/.test(line.trim());
}

export default function FormattedAnswer({
  text,
  onCitationClick,
}: FormattedAnswerProps) {
  const lines = (text || "").replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const trimmed = raw.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Markdown table detection
    if (
      trimmed.startsWith("|") &&
      i + 1 < lines.length &&
      isTableSeparator(lines[i + 1])
    ) {
      const parseRow = (rowStr: string) =>
        rowStr
          .trim()
          .replace(/^\|/, "")
          .replace(/\|$/, "")
          .split("|")
          .map((cell) => cell.trim());

      const headers = parseRow(trimmed);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(parseRow(lines[i]));
        i += 1;
      }

      blocks.push(
        <div
          key={`table-${i}`}
          className="my-3 overflow-x-auto rounded-xl border border-white/10 bg-[#070e17]/60"
        >
          <table className="w-full text-left text-sm border-collapse">
            <thead>
              <tr className="border-b border-white/10 bg-white/5">
                {headers.map((h, hIdx) => (
                  <th
                    key={hIdx}
                    className="px-3.5 py-2.5 text-xs font-bold uppercase tracking-wider text-cyan-300"
                  >
                    {renderInline(h, `th-${i}-${hIdx}`, onCitationClick)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {rows.map((r, rIdx) => (
                <tr key={rIdx} className="hover:bg-white/[0.03]">
                  {r.map((cell, cIdx) => (
                    <td key={cIdx} className="px-3.5 py-2 text-slate-200">
                      {renderInline(
                        cell,
                        `td-${i}-${rIdx}-${cIdx}`,
                        onCitationClick
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Headings
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const content = headingMatch[2];
      const cls =
        level <= 2
          ? "text-base font-black text-white tracking-tight mt-4 mb-1.5"
          : "text-sm font-bold text-cyan-300 uppercase tracking-wider mt-3 mb-1";
      blocks.push(
        <h4 key={`h-${i}`} className={cls}>
          {renderInline(content, `h-${i}`, onCitationClick)}
        </h4>
      );
      i += 1;
      continue;
    }

    // Bullet lists
    if (/^[-*•]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="list-disc list-inside space-y-1.5 my-2 text-slate-200">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInline(item, `li-${i}-${idx}`, onCitationClick)}
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // Numbered lists
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ol key={`ol-${i}`} className="list-decimal list-inside space-y-1.5 my-2 text-slate-200">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInline(item, `oli-${i}-${idx}`, onCitationClick)}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Paragraph
    blocks.push(
      <p key={`p-${i}`} className="leading-relaxed text-slate-200 my-1.5">
        {renderInline(trimmed, `p-${i}`, onCitationClick)}
      </p>
    );
    i += 1;
  }

  return <div className="space-y-1 text-[0.95rem]">{blocks}</div>;
}
