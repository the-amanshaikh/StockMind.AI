export type DocumentType =
  | "annual_report"
  | "financial_statement"
  | "investor_presentation"
  | "financial_announcement"
  | "earnings_transcript"
  | "other";

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  annual_report: "Annual Report",
  financial_statement: "Financial Statement",
  investor_presentation: "Investor Presentation",
  financial_announcement: "Financial Announcement",
  earnings_transcript: "Earnings Transcript",
  other: "Other",
};

export interface DocumentMetadata {
  document_id: string;
  content_hash: string;
  filename: string;
  title: string;
  company: string;
  ticker: string | null;
  financial_year: string;
  doc_type: DocumentType;
  source_url: string | null;
  page_count: number;
  chunk_count: number;
  file_size_bytes: number;
  storage_path: string | null;
  status: string;
  warnings: string[];
  created_at: string;
  updated_at: string;
}

export interface DocumentChunk {
  chunk_id: string;
  document_id: string;
  chunk_index: number;
  text: string;
  page_number: number;
  page_numbers: number[];
  company: string;
  ticker: string | null;
  financial_year: string;
  doc_type: string;
  title: string;
  source_url: string | null;
  filename: string;
  char_start: number;
  char_end: number;
}

export interface DocumentDetail {
  document: DocumentMetadata;
  sample_chunks: DocumentChunk[];
}

export interface DocumentListResponse {
  documents: DocumentMetadata[];
  total: number;
  companies: string[];
  financial_years: string[];
  doc_types: string[];
}

export interface UploadResponse {
  document: DocumentMetadata;
  duplicate_detected: boolean;
  replaced_existing: boolean;
  message: string;
}

export interface RetrievedChunk {
  chunk_id: string;
  document_id: string;
  text: string;
  score: number;
  rerank_score: number | null;
  page_number: number;
  page_numbers: number[];
  chunk_index: number;
  title: string;
  filename: string;
  company: string;
  ticker: string | null;
  financial_year: string;
  doc_type: string;
  source_url: string | null;
}

export interface Citation {
  citation_index: number;
  document_id: string;
  title: string;
  filename: string;
  company: string;
  ticker: string | null;
  financial_year: string;
  doc_type: string;
  page_number: number;
  score: number;
  excerpt: string;
  source_url: string | null;
}

export interface RAGChatResponse {
  answer: string;
  citations: Citation[];
  retrieved_chunks: RetrievedChunk[];
  sufficient_context: boolean;
  insufficient_reason: string | null;
  disclaimer: string;
  provider: string | null;
  model: string | null;
  filters_applied: Record<string, unknown>;
  retrieval_time_ms: number;
  generation_time_ms: number;
  total_time_ms: number;
}

export interface RAGHealthResponse {
  status: string;
  vector_store_ok: boolean;
  metadata_store_ok: boolean;
  embedding_model: string;
  embedding_model_loaded: boolean;
  llm_provider_preference: string;
  groq_configured: boolean;
  gemini_configured: boolean;
  active_llm_provider: string | null;
  document_count: number;
  chunk_count: number;
  collection_name: string;
  persist_directory: string;
  similarity_threshold: number;
  top_k: number;
  chunk_size: number;
  chunk_overlap: number;
  notes: string[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: RAGChatResponse;
  error?: string;
  timestamp: string;
}
