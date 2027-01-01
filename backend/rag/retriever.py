"""Retrieval engine kept completely independent of LLM generation.

Designed with clean extension hooks for future hybrid search (BM25 + dense RRF)
and cross-encoder reranking.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Sequence

from rag.embeddings import EmbeddingProvider
from rag.models import RetrievalResult, RetrievedChunk
from rag.vector_store import VectorStore

logger = logging.getLogger("stockmind.rag.retriever")


class BaseReranker(ABC):
    """Extension interface for future cross-encoder or LLM-based rerankers."""

    @abstractmethod
    def rerank(
        self, query: str, chunks: List[RetrievedChunk], top_k: int
    ) -> List[RetrievedChunk]:
        """Reorder and optionally truncate retrieved chunks."""


class NoOpReranker(BaseReranker):
    """Default pass-through reranker preserving vector similarity order."""

    def rerank(
        self, query: str, chunks: List[RetrievedChunk], top_k: int
    ) -> List[RetrievedChunk]:
        return chunks[:top_k]


class BaseSparseRetriever(ABC):
    """Extension interface for future lexical/BM25 retrieval in hybrid search."""

    @abstractmethod
    def search(
        self,
        query: str,
        top_k: int,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievedChunk]:
        """Return lexically matched chunks."""


def reciprocal_rank_fusion(
    ranked_lists: Sequence[List[RetrievedChunk]],
    rrf_k: int = 60,
    top_k: int = 5,
) -> List[RetrievedChunk]:
    """Combine multiple ranked candidate lists via Reciprocal Rank Fusion (RRF).

    Ready for future hybrid dense + BM25 search without modifying callers.
    """
    scores: Dict[str, float] = {}
    by_id: Dict[str, RetrievedChunk] = {}

    for results in ranked_lists:
        for rank, chunk in enumerate(results, start=1):
            by_id.setdefault(chunk.chunk_id, chunk)
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (rrf_k + rank)

    fused = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    output: List[RetrievedChunk] = []
    for chunk_id, fused_score in fused[:top_k]:
        item = by_id[chunk_id].model_copy(update={"rerank_score": round(fused_score, 6)})
        output.append(item)
    return output


class FinancialRetriever:
    """
    Dense semantic retriever with metadata filtering, similarity thresholding,
    and explicit insufficient-context detection.
    """

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
        default_top_k: int = 5,
        default_similarity_threshold: float = 0.25,
        min_evidence_chunks: int = 1,
        reranker: Optional[BaseReranker] = None,
        sparse_retriever: Optional[BaseSparseRetriever] = None,
    ):
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.default_top_k = default_top_k
        self.default_similarity_threshold = default_similarity_threshold
        self.min_evidence_chunks = min_evidence_chunks
        self.reranker = reranker or NoOpReranker()
        self.sparse_retriever = sparse_retriever

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        company: Optional[str] = None,
        ticker: Optional[str] = None,
        financial_year: Optional[str] = None,
        doc_type: Optional[str] = None,
        document_ids: Optional[Sequence[str]] = None,
    ) -> RetrievalResult:
        effective_top_k = top_k if top_k is not None else self.default_top_k
        effective_threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else self.default_similarity_threshold
        )

        filters_applied: Dict[str, Any] = {}
        if company:
            filters_applied["company"] = company
        if ticker:
            filters_applied["ticker"] = ticker
        if financial_year:
            filters_applied["financial_year"] = financial_year
        if doc_type:
            filters_applied["doc_type"] = (
                doc_type.value if hasattr(doc_type, "value") else str(doc_type)
            )
        if document_ids:
            filters_applied["document_ids"] = list(document_ids)

        total_indexed = self.vector_store.count()
        if total_indexed == 0:
            return RetrievalResult(
                query=query,
                chunks=[],
                total_candidates=0,
                filtered_out_by_threshold=0,
                sufficient_context=False,
                insufficient_reason=(
                    "No financial documents are currently indexed. "
                    "Please upload one or more PDF documents first."
                ),
                filters_applied=filters_applied,
                top_k=effective_top_k,
                similarity_threshold=effective_threshold,
            )

        # Fetch slightly more candidates when a reranker or sparse retriever is attached
        candidate_k = (
            min(total_indexed, max(effective_top_k * 2, effective_top_k))
            if (self.sparse_retriever is not None or not isinstance(self.reranker, NoOpReranker))
            else effective_top_k
        )

        query_vec = self.embedding_provider.embed_query(query)
        dense_candidates = self.vector_store.query(
            query_embedding=query_vec,
            top_k=candidate_k,
            company=company,
            ticker=ticker,
            financial_year=financial_year,
            doc_type=filters_applied.get("doc_type"),
            document_ids=document_ids,
        )

        if self.sparse_retriever is not None:
            sparse_candidates = self.sparse_retriever.search(
                query=query, top_k=candidate_k, filters=filters_applied
            )
            candidates = reciprocal_rank_fusion(
                [dense_candidates, sparse_candidates], top_k=candidate_k
            )
        else:
            candidates = dense_candidates

        total_candidates = len(candidates)
        passing = [c for c in candidates if c.score >= effective_threshold]
        filtered_out = total_candidates - len(passing)

        final_chunks = self.reranker.rerank(query, passing, top_k=effective_top_k)

        sufficient = len(final_chunks) >= self.min_evidence_chunks
        insufficient_reason: Optional[str] = None
        if not sufficient:
            if total_candidates == 0:
                if filters_applied:
                    insufficient_reason = (
                        "No indexed documents matched the active filters "
                        f"({filters_applied}). Try clearing or adjusting your filters."
                    )
                else:
                    insufficient_reason = "No relevant document passages were found."
            else:
                best_score = max((c.score for c in candidates), default=0.0)
                insufficient_reason = (
                    f"Retrieved passages scored below the similarity threshold "
                    f"({effective_threshold:.2f}; highest score: {best_score:.2f}). "
                    "There is insufficient grounded evidence in the indexed documents to answer reliably."
                )

        logger.info(
            "Retrieval completed | candidates=%d passed=%d returned=%d sufficient=%s threshold=%.2f",
            total_candidates,
            len(passing),
            len(final_chunks),
            sufficient,
            effective_threshold,
        )

        return RetrievalResult(
            query=query,
            chunks=final_chunks,
            total_candidates=total_candidates,
            filtered_out_by_threshold=filtered_out,
            sufficient_context=sufficient,
            insufficient_reason=insufficient_reason,
            filters_applied=filters_applied,
            top_k=effective_top_k,
            similarity_threshold=effective_threshold,
        )
