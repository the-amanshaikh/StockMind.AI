"""Tests for the RAG evaluation metrics and runner."""

from __future__ import annotations

from rag.evaluation.metrics import (
    citation_correctness,
    context_relevance_score,
    custom_answer_relevance,
    custom_faithfulness,
    hit_rate_at_k,
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
)
from rag.evaluation.run_eval import run_evaluation
from rag.models import Citation, RetrievedChunk
from tests.conftest import DeterministicEmbeddingProvider, MockLLMProvider


def _chunk(doc_id: str, page: int, text: str, score: float = 0.8) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=f"{doc_id}::p{page}::c0",
        document_id=doc_id,
        text=text,
        score=score,
        page_number=page,
        page_numbers=[page],
        title=doc_id,
        filename=f"{doc_id}.pdf",
        company="Acme",
        financial_year="FY2025",
        doc_type="annual_report",
    )


def test_retrieval_metrics_math():
    assert precision_at_k([True, False, True, False], 4) == 0.5
    assert hit_rate_at_k([False, True, False], 2) == 1.0
    assert hit_rate_at_k([False, False, True], 2) == 0.0
    assert recall_at_k([("a.pdf", 1), ("b.pdf", 2)], [("a.pdf", 1), ("c.pdf", 3)], 2) == 0.5
    assert mean_reciprocal_rank([[True, False], [False, True]]) == 0.75


def test_faithfulness_penalizes_hallucinated_numbers():
    chunks = [_chunk("acme", 1, "Consolidated revenue was 24500 crore and operating margin was 24.0%.")]
    grounded = "Consolidated revenue was 24,500 crore with operating margin 24.0% [1]."
    hallucinated = "Consolidated revenue was 99,999 crore with operating margin 55.0% [1]."
    assert custom_faithfulness(grounded, chunks) > custom_faithfulness(hallucinated, chunks)


def test_answer_relevance_and_citation_correctness():
    chunks = [_chunk("acme", 1, "Revenue was 24,500 crore in FY2025.")]
    cit = Citation(
        citation_index=1,
        document_id="acme",
        title="acme",
        filename="acme.pdf",
        company="Acme",
        financial_year="FY2025",
        doc_type="annual_report",
        page_number=1,
        score=0.8,
        excerpt="Revenue was 24,500 crore.",
    )
    assert custom_answer_relevance("What was FY2025 revenue?", "FY2025 revenue was 24,500 crore.", ["24,500"]) > 0.8
    assert citation_correctness("Revenue was 24,500 crore [1].", [cit], chunks) == 1.0
    assert citation_correctness("Revenue was 24,500 crore [9].", [cit], chunks) == 0.5
    assert context_relevance_score("revenue FY2025", chunks) > 0.5


def test_run_evaluation_never_fabricates_generation_metrics():
    report = run_evaluation(
        top_k=3,
        similarity_threshold=0.1,
        with_generation=False,
        embedding_provider=DeterministicEmbeddingProvider(),
    )
    assert report["retrieval_metrics"]["mrr"] is not None
    assert report["generation_metrics"]["status"] == "skipped"
    assert report["generation_metrics"]["faithfulness"] is None
    assert report["ragas"]["status"] == "skipped"


def test_run_evaluation_with_mock_llm():
    report = run_evaluation(
        top_k=3,
        similarity_threshold=0.1,
        with_generation=True,
        embedding_provider=DeterministicEmbeddingProvider(),
        llm_provider=MockLLMProvider(),
    )
    assert report["generation_metrics"]["status"] == "evaluated"
    assert report["generation_metrics"]["faithfulness"] is not None
    assert report["generation_metrics"]["citation_correctness"] == 1.0
