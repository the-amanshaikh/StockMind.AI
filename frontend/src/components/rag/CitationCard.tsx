"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp, ExternalLink, FileText } from "lucide-react";
import {
  Citation,
  DOCUMENT_TYPE_LABELS,
  DocumentType,
  RetrievedChunk,
} from "@/types/rag";

interface CitationCardProps {
  citation: Citation;
  chunk?: RetrievedChunk;
  highlighted?: boolean;
}

export default function CitationCard({
  citation,
  chunk,
  highlighted = false,
}: CitationCardProps) {
  const [expanded, setExpanded] = useState(false);

  const scorePct = Math.round(citation.score * 100);
  const docTypeLabel =
    DOCUMENT_TYPE_LABELS[citation.doc_type as DocumentType] ||
    citation.doc_type;

  const scoreColor =
    scorePct >= 65
      ? "text-emerald-300 bg-emerald-500/15 border-emerald-500/30"
      : scorePct >= 40
      ? "text-cyan-300 bg-cyan-500/15 border-cyan-500/30"
      : "text-amber-300 bg-amber-500/15 border-amber-500/30";

  return (
    <div
      className={`rounded-2xl border transition-all duration-300 overflow-hidden ${
        highlighted
          ? "bg-cyan-500/10 border-cyan-400/60 shadow-[0_0_20px_rgba(34,211,238,0.2)]"
          : "bg-[#0a1322]/70 border-white/10 hover:border-cyan-500/30"
      }`}
    >
      <div className="p-3.5 flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5 min-w-0">
          <span className="flex-shrink-0 w-6 h-6 rounded-lg bg-cyan-500/20 border border-cyan-400/30 text-cyan-300 text-xs font-black flex items-center justify-center">
            {citation.citation_index}
          </span>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-sm font-bold text-white truncate max-w-[260px]">
                {citation.title}
              </span>
              <span className="text-[11px] font-bold px-2 py-0.5 rounded-md bg-white/5 border border-white/10 text-slate-300">
                Page {citation.page_number}
              </span>
              <span
                className={`text-[11px] font-bold px-2 py-0.5 rounded-md border ${scoreColor}`}
              >
                {scorePct}% match
              </span>
            </div>
            <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-400 flex-wrap">
              <span className="font-semibold text-slate-300">
                {citation.company}
              </span>
              {citation.ticker && (
                <span className="font-mono text-indigo-300">
                  {citation.ticker}
                </span>
              )}
              <span>•</span>
              <span>{citation.financial_year}</span>
              <span>•</span>
              <span>{docTypeLabel}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5 flex-shrink-0">
          {citation.source_url && (
            <a
              href={citation.source_url}
              target="_blank"
              rel="noopener noreferrer"
              title="Open source URL"
              className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-slate-400 hover:text-cyan-300 transition-colors"
            >
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          )}
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="flex items-center gap-1 px-2 py-1 rounded-lg bg-white/5 hover:bg-white/10 text-xs font-semibold text-slate-300 transition-colors"
          >
            <FileText className="w-3.5 h-3.5" />
            {expanded ? "Hide" : "Chunk"}
            {expanded ? (
              <ChevronUp className="w-3.5 h-3.5" />
            ) : (
              <ChevronDown className="w-3.5 h-3.5" />
            )}
          </button>
        </div>
      </div>

      {!expanded && (
        <p className="px-3.5 pb-3 text-xs text-slate-400 leading-relaxed line-clamp-2">
          &ldquo;{citation.excerpt}&rdquo;
        </p>
      )}

      {expanded && (
        <div className="px-3.5 pb-3.5 pt-2 border-t border-white/5 bg-[#050b14]/60">
          <div className="flex items-center justify-between text-[11px] text-slate-500 mb-2">
            <span className="font-mono truncate">{citation.filename}</span>
            <span>Similarity score: {citation.score.toFixed(4)}</span>
          </div>
          <pre className="whitespace-pre-wrap break-words text-xs text-slate-300 font-sans leading-relaxed max-h-60 overflow-y-auto pr-1">
            {chunk?.text || citation.excerpt}
          </pre>
        </div>
      )}
    </div>
  );
}
