"""Standalone CLI for running the StockMind.AI Financial RAG subsystem independently.

Examples:
    python -m rag.cli health
    python -m rag.cli ingest report.pdf --company "TCS" --ticker "TCS.NS" --fy "FY2025" --type annual_report
    python -m rag.cli list
    python -m rag.cli retrieve "What was FY2025 revenue?" --company "TCS"
    python -m rag.cli ask "Summarize TCS FY2025 revenue growth" --company "TCS"
    python -m rag.cli delete <document_id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rag.models import DocumentType
from rag.pipeline import RAGPipeline


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="rag.cli",
        description="StockMind.AI Standalone Financial RAG CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health", help="Show RAG subsystem health status")

    p_ingest = sub.add_parser("ingest", help="Ingest a financial PDF document")
    p_ingest.add_argument("pdf_path", type=Path, help="Path to PDF file")
    p_ingest.add_argument("--company", required=True, help="Company name")
    p_ingest.add_argument("--fy", required=True, help="Financial year (e.g., FY2025)")
    p_ingest.add_argument("--ticker", default=None, help="Stock ticker (e.g., TCS.NS)")
    p_ingest.add_argument("--title", default=None, help="Document title")
    p_ingest.add_argument(
        "--type",
        dest="doc_type",
        default=DocumentType.ANNUAL_REPORT.value,
        choices=[dt.value for dt in DocumentType],
    )
    p_ingest.add_argument("--source-url", default=None, help="Optional source URL")
    p_ingest.add_argument("--replace", action="store_true", help="Replace if duplicate")

    p_list = sub.add_parser("list", help="List indexed documents")
    p_list.add_argument("--company", default=None)
    p_list.add_argument("--fy", default=None)
    p_list.add_argument("--type", dest="doc_type", default=None)

    p_ret = sub.add_parser("retrieve", help="Retrieve relevant chunks without calling LLM")
    p_ret.add_argument("question", help="Search query")
    p_ret.add_argument("--company", default=None)
    p_ret.add_argument("--fy", default=None)
    p_ret.add_argument("--type", dest="doc_type", default=None)
    p_ret.add_argument("--top-k", type=int, default=None)
    p_ret.add_argument("--threshold", type=float, default=None)

    p_ask = sub.add_parser("ask", help="Run full RAG retrieval + grounded generation")
    p_ask.add_argument("question", help="Research question")
    p_ask.add_argument("--company", default=None)
    p_ask.add_argument("--fy", default=None)
    p_ask.add_argument("--type", dest="doc_type", default=None)
    p_ask.add_argument("--top-k", type=int, default=None)
    p_ask.add_argument("--threshold", type=float, default=None)

    p_del = sub.add_parser("delete", help="Delete an indexed document by ID")
    p_del.add_argument("document_id", help="Document ID to delete")

    args = parser.parse_args()
    pipeline = RAGPipeline()

    if args.command == "health":
        print(json.dumps(pipeline.health_check().model_dump(), indent=2))
        return 0

    if args.command == "ingest":
        res = pipeline.ingest_pdf_file(
            args.pdf_path,
            company=args.company,
            financial_year=args.fy,
            ticker=args.ticker,
            title=args.title,
            doc_type=DocumentType(args.doc_type),
            source_url=args.source_url,
            replace_existing=args.replace,
        )
        print(json.dumps(res.model_dump(), indent=2))
        return 0

    if args.command == "list":
        res = pipeline.list_documents(
            company=args.company, financial_year=args.fy, doc_type=args.doc_type
        )
        print(json.dumps(res.model_dump(), indent=2))
        return 0

    if args.command == "retrieve":
        res = pipeline.retrieve(
            question=args.question,
            company=args.company,
            financial_year=args.fy,
            doc_type=args.doc_type,
            top_k=args.top_k,
            similarity_threshold=args.threshold,
        )
        print(json.dumps(res.model_dump(), indent=2))
        return 0

    if args.command == "ask":
        res = pipeline.answer_question(
            question=args.question,
            company=args.company,
            financial_year=args.fy,
            doc_type=DocumentType(args.doc_type) if args.doc_type else None,
            top_k=args.top_k,
            similarity_threshold=args.threshold,
        )
        print(json.dumps(res.model_dump(), indent=2))
        return 0

    if args.command == "delete":
        res = pipeline.delete_document(args.document_id)
        print(json.dumps(res.model_dump(), indent=2))
        return 0 if res.deleted else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
