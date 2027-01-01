"""High-level orchestration pipeline for the StockMind.AI Financial RAG subsystem."""

from __future__ import annotations

import hashlib
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from rag.chunker import chunk_pages
from rag.config import RAGConfig, get_rag_config
from rag.document_store import DocumentStore
from rag.embeddings import EmbeddingProvider, SentenceTransformerEmbeddingProvider
from rag.generator import FINANCIAL_DISCLAIMER, GroundedAnswerGenerator
from rag.llm_provider import (
    LLMProvider,
    get_llm_provider,
    is_gemini_configured,
    is_groq_configured,
)
from rag.models import (
    ConversationMessage,
    DeleteDocumentResponse,
    DocumentDetail,
    DocumentListResponse,
    DocumentMetadata,
    DocumentType,
    RAGChatResponse,
    RAGHealthResponse,
    RetrievalResult,
    UploadResponse,
)
from rag.pdf_processor import extract_pdf_pages
from rag.retriever import BaseReranker, BaseSparseRetriever, FinancialRetriever
from rag.vector_store import ChromaVectorStore, VectorStore

logger = logging.getLogger("stockmind.rag.pipeline")


def sanitize_filename(filename: str) -> str:
    """Strip path traversal components and unsafe characters from uploaded filenames."""
    base = Path(filename or "document.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not cleaned:
        cleaned = "document.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:160]


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class RAGPipeline:
    """
    End-to-end Financial RAG pipeline that can run inside FastAPI or standalone via CLI.

    All heavy dependencies (embedding model, LLM provider) support dependency injection
    for deterministic unit testing.
    """

    def __init__(
        self,
        config: Optional[RAGConfig] = None,
        document_store: Optional[DocumentStore] = None,
        vector_store: Optional[VectorStore] = None,
        embedding_provider: Optional[EmbeddingProvider] = None,
        llm_provider: Optional[LLMProvider] = None,
        reranker: Optional[BaseReranker] = None,
        sparse_retriever: Optional[BaseSparseRetriever] = None,
    ):
        self.config = config or get_rag_config()
        self.config.ensure_directories()

        self.document_store = document_store or DocumentStore(self.config.metadata_db_path)
        self.vector_store = vector_store or ChromaVectorStore(
            persist_directory=self.config.chroma_persist_dir,
            collection_name=self.config.chroma_collection_name,
        )
        self.embedding_provider = embedding_provider or SentenceTransformerEmbeddingProvider(
            model_name=self.config.embedding_model,
            batch_size=self.config.embedding_batch_size,
            query_prefix=self.config.bge_query_prefix,
        )
        self._explicit_llm_provider = llm_provider
        self.retriever = FinancialRetriever(
            embedding_provider=self.embedding_provider,
            vector_store=self.vector_store,
            default_top_k=self.config.top_k,
            default_similarity_threshold=self.config.similarity_threshold,
            min_evidence_chunks=self.config.min_evidence_chunks,
            reranker=reranker,
            sparse_retriever=sparse_retriever,
        )

    def _resolve_llm_provider(self) -> Optional[LLMProvider]:
        if self._explicit_llm_provider is not None:
            return self._explicit_llm_provider
        return get_llm_provider(
            preference=self.config.llm_provider,
            groq_model=self.config.groq_model,
            gemini_model=self.config.gemini_model,
        )

    def ingest_pdf_bytes(
        self,
        pdf_bytes: bytes,
        filename: str,
        company: str,
        financial_year: str,
        doc_type: DocumentType = DocumentType.OTHER,
        title: Optional[str] = None,
        ticker: Optional[str] = None,
        source_url: Optional[str] = None,
        replace_existing: bool = False,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
    ) -> UploadResponse:
        """
        Validate, deduplicate, extract, clean, chunk, embed, and persist a PDF document.
        """
        if not pdf_bytes:
            raise ValueError("Uploaded file is empty.")
        if len(pdf_bytes) > self.config.max_upload_size_bytes:
            raise ValueError(
                f"File exceeds maximum allowed size of {self.config.max_upload_size_mb} MB."
            )
        if not pdf_bytes.startswith(b"%PDF-"):
            raise ValueError("Uploaded file is not a valid PDF (missing %PDF- signature).")

        safe_name = sanitize_filename(filename)
        content_hash = compute_sha256(pdf_bytes)
        clean_company = company.strip()
        clean_fy = financial_year.strip()
        clean_ticker = ticker.strip().upper() if ticker and ticker.strip() else None
        clean_title = (title.strip() if title and title.strip() else Path(safe_name).stem.replace("_", " "))
        clean_url = source_url.strip() if source_url and source_url.strip() else None

        existing = self.document_store.find_by_hash(content_hash)
        replaced_existing = False
        if existing is not None:
            if not replace_existing:
                logger.info(
                    "Duplicate PDF detected (hash=%s, existing_id=%s).",
                    content_hash[:12],
                    existing.document_id,
                )
                return UploadResponse(
                    document=existing,
                    duplicate_detected=True,
                    replaced_existing=False,
                    message=(
                        f"Duplicate document detected: '{existing.title}' is already indexed "
                        f"(document_id={existing.document_id}). Pass replace_existing=true to re-index."
                    ),
                )
            # Replace existing document cleanly
            logger.info("Replacing existing duplicate document_id=%s.", existing.document_id)
            self.delete_document(existing.document_id)
            document_id = existing.document_id
            replaced_existing = True
        else:
            document_id = uuid.uuid4().hex

        # Extract & clean pages with PyMuPDF
        extraction = extract_pdf_pages(
            pdf_bytes,
            min_chars_per_page=self.config.min_extracted_chars_per_page,
            min_total_chars=self.config.min_total_extracted_chars,
        )

        # Persist raw PDF safely using generated document_id (prevents path traversal/overwrite)
        stored_pdf_path = self.config.upload_dir / f"{document_id}.pdf"
        stored_pdf_path.write_bytes(pdf_bytes)

        now = _utc_now_iso()
        doc_meta = DocumentMetadata(
            document_id=document_id,
            content_hash=content_hash,
            filename=safe_name,
            title=clean_title,
            company=clean_company,
            ticker=clean_ticker,
            financial_year=clean_fy,
            doc_type=doc_type,
            source_url=clean_url,
            page_count=extraction.page_count,
            chunk_count=0,
            file_size_bytes=len(pdf_bytes),
            storage_path=str(stored_pdf_path),
            status="processing",
            warnings=extraction.warnings,
            created_at=now,
            updated_at=now,
        )

        eff_chunk_size = chunk_size if chunk_size is not None else self.config.chunk_size
        eff_chunk_overlap = (
            chunk_overlap if chunk_overlap is not None else self.config.chunk_overlap
        )

        chunks = chunk_pages(
            pages=extraction.pages,
            metadata=doc_meta,
            chunk_size=eff_chunk_size,
            chunk_overlap=eff_chunk_overlap,
        )
        if not chunks:
            stored_pdf_path.unlink(missing_ok=True)
            raise ValueError("No text chunks could be generated from this PDF.")

        logger.info(
            "Embedding %d chunk(s) for '%s' (%s, %s)...",
            len(chunks),
            clean_title,
            clean_company,
            clean_fy,
        )
        try:
            embeddings = self.embedding_provider.embed_documents([c.text for c in chunks])
            self.vector_store.upsert_chunks(chunks, embeddings)
        except Exception:
            stored_pdf_path.unlink(missing_ok=True)
            self.vector_store.delete_by_document_id(document_id)
            raise

        doc_meta.chunk_count = len(chunks)
        doc_meta.status = "indexed"
        saved = self.document_store.save_document(doc_meta)

        logger.info(
            "Indexed document_id=%s | pages=%d chunks=%d",
            saved.document_id,
            saved.page_count,
            saved.chunk_count,
        )

        msg = (
            f"Successfully {'re-indexed' if replaced_existing else 'indexed'} "
            f"'{saved.title}' ({saved.page_count} pages, {saved.chunk_count} chunks)."
        )
        if saved.warnings:
            msg += f" Warnings: {'; '.join(saved.warnings)}"

        return UploadResponse(
            document=saved,
            duplicate_detected=False,
            replaced_existing=replaced_existing,
            message=msg,
        )

    def ingest_pdf_file(self, file_path: Path, **kwargs) -> UploadResponse:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")
        pdf_bytes = path.read_bytes()
        kwargs.setdefault("filename", path.name)
        return self.ingest_pdf_bytes(pdf_bytes=pdf_bytes, **kwargs)

    def retrieve(
        self,
        question: str,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        company: Optional[str] = None,
        ticker: Optional[str] = None,
        financial_year: Optional[str] = None,
        doc_type: Optional[str] = None,
        document_ids: Optional[Sequence[str]] = None,
    ) -> RetrievalResult:
        """Execute retrieval independently of generation."""
        return self.retriever.retrieve(
            query=question,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            company=company,
            ticker=ticker,
            financial_year=financial_year,
            doc_type=doc_type,
            document_ids=document_ids,
        )

    def answer_question(
        self,
        question: str,
        company: Optional[str] = None,
        ticker: Optional[str] = None,
        financial_year: Optional[str] = None,
        doc_type: Optional[DocumentType] = None,
        document_ids: Optional[Sequence[str]] = None,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        conversation_history: Optional[List[ConversationMessage]] = None,
    ) -> RAGChatResponse:
        """Run full RAG pipeline: retrieve evidence -> generate cited grounded answer."""
        t0 = time.perf_counter()

        retrieval = self.retrieve(
            question=question,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            company=company,
            ticker=ticker,
            financial_year=financial_year,
            doc_type=doc_type.value if doc_type else None,
            document_ids=document_ids,
        )
        t_retrieval = time.perf_counter()

        generator = GroundedAnswerGenerator(
            llm_provider=self._resolve_llm_provider(),
            temperature=self.config.llm_temperature,
            max_tokens=self.config.llm_max_tokens,
        )
        gen_output = generator.generate_answer(
            question=question,
            retrieval=retrieval,
            conversation_history=conversation_history,
        )
        t_gen = time.perf_counter()

        return RAGChatResponse(
            answer=str(gen_output["answer"]),
            citations=gen_output["citations"],  # type: ignore[arg-type]
            retrieved_chunks=retrieval.chunks,
            sufficient_context=retrieval.sufficient_context,
            insufficient_reason=retrieval.insufficient_reason,
            disclaimer=FINANCIAL_DISCLAIMER,
            provider=gen_output.get("provider"),  # type: ignore[arg-type]
            model=gen_output.get("model"),  # type: ignore[arg-type]
            filters_applied=retrieval.filters_applied,
            retrieval_time_ms=round((t_retrieval - t0) * 1000, 2),
            generation_time_ms=round((t_gen - t_retrieval) * 1000, 2),
            total_time_ms=round((t_gen - t0) * 1000, 2),
        )

    def list_documents(
        self,
        company: Optional[str] = None,
        ticker: Optional[str] = None,
        financial_year: Optional[str] = None,
        doc_type: Optional[str] = None,
    ) -> DocumentListResponse:
        docs = self.document_store.list_documents(
            company=company,
            ticker=ticker,
            financial_year=financial_year,
            doc_type=doc_type,
        )
        facets = self.document_store.get_facets()
        return DocumentListResponse(
            documents=docs,
            total=len(docs),
            companies=facets["companies"],
            financial_years=facets["financial_years"],
            doc_types=facets["doc_types"],
        )

    def get_document_detail(
        self, document_id: str, chunk_limit: int = 5
    ) -> Optional[DocumentDetail]:
        doc = self.document_store.get_document(document_id)
        if not doc:
            return None
        chunks = self.vector_store.get_document_chunks(document_id, limit=chunk_limit)
        return DocumentDetail(document=doc, sample_chunks=chunks)

    def update_document_metadata(
        self, document_id: str, updates: Dict[str, object]
    ) -> Optional[DocumentMetadata]:
        clean_updates: Dict[str, object] = {}
        for k, v in updates.items():
            if v is None:
                continue
            if k == "ticker" and isinstance(v, str):
                clean_updates[k] = v.strip().upper()
            elif isinstance(v, str):
                clean_updates[k] = v.strip()
            else:
                clean_updates[k] = v

        updated_doc = self.document_store.update_metadata(document_id, clean_updates)
        if not updated_doc:
            return None
        self.vector_store.update_document_metadata(document_id, clean_updates)
        return updated_doc

    def delete_document(self, document_id: str) -> DeleteDocumentResponse:
        doc = self.document_store.get_document(document_id)
        chunks_deleted = self.vector_store.delete_by_document_id(document_id)
        deleted_row = self.document_store.delete_document(document_id)

        if doc and doc.storage_path:
            try:
                Path(doc.storage_path).unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Could not delete stored PDF '%s': %s", doc.storage_path, exc)

        if not deleted_row and chunks_deleted == 0:
            return DeleteDocumentResponse(
                document_id=document_id,
                deleted=False,
                chunks_deleted=0,
                message=f"Document '{document_id}' was not found.",
            )

        logger.info("Deleted document_id=%s (%d chunks).", document_id, chunks_deleted)
        return DeleteDocumentResponse(
            document_id=document_id,
            deleted=True,
            chunks_deleted=chunks_deleted,
            message=f"Deleted document '{doc.title if doc else document_id}' and {chunks_deleted} indexed chunks.",
        )

    def health_check(self) -> RAGHealthResponse:
        vector_ok = self.vector_store.health_check()
        meta_ok = self.document_store.health_check()
        doc_count = self.document_store.count_documents() if meta_ok else 0
        chunk_count = self.vector_store.count() if vector_ok else 0

        groq_ok = is_groq_configured()
        gemini_ok = is_gemini_configured()
        active_llm = self._resolve_llm_provider()

        notes: List[str] = []
        if not active_llm:
            notes.append(
                "No LLM API key configured (set GROQ_API_KEY or GEMINI_API_KEY in backend/.env). "
                "Ingestion and retrieval work without an LLM key; generation requires one."
            )
        if not self.embedding_provider.is_loaded:
            notes.append(
                f"Embedding model '{self.embedding_provider.model_name}' will load lazily on first upload or query."
            )

        overall_status = "ok" if (vector_ok and meta_ok) else "degraded"

        return RAGHealthResponse(
            status=overall_status,
            vector_store_ok=vector_ok,
            metadata_store_ok=meta_ok,
            embedding_model=self.embedding_provider.model_name,
            embedding_model_loaded=self.embedding_provider.is_loaded,
            llm_provider_preference=self.config.llm_provider,
            groq_configured=groq_ok,
            gemini_configured=gemini_ok,
            active_llm_provider=active_llm.provider_name if active_llm else None,
            document_count=doc_count,
            chunk_count=chunk_count,
            collection_name=self.config.chroma_collection_name,
            persist_directory=str(self.config.chroma_persist_dir),
            similarity_threshold=self.config.similarity_threshold,
            top_k=self.config.top_k,
            chunk_size=self.config.chunk_size,
            chunk_overlap=self.config.chunk_overlap,
            notes=notes,
        )
