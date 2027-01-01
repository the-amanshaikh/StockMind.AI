"""API endpoint tests for /api/rag/* using FastAPI TestClient."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import app
from rag.pipeline import RAGPipeline
from rag.router import get_rag_pipeline
from tests.conftest import (
    DeterministicEmbeddingProvider,
    MockLLMProvider,
    make_scanned_image_pdf_bytes,
    make_text_pdf_bytes,
)


@pytest.fixture
def rag_client(rag_pipeline: RAGPipeline):
    app.dependency_overrides[get_rag_pipeline] = lambda: rag_pipeline
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_rag_health_endpoint(rag_client: TestClient):
    res = rag_client.get("/api/rag/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["vector_store_ok"] is True
    assert body["metadata_store_ok"] is True
    assert body["document_count"] == 0
    # Ensure no API key strings leak
    assert "api_key" not in str(body).lower()


def test_upload_list_get_patch_chat_delete_flow(rag_client: TestClient):
    pdf = make_text_pdf_bytes([
        "TCS Annual Report FY2025. Consolidated revenue was ₹24,500 crore, up 9.4% YoY with 24.0% margin.",
        "Total dividend payout for FY2025 was ₹78 per share.",
    ])

    # 1. Upload valid PDF
    up = rag_client.post(
        "/api/rag/upload",
        files={"file": ("tcs_fy2025.pdf", pdf, "application/pdf")},
        data={
            "company": "TCS",
            "ticker": "TCS.NS",
            "financial_year": "FY2025",
            "doc_type": "annual_report",
            "title": "TCS Annual Report FY2025",
            "source_url": "https://example.com/tcs-fy2025.pdf",
        },
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["document"]["document_id"]
    assert up.json()["duplicate_detected"] is False
    assert up.json()["document"]["page_count"] == 2

    # 2. Duplicate upload detection
    dup = rag_client.post(
        "/api/rag/upload",
        files={"file": ("tcs_dup.pdf", pdf, "application/pdf")},
        data={"company": "TCS", "financial_year": "FY2025"},
    )
    assert dup.status_code == 201
    assert dup.json()["duplicate_detected"] is True
    assert dup.json()["document"]["document_id"] == doc_id

    # 3. List documents & facets
    lst = rag_client.get("/api/rag/documents", params={"company": "TCS"})
    assert lst.status_code == 200
    assert lst.json()["total"] == 1
    assert "TCS" in lst.json()["companies"]
    assert "FY2025" in lst.json()["financial_years"]

    # 4. Get document detail with chunk preview
    detail = rag_client.get(f"/api/rag/documents/{doc_id}")
    assert detail.status_code == 200
    assert len(detail.json()["sample_chunks"]) >= 1

    # 5. Update metadata
    patch_res = rag_client.patch(
        f"/api/rag/documents/{doc_id}",
        json={"title": "TCS Integrated Annual Report FY2025"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["title"] == "TCS Integrated Annual Report FY2025"

    # 6. Chat grounded Q&A
    chat_res = rag_client.post(
        "/api/rag/chat",
        json={
            "question": "What was TCS consolidated revenue in FY2025?",
            "company": "TCS",
            "financial_year": "FY2025",
            "top_k": 3,
        },
    )
    assert chat_res.status_code == 200, chat_res.text
    chat_body = chat_res.json()
    assert chat_body["sufficient_context"] is True
    assert len(chat_body["citations"]) >= 1
    assert "disclaimer" in chat_body

    # 7. Delete document
    del_res = rag_client.delete(f"/api/rag/documents/{doc_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    # 8. Confirm 404 after deletion
    assert rag_client.get(f"/api/rag/documents/{doc_id}").status_code == 404
    assert rag_client.delete(f"/api/rag/documents/{doc_id}").status_code == 404


def test_upload_rejects_invalid_and_scanned_files(rag_client: TestClient):
    # Non-PDF extension
    res_txt = rag_client.post(
        "/api/rag/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        data={"company": "TCS", "financial_year": "FY2025"},
    )
    assert res_txt.status_code == 400

    # Fake PDF without magic header
    res_fake = rag_client.post(
        "/api/rag/upload",
        files={"file": ("fake.pdf", b"not real pdf", "application/pdf")},
        data={"company": "TCS", "financial_year": "FY2025"},
    )
    assert res_fake.status_code == 400

    # Invalid source URL scheme
    valid_pdf = make_text_pdf_bytes(["Valid financial content exceeding fifty characters in length for test."])
    res_bad_url = rag_client.post(
        "/api/rag/upload",
        files={"file": ("valid.pdf", valid_pdf, "application/pdf")},
        data={
            "company": "TCS",
            "financial_year": "FY2025",
            "source_url": "javascript:alert(1)",
        },
    )
    assert res_bad_url.status_code == 400

    # Scanned/image-only PDF -> 422
    scanned = make_scanned_image_pdf_bytes()
    res_scan = rag_client.post(
        "/api/rag/upload",
        files={"file": ("scanned.pdf", scanned, "application/pdf")},
        data={"company": "TCS", "financial_year": "FY2025"},
    )
    assert res_scan.status_code == 422


def test_chat_returns_503_when_no_llm_configured(temp_rag_config, mock_embeddings, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    no_llm_pipeline = RAGPipeline(
        config=temp_rag_config,
        embedding_provider=mock_embeddings,
        llm_provider=None,
    )
    no_llm_pipeline.ingest_pdf_bytes(
        make_text_pdf_bytes(["Acme FY2025 revenue was ₹24,500 crore with strong growth."]),
        filename="acme.pdf",
        company="Acme",
        financial_year="FY2025",
    )

    app.dependency_overrides[get_rag_pipeline] = lambda: no_llm_pipeline
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/rag/chat",
                json={"question": "What was Acme FY2025 revenue?"},
            )
            assert res.status_code == 503
    finally:
        app.dependency_overrides.clear()
