"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import { motion, AnimatePresence } from "framer-motion";
import Link from "next/link";
import {
  AlertCircle,
  BookOpen,
  Filter,
  Loader2,
  Send,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";
import CitationCard from "@/components/rag/CitationCard";
import DocumentListPanel from "@/components/rag/DocumentListPanel";
import DocumentUploadPanel from "@/components/rag/DocumentUploadPanel";
import FormattedAnswer from "@/components/rag/FormattedAnswer";
import {
  ChatMessage,
  DOCUMENT_TYPE_LABELS,
  DocumentListResponse,
  DocumentMetadata,
  DocumentType,
  RAGChatResponse,
  RAGHealthResponse,
} from "@/types/rag";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const EXAMPLE_QUESTIONS = [
  "Summarize the key revenue, operating margin, and net profit highlights from the latest annual report.",
  "Compare revenue growth and margins across the indexed companies for FY2025.",
  "What are the major business risks, debt levels, and capital allocation priorities disclosed?",
];

export default function FinancialResearchPage() {
  const [documents, setDocuments] = useState<DocumentMetadata[]>([]);
  const [companies, setCompanies] = useState<string[]>([]);
  const [financialYears, setFinancialYears] = useState<string[]>([]);
  const [docTypes, setDocTypes] = useState<string[]>([]);
  const [docsLoading, setDocsLoading] = useState(true);
  const [health, setHealth] = useState<RAGHealthResponse | null>(null);

  // Filters & retrieval controls
  const [filterCompany, setFilterCompany] = useState("");
  const [filterFY, setFilterFY] = useState("");
  const [filterDocType, setFilterDocType] = useState("");
  const [topK, setTopK] = useState(5);
  const [threshold, setThreshold] = useState(0.25);
  const [showAdvanced, setShowAdvanced] = useState(false);

  // Chat state
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sending, setSending] = useState(false);
  const [activeCitation, setActiveCitation] = useState<{
    messageId: string;
    index: number;
  } | null>(null);

  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const fetchDocumentsAndHealth = useCallback(async () => {
    setDocsLoading(true);
    try {
      const [docsRes, healthRes] = await Promise.all([
        axios.get<DocumentListResponse>(`${API_URL}/api/rag/documents`),
        axios.get<RAGHealthResponse>(`${API_URL}/api/rag/health`),
      ]);
      setDocuments(docsRes.data.documents);
      setCompanies(docsRes.data.companies);
      setFinancialYears(docsRes.data.financial_years);
      setDocTypes(docsRes.data.doc_types);
      setHealth(healthRes.data);
    } catch {
      // Backend might be offline; keep graceful state
    } finally {
      setDocsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchDocumentsAndHealth();
  }, [fetchDocumentsAndHealth]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const handleUploaded = () => {
    fetchDocumentsAndHealth();
  };

  const handleDeleted = () => {
    fetchDocumentsAndHealth();
  };

  const clearFilters = () => {
    setFilterCompany("");
    setFilterFY("");
    setFilterDocType("");
  };

  const askQuestion = async (e?: React.FormEvent, presetQuestion?: string) => {
    e?.preventDefault();
    const q = (presetQuestion ?? question).trim();
    if (!q || sending) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: q,
      timestamp: new Date().toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      }),
    };

    const historyPayload = messages
      .filter((m) => !m.error && m.content)
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content.slice(0, 3500) }));

    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");
    setSending(true);
    setActiveCitation(null);

    try {
      const payload: Record<string, unknown> = {
        question: q,
        top_k: topK,
        similarity_threshold: threshold,
        conversation_history: historyPayload,
      };
      if (filterCompany) payload.company = filterCompany;
      if (filterFY) payload.financial_year = filterFY;
      if (filterDocType) payload.doc_type = filterDocType;

      const res = await axios.post<RAGChatResponse>(
        `${API_URL}/api/rag/chat`,
        payload
      );

      const assistantMsg: ChatMessage = {
        id: `a-${Date.now()}`,
        role: "assistant",
        content: res.data.answer,
        response: res.data,
        timestamp: new Date().toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err: unknown) {
      const detail =
        axios.isAxiosError(err) && err.response?.data?.detail
          ? String(err.response.data.detail)
          : "Unable to reach the Financial RAG backend. Verify the FastAPI server and LLM API keys.";
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: "assistant",
          content: "",
          error: detail,
          timestamp: new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          }),
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const hasActiveFilters = Boolean(filterCompany || filterFY || filterDocType);

  return (
    <main className="min-h-screen bg-[#070e17] text-slate-200 selection:bg-cyan-500/30 font-sans pb-16 overflow-x-hidden relative">
      {/* Background Glow Orbs */}
      <div className="fixed top-[-20%] left-[-10%] w-[55%] h-[55%] rounded-full bg-cyan-600/15 blur-[150px] pointer-events-none animate-[pulse_9s_ease-in-out_infinite]" />
      <div className="fixed bottom-[-15%] right-[-10%] w-[50%] h-[50%] rounded-full bg-indigo-600/15 blur-[150px] pointer-events-none animate-[pulse_11s_ease-in-out_infinite_alternate]" />

      {/* Header */}
      <header className="bg-[#070e17]/70 sticky top-0 z-40 backdrop-blur-3xl border-b border-white/5">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-20 flex items-center justify-between gap-4">
          <div className="flex items-center space-x-4 sm:space-x-6 min-w-0">
            <Link
              href="/"
              className="p-2.5 sm:p-3 bg-white/5 hover:bg-white/10 rounded-2xl transition-colors border border-white/10 text-white font-bold text-sm flex-shrink-0"
            >
              &larr; Back
            </Link>
            <div className="min-w-0">
              <h1 className="text-xl sm:text-2xl font-black bg-gradient-to-r from-white to-slate-400 bg-clip-text text-transparent tracking-tighter truncate">
                Financial Research{" "}
                <span className="text-cyan-400">Assistant</span>
              </h1>
              <p className="text-[11px] text-slate-400 hidden sm:block">
                Grounded RAG Q&amp;A over Annual Reports, Financial Statements
                &amp; Investor Presentations
              </p>
            </div>
          </div>

          {health && (
            <div className="hidden md:flex items-center gap-2.5 px-3.5 py-2 rounded-2xl bg-white/5 border border-white/10 text-xs">
              <span
                className={`w-2 h-2 rounded-full ${
                  health.status === "ok" ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              <span className="font-bold text-slate-200">
                {health.document_count} Docs • {health.chunk_count} Chunks
              </span>
              <span className="text-slate-500">|</span>
              <span className="text-cyan-300 font-semibold">
                {health.active_llm_provider
                  ? health.active_llm_provider.toUpperCase()
                  : "No LLM Key"}
              </span>
            </div>
          )}
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 mt-8 relative z-10">
        {/* Advisory Banner if LLM not configured */}
        {health && !health.active_llm_provider && (
          <div className="mb-6 flex items-start gap-3 p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs">
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5 text-amber-400" />
            <p className="leading-relaxed">
              <strong>LLM API Key Not Detected:</strong> Document upload,
              chunking, embedding, and semantic retrieval are ready. To enable
              grounded answer generation, set{" "}
              <code className="px-1 py-0.5 rounded bg-black/30 font-mono">
                GROQ_API_KEY
              </code>{" "}
              or{" "}
              <code className="px-1 py-0.5 rounded bg-black/30 font-mono">
                GEMINI_API_KEY
              </code>{" "}
              in{" "}
              <code className="px-1 py-0.5 rounded bg-black/30 font-mono">
                backend/.env
              </code>{" "}
              and restart the backend.
            </p>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column: Upload & Document Library */}
          <aside className="lg:col-span-4 space-y-6">
            <DocumentUploadPanel onUploaded={handleUploaded} />
            <DocumentListPanel
              documents={documents}
              loading={docsLoading}
              onRefresh={fetchDocumentsAndHealth}
              onDeleted={handleDeleted}
            />
          </aside>

          {/* Right Column: Filters + Chat Workspace */}
          <section className="lg:col-span-8 flex flex-col gap-5">
            {/* Metadata Filters Bar */}
            <div className="bg-[#0d1624]/80 backdrop-blur-2xl border border-white/10 rounded-3xl p-4 shadow-xl space-y-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2 text-xs font-black uppercase tracking-widest text-slate-300">
                  <Filter className="w-3.5 h-3.5 text-cyan-400" />
                  Evidence Filters
                  {hasActiveFilters && (
                    <span className="px-2 py-0.5 rounded-full bg-cyan-500/20 text-cyan-300 text-[10px]">
                      Active
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  {hasActiveFilters && (
                    <button
                      type="button"
                      onClick={clearFilters}
                      className="text-[11px] font-bold text-slate-400 hover:text-white transition-colors cursor-pointer"
                    >
                      Clear filters
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setShowAdvanced((p) => !p)}
                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-[11px] font-bold text-slate-300 cursor-pointer"
                  >
                    <SlidersHorizontal className="w-3 h-3" />
                    Retrieval
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <select
                  value={filterCompany}
                  onChange={(e) => setFilterCompany(e.target.value)}
                  className="bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-400/60"
                >
                  <option value="" className="bg-[#0d1624]">
                    All Companies
                  </option>
                  {companies.map((c) => (
                    <option key={c} value={c} className="bg-[#0d1624]">
                      {c}
                    </option>
                  ))}
                </select>

                <select
                  value={filterFY}
                  onChange={(e) => setFilterFY(e.target.value)}
                  className="bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-400/60"
                >
                  <option value="" className="bg-[#0d1624]">
                    All Financial Years
                  </option>
                  {financialYears.map((fy) => (
                    <option key={fy} value={fy} className="bg-[#0d1624]">
                      {fy}
                    </option>
                  ))}
                </select>

                <select
                  value={filterDocType}
                  onChange={(e) => setFilterDocType(e.target.value)}
                  className="bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-400/60"
                >
                  <option value="" className="bg-[#0d1624]">
                    All Document Types
                  </option>
                  {(docTypes.length > 0
                    ? docTypes
                    : Object.keys(DOCUMENT_TYPE_LABELS)
                  ).map((dt) => (
                    <option key={dt} value={dt} className="bg-[#0d1624]">
                      {DOCUMENT_TYPE_LABELS[dt as DocumentType] || dt}
                    </option>
                  ))}
                </select>
              </div>

              {showAdvanced && (
                <div className="pt-3 border-t border-white/5 grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div>
                    <div className="flex justify-between mb-1">
                      <span className="text-slate-400 font-semibold">
                        Top-K Passages
                      </span>
                      <span className="font-mono text-cyan-300 font-bold">
                        {topK}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={1}
                      max={12}
                      value={topK}
                      onChange={(e) => setTopK(Number(e.target.value))}
                      className="w-full accent-cyan-500"
                    />
                  </div>
                  <div>
                    <div className="flex justify-between mb-1">
                      <span className="text-slate-400 font-semibold">
                        Similarity Threshold
                      </span>
                      <span className="font-mono text-cyan-300 font-bold">
                        {threshold.toFixed(2)}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={0.85}
                      step={0.05}
                      value={threshold}
                      onChange={(e) => setThreshold(Number(e.target.value))}
                      className="w-full accent-cyan-500"
                    />
                  </div>
                </div>
              )}
            </div>

            {/* Chat Container */}
            <div className="bg-[#0d1624]/80 backdrop-blur-2xl border border-white/10 rounded-3xl shadow-2xl flex flex-col min-h-[580px] overflow-hidden">
              {/* Chat Header */}
              <div className="px-6 py-4 border-b border-white/5 flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <Sparkles className="w-4 h-4 text-cyan-400" />
                  <span className="text-xs font-black uppercase tracking-widest text-white">
                    Research Session
                  </span>
                </div>
                {messages.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setMessages([])}
                    className="flex items-center gap-1.5 text-[11px] font-bold text-slate-400 hover:text-red-300 transition-colors cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Clear chat
                  </button>
                )}
              </div>

              {/* Messages Feed */}
              <div className="flex-1 p-5 sm:p-6 space-y-6 overflow-y-auto max-h-[65vh]">
                {messages.length === 0 ? (
                  <div className="h-full min-h-[340px] flex flex-col items-center justify-center text-center px-4">
                    <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-cyan-500/20 to-indigo-500/20 border border-cyan-400/20 flex items-center justify-center mb-4">
                      <BookOpen className="w-7 h-7 text-cyan-300" />
                    </div>
                    <h2 className="text-xl font-black text-white tracking-tight">
                      Ask Grounded Financial Questions
                    </h2>
                    <p className="text-sm text-slate-400 max-w-md mt-2 leading-relaxed">
                      Every answer is synthesized strictly from your uploaded
                      documents with verifiable page-level citations and
                      similarity scores.
                    </p>

                    <div className="grid grid-cols-1 gap-2.5 mt-7 w-full max-w-xl">
                      {EXAMPLE_QUESTIONS.map((q, idx) => (
                        <button
                          key={idx}
                          type="button"
                          onClick={() => askQuestion(undefined, q)}
                          className="text-left text-xs font-medium text-slate-300 hover:text-white bg-white/[0.03] hover:bg-cyan-500/10 border border-white/10 hover:border-cyan-400/40 rounded-2xl px-4 py-3 transition-all cursor-pointer"
                        >
                          &ldquo;{q}&rdquo;
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <AnimatePresence initial={false}>
                    {messages.map((msg) => (
                      <motion.div
                        key={msg.id}
                        initial={{ opacity: 0, y: 12 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.25 }}
                        className={`flex ${
                          msg.role === "user" ? "justify-end" : "justify-start"
                        }`}
                      >
                        {msg.role === "user" ? (
                          <div className="max-w-[85%] bg-gradient-to-br from-cyan-600/30 to-indigo-600/30 border border-cyan-400/30 rounded-3xl rounded-tr-md px-5 py-3.5 text-sm text-white shadow-lg">
                            <p className="leading-relaxed whitespace-pre-wrap">
                              {msg.content}
                            </p>
                            <span className="block text-[10px] text-cyan-200/60 mt-1.5 text-right">
                              {msg.timestamp}
                            </span>
                          </div>
                        ) : msg.error ? (
                          <div className="max-w-[92%] bg-red-500/10 border border-red-500/30 rounded-3xl rounded-tl-md p-5 text-sm text-red-300 flex items-start gap-3">
                            <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5 text-red-400" />
                            <div>
                              <p className="font-bold text-red-200 text-xs uppercase tracking-widest mb-1">
                                Request Error
                              </p>
                              <p className="text-xs leading-relaxed">
                                {msg.error}
                              </p>
                            </div>
                          </div>
                        ) : (
                          <div className="w-full bg-[#070e17]/90 border border-white/10 rounded-3xl rounded-tl-md p-5 sm:p-6 space-y-4 shadow-xl">
                            {/* Status badges */}
                            <div className="flex items-center justify-between gap-2 flex-wrap border-b border-white/5 pb-3">
                              <div className="flex items-center gap-2 flex-wrap">
                                <span
                                  className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider border ${
                                    msg.response?.sufficient_context
                                      ? "bg-emerald-500/15 border-emerald-500/30 text-emerald-300"
                                      : "bg-amber-500/15 border-amber-500/30 text-amber-300"
                                  }`}
                                >
                                  <ShieldCheck className="w-3 h-3" />
                                  {msg.response?.sufficient_context
                                    ? "Grounded Evidence"
                                    : "Insufficient Context"}
                                </span>
                                {msg.response?.provider && (
                                  <span className="px-2 py-0.5 rounded-full bg-indigo-500/15 border border-indigo-400/25 text-indigo-300 text-[10px] font-mono">
                                    {msg.response.provider}
                                    {msg.response.model
                                      ? ` • ${msg.response.model}`
                                      : ""}
                                  </span>
                                )}
                              </div>
                              <span className="text-[10px] text-slate-500 font-mono">
                                {msg.response
                                  ? `${msg.response.retrieval_time_ms}ms ret • ${msg.response.total_time_ms}ms total`
                                  : msg.timestamp}
                              </span>
                            </div>

                            {/* Answer Body */}
                            <FormattedAnswer
                              text={msg.content}
                              onCitationClick={(idx) =>
                                setActiveCitation({
                                  messageId: msg.id,
                                  index: idx,
                                })
                              }
                            />

                            {/* Citations & Retrieved Chunks */}
                            {msg.response &&
                              msg.response.citations.length > 0 && (
                                <div className="pt-3 border-t border-white/5 space-y-2.5">
                                  <p className="text-[11px] font-black uppercase tracking-widest text-slate-400">
                                    Sources &amp; Retrieved Evidence (
                                    {msg.response.citations.length})
                                  </p>
                                  <div className="grid grid-cols-1 gap-2.5">
                                    {msg.response.citations.map((cit) => {
                                      const matchingChunk =
                                        msg.response?.retrieved_chunks[
                                          cit.citation_index - 1
                                        ];
                                      return (
                                        <CitationCard
                                          key={`${msg.id}-cit-${cit.citation_index}`}
                                          citation={cit}
                                          chunk={matchingChunk}
                                          highlighted={
                                            activeCitation?.messageId ===
                                              msg.id &&
                                            activeCitation.index ===
                                              cit.citation_index
                                          }
                                        />
                                      );
                                    })}
                                  </div>
                                </div>
                              )}

                            {/* Disclaimer */}
                            {msg.response?.disclaimer && (
                              <p className="text-[11px] text-slate-500 italic pt-2 border-t border-white/5">
                                {msg.response.disclaimer}
                              </p>
                            )}
                          </div>
                        )}
                      </motion.div>
                    ))}
                  </AnimatePresence>
                )}

                {sending && (
                  <div className="flex items-center gap-3 p-4 rounded-2xl bg-cyan-500/5 border border-cyan-500/20 text-cyan-300 text-xs font-semibold">
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Searching vector index and generating cited analysis...
                  </div>
                )}

                <div ref={chatEndRef} />
              </div>

              {/* Input Bar */}
              <form
                onSubmit={askQuestion}
                className="p-4 border-t border-white/10 bg-[#070e17]/80"
              >
                <div className="flex items-end gap-3 bg-[#0d1624] border border-white/10 focus-within:border-cyan-400/60 rounded-2xl p-2 transition-colors">
                  <textarea
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        askQuestion();
                      }
                    }}
                    placeholder="Ask about revenue, margins, risks, guidance, or compare indexed filings..."
                    disabled={sending}
                    rows={2}
                    className="flex-1 bg-transparent border-none text-sm text-white placeholder-slate-500 focus:outline-none px-3 py-2 resize-none max-h-32"
                  />
                  <button
                    type="submit"
                    disabled={sending || !question.trim()}
                    className="flex items-center justify-center gap-2 bg-gradient-to-r from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 disabled:from-slate-800 disabled:to-slate-800 disabled:text-slate-500 text-white font-bold text-xs uppercase tracking-wider px-5 py-3 rounded-xl transition-all cursor-pointer disabled:cursor-not-allowed flex-shrink-0"
                  >
                    {sending ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <>
                        <Send className="w-4 h-4" />
                        Ask
                      </>
                    )}
                  </button>
                </div>
              </form>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
