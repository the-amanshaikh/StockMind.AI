"""Pydantic models for the Financial RAG subsystem and REST API."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class DocumentType(str, Enum):
    ANNUAL_REPORT = "annual_report"
    FINANCIAL_STATEMENT = "financial_statement"
    INVESTOR_PRESENTATION = "investor_presentation"
    FINANCIAL_ANNOUNCEMENT = "financial_announcement"
    EARNINGS_TRANSCRIPT = "earnings_transcript"
    OTHER = "other"


class DocumentMetadata(BaseModel):
    """Metadata stored for each indexed financial document."""

    document_id: str
    content_hash: str
    filename: str
    title: str
    company: str
    ticker: Optional[str] = None
    financial_year: str
    doc_type: DocumentType = DocumentType.OTHER
    source_url: Optional[str] = None
    page_count: int = 0
    chunk_count: int = 0
    file_size_bytes: int = 0
    storage_path: Optional[str] = None
    status: str = "indexed"
    warnings: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ExtractedPage(BaseModel):
    """Cleaned text extracted from a single PDF page."""

    page_number: int = Field(..., ge=1)
    text: str
    char_count: int = 0
    raw_char_count: int = 0
    image_count: int = 0
    likely_scanned: bool = False


class DocumentChunk(BaseModel):
    """A single chunk of document text with full page-level provenance."""

    chunk_id: str
    document_id: str
    chunk_index: int = Field(..., ge=0)
    text: str
    page_number: int = Field(..., ge=1)
    page_numbers: List[int] = Field(default_factory=list)
    company: str
    ticker: Optional[str] = None
    financial_year: str
    doc_type: str
    title: str
    source_url: Optional[str] = None
    filename: str
    char_start: int = 0
    char_end: int = 0


class RetrievedChunk(BaseModel):
    """A chunk returned by the retriever with its similarity score."""

    chunk_id: str
    document_id: str
    text: str
    score: float = Field(..., description="Cosine similarity score in [0, 1].")
    rerank_score: Optional[float] = None
    page_number: int = Field(..., ge=1)
    page_numbers: List[int] = Field(default_factory=list)
    chunk_index: int = 0
    title: str
    filename: str
    company: str
    ticker: Optional[str] = None
    financial_year: str
    doc_type: str
    source_url: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    """Output of the retrieval stage, independent of LLM generation."""

    query: str
    chunks: List[RetrievedChunk] = Field(default_factory=list)
    total_candidates: int = 0
    filtered_out_by_threshold: int = 0
    sufficient_context: bool = False
    insufficient_reason: Optional[str] = None
    filters_applied: Dict[str, Any] = Field(default_factory=dict)
    top_k: int = 5
    similarity_threshold: float = 0.25


class Citation(BaseModel):
    """Verified citation referencing a retrieved document and page."""

    citation_index: int = Field(..., ge=1)
    document_id: str
    title: str
    filename: str
    company: str
    ticker: Optional[str] = None
    financial_year: str
    doc_type: str
    page_number: int
    score: float
    excerpt: str
    source_url: Optional[str] = None


class ConversationMessage(BaseModel):
    """Single message in optional RAG multi-turn history."""

    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class RAGChatRequest(BaseModel):
    """Request payload for POST /api/rag/chat."""

    question: str = Field(..., min_length=2, max_length=2000)
    company: Optional[str] = Field(default=None, max_length=120)
    ticker: Optional[str] = Field(default=None, max_length=32)
    financial_year: Optional[str] = Field(default=None, max_length=32)
    doc_type: Optional[DocumentType] = None
    document_ids: Optional[List[str]] = None
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    similarity_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    conversation_history: List[ConversationMessage] = Field(default_factory=list)

    @field_validator("question")
    @classmethod
    def strip_question(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Question must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("company", "ticker", "financial_year")
    @classmethod
    def normalize_optional_str(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned if cleaned else None


class RAGChatResponse(BaseModel):
    """Response payload for POST /api/rag/chat."""

    answer: str
    citations: List[Citation] = Field(default_factory=list)
    retrieved_chunks: List[RetrievedChunk] = Field(default_factory=list)
    sufficient_context: bool
    insufficient_reason: Optional[str] = None
    disclaimer: str
    provider: Optional[str] = None
    model: Optional[str] = None
    filters_applied: Dict[str, Any] = Field(default_factory=dict)
    retrieval_time_ms: float = 0.0
    generation_time_ms: float = 0.0
    total_time_ms: float = 0.0


class UploadResponse(BaseModel):
    """Response payload for POST /api/rag/upload."""

    document: DocumentMetadata
    duplicate_detected: bool = False
    replaced_existing: bool = False
    message: str


class DocumentListResponse(BaseModel):
    """Response payload for GET /api/rag/documents."""

    documents: List[DocumentMetadata] = Field(default_factory=list)
    total: int = 0
    companies: List[str] = Field(default_factory=list)
    financial_years: List[str] = Field(default_factory=list)
    doc_types: List[str] = Field(default_factory=list)


class DocumentDetail(BaseModel):
    """Response payload for GET /api/rag/documents/{document_id}."""

    document: DocumentMetadata
    sample_chunks: List[DocumentChunk] = Field(default_factory=list)


class RAGUpdateMetadataRequest(BaseModel):
    """Request payload for PATCH /api/rag/documents/{document_id}."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=250)
    company: Optional[str] = Field(default=None, min_length=1, max_length=120)
    ticker: Optional[str] = Field(default=None, max_length=32)
    financial_year: Optional[str] = Field(default=None, min_length=2, max_length=32)
    doc_type: Optional[DocumentType] = None
    source_url: Optional[str] = Field(default=None, max_length=1000)


class DeleteDocumentResponse(BaseModel):
    """Response payload for DELETE /api/rag/documents/{document_id}."""

    document_id: str
    deleted: bool
    chunks_deleted: int = 0
    message: str


class RAGHealthResponse(BaseModel):
    """Response payload for GET /api/rag/health."""

    status: str
    vector_store_ok: bool
    metadata_store_ok: bool
    embedding_model: str
    embedding_model_loaded: bool
    llm_provider_preference: str
    groq_configured: bool
    gemini_configured: bool
    active_llm_provider: Optional[str] = None
    document_count: int = 0
    chunk_count: int = 0
    collection_name: str
    persist_directory: str
    similarity_threshold: float
    top_k: int
    chunk_size: int
    chunk_overlap: int
    notes: List[str] = Field(default_factory=list)
