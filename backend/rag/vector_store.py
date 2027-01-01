"""Persistent vector store interface and ChromaDB implementation."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from rag.models import DocumentChunk, RetrievedChunk

logger = logging.getLogger("stockmind.rag.vector_store")


def _normalize_filter_value(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip().lower()
    return cleaned if cleaned else None


def _build_chroma_metadata(chunk: DocumentChunk) -> Dict[str, Any]:
    """Flatten DocumentChunk metadata into ChromaDB-compatible primitive types."""
    page_numbers_str = ",".join(str(p) for p in (chunk.page_numbers or [chunk.page_number]))
    return {
        "document_id": chunk.document_id,
        "chunk_index": int(chunk.chunk_index),
        "page_number": int(chunk.page_number),
        "page_numbers": page_numbers_str,
        "company": chunk.company,
        "company_norm": chunk.company.strip().lower(),
        "ticker": chunk.ticker or "",
        "ticker_norm": (chunk.ticker or "").strip().lower(),
        "financial_year": chunk.financial_year,
        "fy_norm": chunk.financial_year.strip().lower(),
        "doc_type": chunk.doc_type,
        "doc_type_norm": chunk.doc_type.strip().lower(),
        "title": chunk.title,
        "filename": chunk.filename,
        "source_url": chunk.source_url or "",
        "char_start": int(chunk.char_start),
        "char_end": int(chunk.char_end),
    }


def _build_where_clause(
    company: Optional[str] = None,
    ticker: Optional[str] = None,
    financial_year: Optional[str] = None,
    doc_type: Optional[str] = None,
    document_ids: Optional[Sequence[str]] = None,
) -> Optional[Dict[str, Any]]:
    conditions: List[Dict[str, Any]] = []

    comp_norm = _normalize_filter_value(company)
    if comp_norm:
        conditions.append({"company_norm": {"$eq": comp_norm}})

    ticker_norm = _normalize_filter_value(ticker)
    if ticker_norm:
        conditions.append({"ticker_norm": {"$eq": ticker_norm}})

    fy_norm = _normalize_filter_value(financial_year)
    if fy_norm:
        conditions.append({"fy_norm": {"$eq": fy_norm}})

    dt_norm = _normalize_filter_value(doc_type)
    if dt_norm:
        conditions.append({"doc_type_norm": {"$eq": dt_norm}})

    if document_ids:
        cleaned_ids = [d.strip() for d in document_ids if d and d.strip()]
        if len(cleaned_ids) == 1:
            conditions.append({"document_id": {"$eq": cleaned_ids[0]}})
        elif len(cleaned_ids) > 1:
            conditions.append({"document_id": {"$in": cleaned_ids}})

    if not conditions:
        return None
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


class VectorStore(ABC):
    """Abstract vector store interface for clean swapping or testing."""

    @abstractmethod
    def upsert_chunks(
        self, chunks: Sequence[DocumentChunk], embeddings: Sequence[Sequence[float]]
    ) -> int:
        """Insert or update chunks with their precomputed embeddings."""

    @abstractmethod
    def query(
        self,
        query_embedding: Sequence[float],
        top_k: int = 5,
        company: Optional[str] = None,
        ticker: Optional[str] = None,
        financial_year: Optional[str] = None,
        doc_type: Optional[str] = None,
        document_ids: Optional[Sequence[str]] = None,
    ) -> List[RetrievedChunk]:
        """Run cosine similarity search with optional metadata filters."""

    @abstractmethod
    def delete_by_document_id(self, document_id: str) -> int:
        """Delete all chunks belonging to a document. Return count deleted."""

    @abstractmethod
    def update_document_metadata(self, document_id: str, updates: Dict[str, Any]) -> int:
        """Update metadata fields on all chunks belonging to a document."""

    @abstractmethod
    def get_document_chunks(self, document_id: str, limit: int = 5) -> List[DocumentChunk]:
        """Fetch stored chunks for a document (ordered by chunk_index)."""

    @abstractmethod
    def count(self) -> int:
        """Return total number of stored chunks."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verify vector store connectivity and readability."""


