"use client";

import { useRef, useState } from "react";
import axios from "axios";
import { AlertCircle, CheckCircle2, FileUp, Loader2, Upload } from "lucide-react";
import {
  DOCUMENT_TYPE_LABELS,
  DocumentType,
  UploadResponse,
} from "@/types/rag";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface DocumentUploadPanelProps {
  onUploaded: (resp: UploadResponse) => void;
}

export default function DocumentUploadPanel({
  onUploaded,
}: DocumentUploadPanelProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [company, setCompany] = useState("");
  const [ticker, setTicker] = useState("");
  const [financialYear, setFinancialYear] = useState("FY2025");
  const [docType, setDocType] = useState<DocumentType>("annual_report");
  const [title, setTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [replaceExisting, setReplaceExisting] = useState(false);
  const [dragActive, setDragActive] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{
    type: "success" | "warning" | "error";
    text: string;
  } | null>(null);

  const handleFileSelect = (selected: File | null) => {
    if (!selected) return;
    if (!selected.name.toLowerCase().endsWith(".pdf")) {
      setStatusMsg({
        type: "error",
        text: "Please select a PDF (.pdf) document.",
      });
      return;
    }
    setFile(selected);
    setStatusMsg(null);
    if (!title.trim()) {
      setTitle(selected.name.replace(/\.pdf$/i, "").replace(/[_-]+/g, " "));
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !company.trim() || !financialYear.trim()) {
      setStatusMsg({
        type: "error",
        text: "Please provide a PDF file, company name, and financial year.",
      });
      return;
    }

    setUploading(true);
    setStatusMsg(null);

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("company", company.trim());
      formData.append("financial_year", financialYear.trim());
      formData.append("doc_type", docType);
      if (ticker.trim()) formData.append("ticker", ticker.trim().toUpperCase());
      if (title.trim()) formData.append("title", title.trim());
      if (sourceUrl.trim()) formData.append("source_url", sourceUrl.trim());
      formData.append("replace_existing", String(replaceExisting));

      const res = await axios.post<UploadResponse>(
        `${API_URL}/api/rag/upload`,
        formData,
        { headers: { "Content-Type": "multipart/form-data" } }
      );

      setStatusMsg({
        type: res.data.duplicate_detected ? "warning" : "success",
        text: res.data.message,
      });
      onUploaded(res.data);

      if (!res.data.duplicate_detected) {
        setFile(null);
        setTitle("");
        setSourceUrl("");
        if (fileInputRef.current) fileInputRef.current.value = "";
      }
    } catch (err: unknown) {
      const detail =
        axios.isAxiosError(err) && err.response?.data?.detail
          ? String(err.response.data.detail)
          : "Upload failed. Ensure the FastAPI backend is running.";
      setStatusMsg({ type: "error", text: detail });
    } finally {
      setUploading(false);
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="bg-[#0d1624]/80 backdrop-blur-2xl border border-white/10 rounded-3xl p-5 space-y-4 shadow-xl"
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-cyan-500/15 border border-cyan-400/20 text-cyan-300">
            <FileUp className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-black uppercase tracking-wider text-white">
              Index Financial PDF
            </h3>
            <p className="text-[11px] text-slate-400">
              Annual reports, statements, presentations & filings
            </p>
          </div>
        </div>
      </div>

      {/* Drag & drop area */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          const dropped = e.dataTransfer.files?.[0];
          if (dropped) handleFileSelect(dropped);
        }}
        onClick={() => fileInputRef.current?.click()}
        className={`cursor-pointer border-2 border-dashed rounded-2xl p-4 text-center transition-all ${
          dragActive
            ? "border-cyan-400 bg-cyan-500/10"
            : file
            ? "border-emerald-500/40 bg-emerald-500/5"
            : "border-white/15 hover:border-cyan-500/40 bg-white/[0.02]"
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept="application/pdf,.pdf"
          className="hidden"
          onChange={(e) => handleFileSelect(e.target.files?.[0] || null)}
        />
        <Upload className="w-5 h-5 mx-auto mb-1.5 text-cyan-400" />
        {file ? (
          <div className="text-xs">
            <p className="font-bold text-emerald-300 truncate">{file.name}</p>
            <p className="text-slate-400 mt-0.5">
              {(file.size / (1024 * 1024)).toFixed(2)} MB — click to change
            </p>
          </div>
        ) : (
          <div className="text-xs text-slate-400">
            <span className="font-bold text-cyan-300">Click to browse</span> or
            drag & drop a PDF (max 25 MB)
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label className="block text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
            Company *
          </label>
          <input
            type="text"
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            placeholder="e.g. TCS"
            required
            className="w-full bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-600 focus:outline-none focus:border-cyan-400/60"
          />
        </div>
        <div>
          <label className="block text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
            Ticker
          </label>
          <input
            type="text"
            value={ticker}
            onChange={(e) => setTicker(e.target.value.toUpperCase())}
            placeholder="e.g. TCS.NS"
            className="w-full bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-600 uppercase font-mono focus:outline-none focus:border-cyan-400/60"
          />
        </div>
        <div>
          <label className="block text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
            Financial Year *
          </label>
          <input
            type="text"
            value={financialYear}
            onChange={(e) => setFinancialYear(e.target.value)}
            placeholder="e.g. FY2025"
            required
            className="w-full bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-600 focus:outline-none focus:border-cyan-400/60"
          />
        </div>
        <div>
          <label className="block text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
            Document Type
          </label>
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value as DocumentType)}
            className="w-full bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-400/60"
          >
            {Object.entries(DOCUMENT_TYPE_LABELS).map(([val, label]) => (
              <option key={val} value={val} className="bg-[#0d1624]">
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div>
        <label className="block text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
          Document Title
        </label>
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="e.g. TCS Integrated Annual Report FY2025"
          className="w-full bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-600 focus:outline-none focus:border-cyan-400/60"
        />
      </div>

      <div>
        <label className="block text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-1">
          Source URL (Optional)
        </label>
        <input
          type="url"
          value={sourceUrl}
          onChange={(e) => setSourceUrl(e.target.value)}
          placeholder="https://..."
          className="w-full bg-[#070e17] border border-white/10 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-600 focus:outline-none focus:border-cyan-400/60"
        />
      </div>

      <label className="flex items-center gap-2 text-xs text-slate-400 cursor-pointer select-none">
        <input
          type="checkbox"
          checked={replaceExisting}
          onChange={(e) => setReplaceExisting(e.target.checked)}
          className="rounded border-white/20 bg-[#070e17] text-cyan-500 focus:ring-cyan-500/40"
        />
        Replace existing document if duplicate PDF hash is found
      </label>

      {statusMsg && (
        <div
          className={`flex items-start gap-2 rounded-xl p-3 text-xs border ${
            statusMsg.type === "success"
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
              : statusMsg.type === "warning"
              ? "bg-amber-500/10 border-amber-500/30 text-amber-300"
              : "bg-red-500/10 border-red-500/30 text-red-300"
          }`}
        >
          {statusMsg.type === "success" ? (
            <CheckCircle2 className="w-4 h-4 flex-shrink-0 mt-0.5" />
          ) : (
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
          )}
          <span className="leading-relaxed">{statusMsg.text}</span>
        </div>
      )}

      <button
        type="submit"
        disabled={uploading || !file}
        className="w-full flex items-center justify-center gap-2 bg-gradient-to-r from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 disabled:from-slate-800 disabled:to-slate-800 disabled:text-slate-500 text-white font-bold text-xs uppercase tracking-widest py-3 rounded-xl transition-all shadow-[0_0_20px_rgba(6,182,212,0.25)] cursor-pointer disabled:cursor-not-allowed"
      >
        {uploading ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            Extracting & Embedding...
          </>
        ) : (
          <>
            <FileUp className="w-4 h-4" />
            Upload & Index PDF
          </>
        )}
      </button>
    </form>
  );
}
