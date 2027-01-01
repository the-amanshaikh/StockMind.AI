"""Tests for PyMuPDF extraction, text cleaning, error handling, and chunking."""

from __future__ import annotations

import pytest

from rag.chunker import chunk_pages, preview_chunk_count
from rag.models import DocumentMetadata, DocumentType, ExtractedPage
from rag.pdf_processor import (
    EmptyDocumentError,
    EncryptedPDFError,
    PDFExtractionError,
    ScannedPDFError,
    clean_financial_text,
    extract_pdf_pages,
)
from tests.conftest import (
    make_encrypted_pdf_bytes,
    make_scanned_image_pdf_bytes,
    make_text_pdf_bytes,
)


def test_clean_financial_text_preserves_currency_and_repairs_hyphens():
    raw = "The company's consolidated reve-\nnue reached ₹24,500 crore\u00ad   (+9.4%).\r\n-----\r\n\r\n\r\nNext para."
    cleaned = clean_financial_text(raw)
    assert "revenue reached ₹24,500 crore (+9.4%)." in cleaned
    assert "-----" not in cleaned
    assert "\n\nNext para." in cleaned


def test_extract_pdf_pages_tracks_page_numbers():
    pages = [
        "Page one financial summary: Consolidated revenue was ₹24,500 crore in FY2025.",
        "Page two segment breakdown: BFSI contributed 34% of total revenue at ₹8,330 crore.",
        "Page three balance sheet: Free cash flow stood at ₹4,210 crore with zero debt.",
    ]
    pdf_bytes = make_text_pdf_bytes(pages)
    result = extract_pdf_pages(pdf_bytes)

    assert result.page_count == 3
    assert len(result.pages) == 3
    assert result.pages[0].page_number == 1
    assert "24,500" in result.pages[0].text
    assert result.pages[1].page_number == 2
    assert "BFSI" in result.pages[1].text
    assert result.pages[2].page_number == 3
    assert "4,210" in result.pages[2].text


def test_extract_pdf_removes_repeated_header_footer():
    pages = [
        f"ACME ANNUAL REPORT CONFIDENTIAL\nUnique content on page {i} discussing revenue of ₹{1000 + i} crore and EBIT margin.\nCompany Footer Text"
        for i in range(1, 6)
    ]
    pdf_bytes = make_text_pdf_bytes(pages)
    result = extract_pdf_pages(pdf_bytes)
    assert result.page_count == 5
    for p in result.pages:
        assert "ACME ANNUAL REPORT CONFIDENTIAL" not in p.text
        assert "Company Footer Text" not in p.text
        assert "Unique content" in p.text


def test_scanned_pdf_raises_graceful_error():
    scanned_bytes = make_scanned_image_pdf_bytes()
    with pytest.raises(ScannedPDFError, match="scanned"):
        extract_pdf_pages(scanned_bytes)


def test_encrypted_pdf_raises_graceful_error():
    encrypted_bytes = make_encrypted_pdf_bytes()
    with pytest.raises(EncryptedPDFError, match="encrypted"):
        extract_pdf_pages(encrypted_bytes)


def test_empty_text_pdf_raises_empty_document_error():
    blank_pdf = make_text_pdf_bytes(["   "])
    with pytest.raises(EmptyDocumentError):
        extract_pdf_pages(blank_pdf)


def test_invalid_pdf_bytes_raises_extraction_error():
    with pytest.raises(PDFExtractionError, match="magic header"):
        extract_pdf_pages(b"not a pdf file at all")


def test_chunk_pages_respects_size_overlap_and_page_metadata():
    para1 = "Financial revenue grew strongly across banking and retail segments. " * 6
    para2 = "Operating margin expanded by sixty basis points to twenty four percent. " * 6
    para3 = "Cash equivalents and short term investments remained robust at year end. " * 6

    pages = [
        ExtractedPage(page_number=1, text=f"{para1}\n\n{para2}", char_count=len(para1) + len(para2)),
        ExtractedPage(page_number=2, text=para3, char_count=len(para3)),
    ]
    meta = DocumentMetadata(
        document_id="doc-123",
        content_hash="abc",
        filename="report.pdf",
        title="Annual Report FY2025",
        company="TCS",
        ticker="TCS.NS",
        financial_year="FY2025",
        doc_type=DocumentType.ANNUAL_REPORT,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )

    chunks = chunk_pages(pages, meta, chunk_size=350, chunk_overlap=70)
    assert len(chunks) >= 3
    assert all(c.document_id == "doc-123" for c in chunks)
    assert all(c.company == "TCS" and c.ticker == "TCS.NS" for c in chunks)
    assert all(c.financial_year == "FY2025" for c in chunks)
    assert all(len(c.text) <= 350 for c in chunks)

    page_nums = {c.page_number for c in chunks}
    assert page_nums == {1, 2}
    # Chunk indices should be contiguous starting at 0
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_chunking_validation_and_preview():
    assert preview_chunk_count("A" * 200, chunk_size=100, chunk_overlap=20) >= 2
    with pytest.raises(ValueError):
        chunk_pages([], DocumentMetadata(
            document_id="x", content_hash="h", filename="a.pdf", title="t",
            company="c", financial_year="FY25", created_at="", updated_at=""
        ), chunk_size=100, chunk_overlap=100)
