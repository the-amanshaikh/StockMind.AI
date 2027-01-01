"use client";

import { useState } from "react";
import axios from "axios";
import {
  AlertTriangle,
  Database,
  ExternalLink,
  Eye,
  Loader2,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import {
  DOCUMENT_TYPE_LABELS,
  DocumentDetail,
  DocumentMetadata,
  DocumentType,
} from "@/types/rag";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface DocumentListPanelProps {
  documents: DocumentMetadata[];
  loading: boolean;
  onRefresh: () => void;
  onDeleted: (documentId: string) => void;
}

export default function DocumentListPanel({
  documents,
  loading,
  onRefresh,
  onDeleted,
}: DocumentListPanelProps) {
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [inspecting, setInspecting] = useState<DocumentDetail | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleDelete = async (doc: DocumentMetadata) => {
    const confirmed = window.confirm(
      `Remove "${doc.title}" (${doc.chunk_count} indexed chunks) from the vector database?`
    );
    if (!confirmed) return;

    setDeletingId(doc.document_id);
    setError(null);
    try {
      await axios.delete(`${API_URL}/api/rag/documents/${doc.document_id}`);
      onDeleted(doc.document_id);
    } catch (err: unknown) {
      const detail =
        axios.isAxiosError(err) && err.response?.data?.detail
          ? String(err.response.data.detail)
          : "Failed to delete document.";
      setError(detail);
    } finally {
      setDeletingId(null);
    }
  };

  const handleInspect = async (documentId: string) => {
    setInspectLoading(true);
    setError(null);
    try {
      const res = await axios.get<DocumentDetail>(
        `${API_URL}/api/rag/documents/${documentId}?chunk_limit=6`
      );
      setInspecting(res.data);
    } catch {
      setError("Failed to load document chunk preview.");
    } finally {
      setInspectLoading(false);
    }
  };

  return (
    <div className="bg-[#0d1624]/80 backdrop-blur-2xl border border-white/10 rounded-3xl p-5 shadow-xl space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-indigo-500/15 border border-indigo-400/20 text-indigo-300">
            <Database className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-black uppercase tracking-wider text-white">
              Indexed Library
            </h3>
            <p className="text-[11px] text-slate-400">
              {documents.length} document{documents.length === 1 ? "" : "s"} in
              vector store
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          title="Refresh library"
          className="p-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-slate-300 hover:text-white transition-colors cursor-pointer"
        >
          <RefreshCw
            className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`}
          />
        </button>
      </div>

      {error && (
        <div className="text-xs text-red-300 bg-red-500/10 border border-red-500/25 rounded-xl p-2.5">
          {error}
        </div>
      )}

      {loading && documents.length === 0 ? (
        <div className="py-10 text-center text-slate-500 text-xs flex flex-col items-center gap-2">
          <Loader2 className="w-5 h-5 animate-spin text-cyan-400" />
          Loading indexed documents...
        </div>
      ) : documents.length === 0 ? (
        <div className="py-8 px-4 text-center rounded-2xl bg-white/[0.02] border border-dashed border-white/10">
          <p className="text-xs font-bold text-slate-300">
            No documents indexed yet
          </p>
          <p className="text-[11px] text-slate-500 mt-1">
            Upload a financial PDF above to start asking cited questions.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
          {documents.map((doc) => {
            const typeLabel =
              DOCUMENT_TYPE_LABELS[doc.doc_type as DocumentType] ||
              doc.doc_type;
            return (
              <div
                key={doc.document_id}
                className="p-3.5 rounded-2xl bg-[#070e17]/80 border border-white/10 hover:border-indigo-400/30 transition-colors"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p
                      className="text-xs font-bold text-white truncate"
                      title={doc.title}
                    >
                      {doc.title}
                    </p>
                    <div className="flex items-center gap-1.5 mt-1 flex-wrap text-[10px]">
                      <span className="px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-300 font-bold">
                        {doc.company}
                      </span>
                      {doc.ticker && (
                        <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 font-mono">
                          {doc.ticker}
                        </span>
                      )}
                      <span className="px-1.5 py-0.5 rounded bg-white/5 text-slate-300 font-bold">
                        {doc.financial_year}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1 flex-shrink-0">
                    {doc.source_url && (
                      <a
                        href={doc.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        title="Open source URL"
                        className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-slate-400 hover:text-cyan-300"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    )}
                    <button
                      type="button"
                      onClick={() => handleInspect(doc.document_id)}
                      title="Preview indexed chunks"
                      className="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-slate-400 hover:text-indigo-300 cursor-pointer"
                    >
                      <Eye className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(doc)}
                      disabled={deletingId === doc.document_id}
                      title="Delete document"
                      className="p-1.5 rounded-lg bg-white/5 hover:bg-red-500/20 text-slate-400 hover:text-red-300 cursor-pointer disabled:opacity-50"
                    >
                      {deletingId === doc.document_id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="w-3.5 h-3.5" />
                      )}
                    </button>
                  </div>
                </div>

                <div className="flex items-center justify-between text-[10px] text-slate-500 mt-2.5 pt-2 border-t border-white/5">
                  <span>{typeLabel}</span>
                  <span>
                    {doc.page_count}p • {doc.chunk_count} chunks
                  </span>
                </div>

                {doc.warnings && doc.warnings.length > 0 && (
                  <div className="mt-2 flex items-start gap-1.5 text-[10px] text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg p-2">
                    <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0 mt-0.5" />
                    <span>{doc.warnings.join(" ")}</span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Chunk inspection modal */}
      {(inspecting || inspectLoading) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
          <div className="bg-[#0d1624] border border-white/15 rounded-3xl max-w-2xl w-full max-h-[80vh] flex flex-col shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between p-5 border-b border-white/10">
              <div className="min-w-0">
                <h4 className="text-sm font-black text-white truncate">
                  {inspecting?.document.title || "Loading..."}
                </h4>
                {inspecting && (
                  <p className="text-xs text-slate-400 mt-0.5">
                    {inspecting.document.company} •{" "}
                    {inspecting.document.financial_year} •{" "}
                    {inspecting.document.chunk_count} total chunks
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => setInspecting(null)}
                className="p-2 rounded-xl bg-white/5 hover:bg-white/10 text-slate-300 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 overflow-y-auto space-y-3">
              {inspectLoading ? (
                <div className="py-12 flex items-center justify-center text-slate-400 gap-2 text-sm">
                  <Loader2 className="w-5 h-5 animate-spin text-cyan-400" />
                  Fetching chunk preview...
                </div>
              ) : (
                inspecting?.sample_chunks.map((c) => (
                  <div
                    key={c.chunk_id}
                    className="rounded-2xl border border-white/10 bg-[#070e17] p-3.5"
                  >
                    <div className="flex items-center justify-between text-[11px] font-bold text-cyan-300 mb-2">
                      <span>Chunk #{c.chunk_index + 1}</span>
                      <span>Page {c.page_number}</span>
                    </div>
                    <p className="text-xs text-slate-300 whitespace-pre-wrap leading-relaxed">
                      {c.text}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
