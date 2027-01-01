"""Executable RAG evaluation runner for retrieval and generation quality.

Usage (from backend/):
    python -m rag.evaluation.run_eval
    python -m rag.evaluation.run_eval --top-k 3 --threshold 0.35 --output eval_report.json
    python -m rag.evaluation.run_eval --with-generation   # Uses configured Groq/Gemini key

Never fabricates metrics: generation metrics are reported as null/skipped when no
LLM API key is configured or --with-generation is not enabled.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rag.config import RAGConfig
from rag.evaluation.metrics import (
    citation_correctness,
    context_relevance_score,
    custom_answer_relevance,
    custom_faithfulness,
    hit_rate_at_k,
    is_chunk_relevant,
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
    try_run_ragas,
)
from rag.evaluation.sample_docs import generate_sample_pdfs
from rag.llm_provider import get_llm_provider
from rag.models import DocumentType
from rag.pipeline import RAGPipeline

DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "sample_dataset.json"


def run_evaluation(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    top_k: int = 3,
    similarity_threshold: float = 0.25,
    with_generation: bool = False,
    output_path: Optional[Path] = None,
    embedding_provider=None,
    llm_provider=None,
) -> Dict[str, Any]:
    """Run reproducible evaluation in an isolated temporary ChromaDB workspace."""
    dataset = json.loads(Path(dataset_path).read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix="stockmind_rag_eval_") as tmp:
        tmp_path = Path(tmp)
        sample_pdfs = generate_sample_pdfs(tmp_path / "sample_pdfs")

        config = RAGConfig(
            data_dir=tmp_path / "rag_data",
            chroma_collection_name="eval_financial_docs",
            top_k=top_k,
            similarity_threshold=similarity_threshold,
            chunk_size=1000,
            chunk_overlap=200,
        )

        resolved_llm = llm_provider
        if with_generation and resolved_llm is None:
            resolved_llm = get_llm_provider(
                preference=config.llm_provider,
                groq_model=config.groq_model,
                gemini_model=config.gemini_model,
            )

        pipeline = RAGPipeline(
            config=config,
            embedding_provider=embedding_provider,
            llm_provider=resolved_llm,
        )

        # Ingest synthetic sample corpus
        for spec in sample_pdfs:
            pipeline.ingest_pdf_file(
                Path(spec["path"]),
                company=spec["company"],
                ticker=spec["ticker"],
                financial_year=spec["financial_year"],
                doc_type=DocumentType(spec["doc_type"]),
                title=spec["title"],
            )

        per_query_results: List[Dict[str, Any]] = []
        relevant_flags_all: List[List[bool]] = []
        precisions: List[float] = []
        recalls: List[float] = []
        hits: List[float] = []
        ctx_relevances: List[float] = []
        insufficient_accuracy: List[bool] = []

        faithfulness_scores: List[float] = []
        ans_rel_scores: List[float] = []
        cit_scores: List[float] = []
        ragas_records: List[Dict[str, Any]] = []

        for item in dataset:
            qid = item["id"]
            question = item["question"]
            filters = item.get("filters") or {}
            expected_sources_raw = item.get("expected_sources") or []
            expected_sources: List[Tuple[str, int]] = [
                (s["doc"], int(s["page"])) for s in expected_sources_raw
            ]
            expected_facts = item.get("expected_facts") or []
            expect_sufficient = bool(item.get("expect_sufficient_context", True))

            retrieval = pipeline.retrieve(
                question=question,
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                company=filters.get("company"),
                ticker=filters.get("ticker"),
                financial_year=filters.get("financial_year"),
                doc_type=filters.get("doc_type"),
            )

            row: Dict[str, Any] = {
                "id": qid,
                "question": question,
                "filters": filters,
                "expect_sufficient_context": expect_sufficient,
                "actual_sufficient_context": retrieval.sufficient_context,
                "retrieved_count": len(retrieval.chunks),
                "top_scores": [c.score for c in retrieval.chunks],
                "retrieved_sources": [
                    {"filename": c.filename, "page": c.page_number, "score": c.score}
                    for c in retrieval.chunks
                ],
            }

            insufficient_accuracy.append(retrieval.sufficient_context == expect_sufficient)

            if expect_sufficient and expected_sources:
                rel_flags = [
                    is_chunk_relevant(c, expected_sources) for c in retrieval.chunks
                ]
                retrieved_keys = [(c.filename, c.page_number) for c in retrieval.chunks]
                p_k = precision_at_k(rel_flags, top_k)
                r_k = recall_at_k(retrieved_keys, expected_sources, top_k)
                h_k = hit_rate_at_k(rel_flags, top_k)
                ctx_rel = context_relevance_score(question, retrieval.chunks)

                relevant_flags_all.append(rel_flags)
                precisions.append(p_k)
                recalls.append(r_k)
                hits.append(h_k)
                ctx_relevances.append(ctx_rel)

                row.update(
                    {
                        f"precision@{top_k}": p_k,
                        f"recall@{top_k}": r_k,
                        f"hit@{top_k}": h_k,
                        "context_relevance": ctx_rel,
                    }
                )

            if with_generation and resolved_llm is not None and expect_sufficient:
                resp = pipeline.answer_question(
                    question=question,
                    top_k=top_k,
                    similarity_threshold=similarity_threshold,
                    company=filters.get("company"),
                    ticker=filters.get("ticker"),
                    financial_year=filters.get("financial_year"),
                    doc_type=DocumentType(filters["doc_type"]) if filters.get("doc_type") else None,
                )
                faith = custom_faithfulness(resp.answer, resp.retrieved_chunks)
                arel = custom_answer_relevance(question, resp.answer, expected_facts)
                cit_ok = citation_correctness(resp.answer, resp.citations, resp.retrieved_chunks)

                faithfulness_scores.append(faith)
                ans_rel_scores.append(arel)
                cit_scores.append(cit_ok)

                row.update(
                    {
                        "faithfulness": faith,
                        "answer_relevance": arel,
                        "citation_correctness": cit_ok,
                        "provider": resp.provider,
                        "model": resp.model,
                    }
                )
                ragas_records.append(
                    {
                        "question": question,
                        "answer": resp.answer,
                        "contexts": [c.text for c in resp.retrieved_chunks],
                        "ground_truth": ", ".join(expected_facts),
                    }
                )

            per_query_results.append(row)

        def _avg(vals: List[float]) -> Optional[float]:
            return round(sum(vals) / float(len(vals)), 4) if vals else None

        generation_status = "evaluated" if faithfulness_scores else "skipped"
        generation_skip_reason: Optional[str] = None
        if generation_status == "skipped":
            if not with_generation:
                generation_skip_reason = "Run with --with-generation to evaluate LLM answer generation."
            else:
                generation_skip_reason = (
                    "No LLM API key configured (set GROQ_API_KEY or GEMINI_API_KEY). "
                    "Generation metrics were NOT fabricated."
                )

        ragas_summary = (
            try_run_ragas(ragas_records)
            if ragas_records
            else {"status": "skipped", "reason": generation_skip_reason, "metrics": None}
        )

        report: Dict[str, Any] = {
            "dataset": str(dataset_path),
            "embedding_model": pipeline.embedding_provider.model_name,
            "top_k": top_k,
            "similarity_threshold": similarity_threshold,
            "num_queries": len(dataset),
            "num_answerable_queries": len(precisions),
            "retrieval_metrics": {
                f"precision@{top_k}": _avg(precisions),
                f"recall@{top_k}": _avg(recalls),
                f"hit_rate@{top_k}": _avg(hits),
                "mrr": mean_reciprocal_rank(relevant_flags_all),
                "context_relevance": _avg(ctx_relevances),
                "insufficient_context_accuracy": round(
                    sum(1 for ok in insufficient_accuracy if ok) / float(len(insufficient_accuracy)),
                    4,
                )
                if insufficient_accuracy
                else None,
            },
            "generation_metrics": {
                "status": generation_status,
                "reason": generation_skip_reason,
                "faithfulness": _avg(faithfulness_scores),
                "answer_relevance": _avg(ans_rel_scores),
                "citation_correctness": _avg(cit_scores),
            },
            "ragas": ragas_summary,
            "queries": per_query_results,
        }

        if output_path:
            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, indent=2), encoding="utf-8")

        return report


def _print_summary(report: Dict[str, Any]) -> None:
    top_k = report["top_k"]
    rm = report["retrieval_metrics"]
    gm = report["generation_metrics"]
    print("\n=== StockMind.AI Financial RAG Evaluation Report ===")
    print(f"Embedding Model     : {report['embedding_model']}")
    print(f"Queries Evaluated   : {report['num_queries']} ({report['num_answerable_queries']} answerable)")
    print(f"Top-K / Threshold   : {top_k} / {report['similarity_threshold']}")
    print("\nRetrieval Metrics:")
    print(f"  Precision@{top_k:<2}         : {rm.get(f'precision@{top_k}')}")
    print(f"  Recall@{top_k:<2}            : {rm.get(f'recall@{top_k}')}")
    print(f"  Hit Rate@{top_k:<2}          : {rm.get(f'hit_rate@{top_k}')}")
    print(f"  MRR                 : {rm.get('mrr')}")
    print(f"  Context Relevance   : {rm.get('context_relevance')}")
    print(f"  Insufficient-Ctx Acc: {rm.get('insufficient_context_accuracy')}")
    print("\nGeneration Metrics:")
    print(f"  Status              : {gm['status']}")
    if gm["status"] == "skipped":
        print(f"  Note                : {gm['reason']}")
    else:
        print(f"  Faithfulness        : {gm['faithfulness']}")
        print(f"  Answer Relevance    : {gm['answer_relevance']}")
        print(f"  Citation Correctness: {gm['citation_correctness']}")
    print(f"\nRAGAS Status          : {report['ragas']['status']}")
    if report["ragas"].get("reason"):
        print(f"  Note                : {report['ragas']['reason']}")
    print()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run StockMind.AI Financial RAG evaluation.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--threshold", type=float, default=0.25)
    parser.add_argument("--with-generation", action="store_true")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    report = run_evaluation(
        dataset_path=args.dataset,
        top_k=args.top_k,
        similarity_threshold=args.threshold,
        with_generation=args.with_generation,
        output_path=args.output,
    )
    _print_summary(report)
    if args.output:
        print(f"Saved JSON report to: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
