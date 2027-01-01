"""FastAPI router exposing the StockMind.AI Financial RAG REST API."""

from __future__ import annotations

import logging
import threading
from typing import Optional
from urllib.parse import urlparse

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)

from rag.llm_provider import LLMProviderError
from rag.models import (
    DeleteDocumentResponse,
    DocumentDetail,
    DocumentListResponse,
    DocumentMetadata,
    DocumentType,
    RAGChatRequest,
    RAGChatResponse,
    RAGHealthResponse,
    RAGUpdateMetadataRequest,
    UploadResponse,
)
from rag.pdf_processor import (
    EmptyDocumentError,
    EncryptedPDFError,
    PDFExtractionError,
    ScannedPDFError,
)
from rag.pipeline import RAGPipeline

logger = logging.getLogger("stockmind.rag.router")

router = APIRouter(prefix="/api/rag", tags=["Financial RAG"])

_ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}

_pipeline_lock = threading.Lock()
_default_pipeline: Optional[RAGPipeline] = None


def get_rag_pipeline() -> RAGPipeline:
    """FastAPI dependency returning a lazily initialized singleton RAGPipeline."""
    global _default_pipeline
    if _default_pipeline is None:
        with _pipeline_lock:
            if _default_pipeline is None:
                _default_pipeline = RAGPipeline()
    return _default_pipeline


def _validate_source_url(url: Optional[str]) -> Optional[str]:
    if not url or not url.strip():
        return None
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="source_url must be a valid http:// or https:// URL.",
        )
    return cleaned


@router.get("/health", response_model=RAGHealthResponse)
def rag_health(pipeline: RAGPipeline = Depends(get_rag_pipeline)) -> RAGHealthResponse:
    """Report health status of the RAG vector store, metadata DB, embeddings, and LLM."""
    try:
        return pipeline.health_check()
    except Exception as exc:
        logger.exception("RAG health check failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG health check failed: {exc}",
        ) from exc


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(..., description="Financial PDF document to index."),
    company: str = Form(..., min_length=1, max_length=120),
    financial_year: str = Form(..., min_length=2, max_length=32),
    doc_type: DocumentType = Form(DocumentType.ANNUAL_REPORT),
    title: Optional[str] = Form(None, max_length=250),
    ticker: Optional[str] = Form(None, max_length=32),
    source_url: Optional[str] = Form(None, max_length=1000),
    replace_existing: bool = Form(False),
    chunk_size: Optional[int] = Form(None, ge=100, le=8000),
    chunk_overlap: Optional[int] = Form(None, ge=0, le=4000),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> UploadResponse:
    """Upload, validate, chunk, embed, and persistently index a financial PDF document."""
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    if file.content_type and file.content_type.lower() not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{file.content_type}'. Please upload a PDF file.",
        )

    validated_url = _validate_source_url(source_url)

    if chunk_size is not None and chunk_overlap is not None and chunk_overlap >= chunk_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="chunk_overlap must be smaller than chunk_size.",
        )

    # Read with upper bound to prevent memory exhaustion on oversized uploads
    max_bytes = pipeline.config.max_upload_size_bytes
    chunks_read = bytearray()
    while True:
        part = await file.read(1024 * 1024)
        if not part:
            break
        chunks_read.extend(part)
        if len(chunks_read) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the maximum allowed upload size of {pipeline.config.max_upload_size_mb} MB.",
            )

    pdf_bytes = bytes(chunks_read)
    if not pdf_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file: missing %PDF- header signature.",
        )

    try:
        return pipeline.ingest_pdf_bytes(
            pdf_bytes=pdf_bytes,
            filename=filename,
            company=company,
            financial_year=financial_year,
            doc_type=doc_type,
            title=title,
            ticker=ticker,
            source_url=validated_url,
            replace_existing=replace_existing,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    except (ScannedPDFError, EncryptedPDFError, EmptyDocumentError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except PDFExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("Failed to ingest uploaded PDF '%s'", filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index PDF document: {exc}",
        ) from exc


@router.get("/documents", response_model=DocumentListResponse)
def list_documents(
    company: Optional[str] = Query(None, max_length=120),
    ticker: Optional[str] = Query(None, max_length=32),
    financial_year: Optional[str] = Query(None, max_length=32),
    doc_type: Optional[DocumentType] = Query(None),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> DocumentListResponse:
    """List indexed financial documents with optional metadata filters and facet options."""
    try:
        return pipeline.list_documents(
            company=company,
            ticker=ticker,
            financial_year=financial_year,
            doc_type=doc_type.value if doc_type else None,
        )
    except Exception as exc:
        logger.exception("Failed to list RAG documents")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list indexed documents: {exc}",
        ) from exc


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: str,
    chunk_limit: int = Query(5, ge=0, le=50),
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> DocumentDetail:
    """Fetch metadata and a preview of indexed chunks for a specific document."""
    detail = pipeline.get_document_detail(document_id, chunk_limit=chunk_limit)
    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )
    return detail


@router.patch("/documents/{document_id}", response_model=DocumentMetadata)
def update_document_metadata(
    document_id: str,
    payload: RAGUpdateMetadataRequest,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> DocumentMetadata:
    """Update document metadata in both the SQLite registry and ChromaDB chunks."""
    updates = payload.model_dump(exclude_unset=True)
    if "source_url" in updates and updates["source_url"] is not None:
        updates["source_url"] = _validate_source_url(updates["source_url"])

    updated = pipeline.update_document_metadata(document_id, updates)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )
    return updated


@router.delete("/documents/{document_id}", response_model=DeleteDocumentResponse)
def delete_document(
    document_id: str,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> DeleteDocumentResponse:
    """Delete a document from the vector store, metadata registry, and local upload cache."""
    result = pipeline.delete_document(document_id)
    if not result.deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=result.message,
        )
    return result


@router.post("/chat", response_model=RAGChatResponse)
def rag_chat(
    req: RAGChatRequest,
    pipeline: RAGPipeline = Depends(get_rag_pipeline),
) -> RAGChatResponse:
    """Answer a financial research question grounded strictly in indexed documents."""
    try:
        return pipeline.answer_question(
            question=req.question,
            company=req.company,
            ticker=req.ticker,
            financial_year=req.financial_year,
            doc_type=req.doc_type,
            document_ids=req.document_ids,
            top_k=req.top_k,
            similarity_threshold=req.similarity_threshold,
            conversation_history=req.conversation_history,
        )
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("RAG chat request failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG chat failed: {exc}",
        ) from exc
