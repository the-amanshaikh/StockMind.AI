"""Tests for embeddings, persistent ChromaDB vector store, metadata filtering, duplicates, and deletion."""

from __future__ import annotations

from pathlib import Path

from rag.config import RAGConfig
from rag.models import DocumentType
from rag.pipeline import RAGPipeline
from tests.conftest import DeterministicEmbeddingProvider, make_text_pdf_bytes


def test_ingest_persist_filter_update_and_delete(tmp_path: Path):
    cfg = RAGConfig(
        data_dir=tmp_path / "persistent_rag",
        chroma_collection_name="persist_test",
        chunk_size=600,
        chunk_overlap=100,
        similarity_threshold=0.05,
    )
    emb = DeterministicEmbeddingProvider()
    pipeline = RAGPipeline(config=cfg, embedding_provider=emb)

    acme_fy25 = make_text_pdf_bytes([
        "Acme IT Services FY2025 annual report. Consolidated revenue reached ₹24,500 crore with 24% operating margin.",
        "Free cash flow was ₹4,210 crore and the company remained completely debt free.",
    ])
    zenith_fy24 = make_text_pdf_bytes([
        "Zenith Tech FY2024 investor presentation. Cloud revenue reached ₹15,000 crore with strong enterprise pipeline.",
    ])

    up1 = pipeline.ingest_pdf_bytes(
        acme_fy25,
        filename="acme_2025.pdf",
        company="Acme IT Services",
        ticker="ACME.NS",
        financial_year="FY2025",
        doc_type=DocumentType.ANNUAL_REPORT,
        title="Acme Annual Report FY2025",
    )
    assert not up1.duplicate_detected
    assert up1.document.page_count == 2
    assert up1.document.chunk_count >= 2

    # Duplicate detection
    dup = pipeline.ingest_pdf_bytes(
        acme_fy25,
        filename="acme_2025_copy.pdf",
        company="Acme IT Services",
        financial_year="FY2025",
        doc_type=DocumentType.ANNUAL_REPORT,
    )
    assert dup.duplicate_detected is True
    assert dup.document.document_id == up1.document.document_id

    # Replace existing duplicate
    replaced = pipeline.ingest_pdf_bytes(
        acme_fy25,
        filename="acme_2025_v2.pdf",
        company="Acme IT Services",
        ticker="ACME.NS",
        financial_year="FY2025",
        doc_type=DocumentType.ANNUAL_REPORT,
        title="Acme Annual Report FY2025 Updated",
        replace_existing=True,
    )
    assert not replaced.duplicate_detected
    assert replaced.replaced_existing is True
    assert replaced.document.title == "Acme Annual Report FY2025 Updated"

    up2 = pipeline.ingest_pdf_bytes(
        zenith_fy24,
        filename="zenith_2024.pdf",
        company="Zenith Tech",
        ticker="ZENITH.NS",
        financial_year="FY2024",
        doc_type=DocumentType.INVESTOR_PRESENTATION,
        title="Zenith Investor Deck FY2024",
    )

    # Restart pipeline against the same persistent directory
    restarted = RAGPipeline(config=cfg, embedding_provider=emb)
    health = restarted.health_check()
    assert health.vector_store_ok is True
    assert health.metadata_store_ok is True
    assert health.document_count == 2
    assert health.chunk_count == up1.document.chunk_count + up2.document.chunk_count

    # Filter by company (case-insensitive)
    ret_acme = restarted.retrieve(
        "consolidated revenue operating margin", company="acme it services"
    )
    assert ret_acme.sufficient_context is True
    assert all(c.company == "Acme IT Services" for c in ret_acme.chunks)

    # Filter by doc_type & financial_year
    ret_zenith = restarted.retrieve(
        "cloud revenue enterprise pipeline",
        financial_year="FY2024",
        doc_type=DocumentType.INVESTOR_PRESENTATION.value,
    )
    assert ret_zenith.sufficient_context is True
    assert all(c.company == "Zenith Tech" for c in ret_zenith.chunks)

    # Update metadata propagates to SQLite + ChromaDB
    updated = restarted.update_document_metadata(
        up2.document.document_id, {"financial_year": "FY2024-Q4", "title": "Zenith Q4 FY2024"}
    )
    assert updated is not None
    assert updated.financial_year == "FY2024-Q4"

    ret_updated = restarted.retrieve("cloud revenue", financial_year="FY2024-Q4")
    assert ret_updated.sufficient_context is True
    assert ret_updated.chunks[0].title == "Zenith Q4 FY2024"

    # Delete removes both registry row and ChromaDB vectors and PDF file
    del_res = restarted.delete_document(up1.document.document_id)
    assert del_res.deleted is True
    assert del_res.chunks_deleted == replaced.document.chunk_count
    assert restarted.health_check().document_count == 1
    assert not Path(replaced.document.storage_path).exists()

    # Deleting non-existent returns deleted=False
    missing_del = restarted.delete_document("does-not-exist")
    assert missing_del.deleted is False