class ChromaVectorStore(VectorStore):
    """Persistent ChromaDB-backed vector store using cosine similarity."""

    def __init__(
        self,
        persist_directory: Path,
        collection_name: str = "stockmind_financial_docs",
    ):
        self.persist_directory = Path(persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name

        try:
            import chromadb
            from chromadb.config import Settings
        except ImportError as exc:
            raise RuntimeError(
                "chromadb is not installed. Run `pip install chromadb`."
            ) from exc

        self._client = chromadb.PersistentClient(
            path=str(self.persist_directory),
            settings=Settings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "Initialized ChromaDB collection '%s' at '%s' (%d chunks).",
            self.collection_name,
            self.persist_directory,
            self._collection.count(),
        )

    def upsert_chunks(
        self, chunks: Sequence[DocumentChunk], embeddings: Sequence[Sequence[float]]
    ) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have identical lengths.")
        if not chunks:
            return 0

        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [_build_chroma_metadata(c) for c in chunks]
        vectors = [list(map(float, emb)) for emb in embeddings]

        self._collection.upsert(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
            embeddings=vectors,
        )
        return len(chunks)

    def query(
        self,
        query_embedding: Sequence[float],
        top_k: int = 5,
        company: Optional[str] = None,
        ticker: Optional[str] = None,
        financial_year: Optional[str] = None,
        doc_type: Optional[str] = None,
        document_ids: Optional[Sequence[str]] = None,
    ) -> List[RetrievedChunk]:
        total = self._collection.count()
        if total == 0:
            return []

        n_results = max(1, min(int(top_k), total))
        where = _build_where_clause(
            company=company,
            ticker=ticker,
            financial_year=financial_year,
            doc_type=doc_type,
            document_ids=document_ids,
        )

        query_kwargs: Dict[str, Any] = {
            "query_embeddings": [list(map(float, query_embedding))],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            query_kwargs["where"] = where

        try:
            raw = self._collection.query(**query_kwargs)
        except Exception as exc:
            # Handle case where filtered subset is smaller than requested or empty
            logger.warning("Chroma query error with filters %s: %s", where, exc)
            return []

        ids = (raw.get("ids") or [[]])[0]
        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        results: List[RetrievedChunk] = []
        for chunk_id, text, meta, dist in zip(ids, docs, metas, distances):
            meta = meta or {}
            # Cosine distance in ChromaDB is (1 - cosine_similarity) for normalized vectors
            cosine_sim = 1.0 - float(dist)
            score = max(0.0, min(1.0, cosine_sim))

            raw_page_nums = str(meta.get("page_numbers") or meta.get("page_number") or "1")
            page_numbers = [
                int(p) for p in raw_page_nums.split(",") if p.strip().isdigit()
            ] or [int(meta.get("page_number", 1))]

            results.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=str(meta.get("document_id", "")),
                    text=text or "",
                    score=round(score, 4),
                    page_number=int(meta.get("page_number", 1)),
                    page_numbers=page_numbers,
                    chunk_index=int(meta.get("chunk_index", 0)),
                    title=str(meta.get("title", "")),
                    filename=str(meta.get("filename", "")),
                    company=str(meta.get("company", "")),
                    ticker=str(meta.get("ticker")) or None,
                    financial_year=str(meta.get("financial_year", "")),
                    doc_type=str(meta.get("doc_type", "other")),
                    source_url=str(meta.get("source_url")) or None,
                    metadata=dict(meta),
                )
            )

        results.sort(key=lambda r: r.score, reverse=True)
        return results

    def delete_by_document_id(self, document_id: str) -> int:
        existing = self._collection.get(
            where={"document_id": {"$eq": document_id}},
            include=[],
        )
        ids = existing.get("ids") or []
        if not ids:
            return 0
        self._collection.delete(ids=ids)
        return len(ids)

    def update_document_metadata(self, document_id: str, updates: Dict[str, Any]) -> int:
        existing = self._collection.get(
            where={"document_id": {"$eq": document_id}},
            include=["metadatas"],
        )
        ids = existing.get("ids") or []
        metadatas = existing.get("metadatas") or []
        if not ids:
            return 0

        updated_metas: List[Dict[str, Any]] = []
        for meta in metadatas:
            new_meta = dict(meta or {})
            if "title" in updates and updates["title"] is not None:
                new_meta["title"] = str(updates["title"])
            if "company" in updates and updates["company"] is not None:
                new_meta["company"] = str(updates["company"])
                new_meta["company_norm"] = str(updates["company"]).strip().lower()
            if "ticker" in updates:
                val = str(updates["ticker"] or "")
                new_meta["ticker"] = val
                new_meta["ticker_norm"] = val.strip().lower()
            if "financial_year" in updates and updates["financial_year"] is not None:
                val = str(updates["financial_year"])
                new_meta["financial_year"] = val
                new_meta["fy_norm"] = val.strip().lower()
            if "doc_type" in updates and updates["doc_type"] is not None:
                raw_dt = updates["doc_type"]
                val = raw_dt.value if hasattr(raw_dt, "value") else str(raw_dt)
                new_meta["doc_type"] = val
                new_meta["doc_type_norm"] = val.strip().lower()
            if "source_url" in updates:
                new_meta["source_url"] = str(updates["source_url"] or "")
            updated_metas.append(new_meta)

        self._collection.update(ids=ids, metadatas=updated_metas)
        return len(ids)

    def get_document_chunks(self, document_id: str, limit: int = 5) -> List[DocumentChunk]:
        existing = self._collection.get(
            where={"document_id": {"$eq": document_id}},
            include=["documents", "metadatas"],
        )
        ids = existing.get("ids") or []
        docs = existing.get("documents") or []
        metas = existing.get("metadatas") or []

        items: List[DocumentChunk] = []
        for chunk_id, text, meta in zip(ids, docs, metas):
            meta = meta or {}
            raw_page_nums = str(meta.get("page_numbers") or meta.get("page_number") or "1")
            page_numbers = [
                int(p) for p in raw_page_nums.split(",") if p.strip().isdigit()
            ] or [int(meta.get("page_number", 1))]

            items.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=str(meta.get("document_id", document_id)),
                    chunk_index=int(meta.get("chunk_index", 0)),
                    text=text or "",
                    page_number=int(meta.get("page_number", 1)),
                    page_numbers=page_numbers,
                    company=str(meta.get("company", "")),
                    ticker=str(meta.get("ticker")) or None,
                    financial_year=str(meta.get("financial_year", "")),
                    doc_type=str(meta.get("doc_type", "other")),
                    title=str(meta.get("title", "")),
                    source_url=str(meta.get("source_url")) or None,
                    filename=str(meta.get("filename", "")),
                    char_start=int(meta.get("char_start", 0)),
                    char_end=int(meta.get("char_end", 0)),
                )
            )
        items.sort(key=lambda c: c.chunk_index)
        return items[:limit] if limit > 0 else items

    def count(self) -> int:
        return int(self._collection.count())

    def health_check(self) -> bool:
        try:
            _ = self._collection.count()
            return True
        except Exception:
            return False
