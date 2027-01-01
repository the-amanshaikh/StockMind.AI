"""PyMuPDF-based PDF text extraction, cleaning, and scanned/unreadable detection."""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Union

import pymupdf as fitz  # PyMuPDF

from rag.models import ExtractedPage

logger = logging.getLogger("stockmind.rag.pdf")


class PDFExtractionError(Exception):
    """Raised when a PDF cannot be opened or read."""


class EncryptedPDFError(PDFExtractionError):
    """Raised when a PDF is password-protected / encrypted."""


class ScannedPDFError(PDFExtractionError):
    """Raised when a PDF appears to be scanned (image-only) without extractable text."""


class EmptyDocumentError(PDFExtractionError):
    """Raised when a PDF contains zero usable text after extraction and cleaning."""


@dataclass
class PDFExtractionResult:
    """Result of extracting and cleaning all pages of a PDF."""

    pages: List[ExtractedPage]
    page_count: int
    total_chars: int
    scanned_page_numbers: List[int] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def clean_financial_text(text: str) -> str:
    """Clean extracted PDF text while preserving numbers, currency symbols, and paragraphs."""
    if not text:
        return ""

    # Normalize Unicode (preserve currency symbols like ₹, $, €, £)
    text = unicodedata.normalize("NFKC", text)

    # Remove soft hyphens and null/control characters (keep \n and \t)
    text = text.replace("\u00ad", "").replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # Standardize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Repair hyphenated words split across lines (e.g., "reve-\nnue" -> "revenue")
    text = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", text)

    # Collapse excessive horizontal whitespace inside each line
    cleaned_lines: List[str] = []
    for line in text.split("\n"):
        line = re.sub(r"[ \t\u00a0]+", " ", line).strip()
        # Drop pure decorative separator lines (e.g., "-----", "_____", "=====")
        if line and re.fullmatch(r"[-_=*~.·•]{4,}", line):
            continue
        cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)

    # Collapse 3+ consecutive newlines down to 2 (preserve paragraph boundaries)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def _detect_repeated_boilerplate_lines(pages_text: List[str]) -> set[str]:
    """Identify short header/footer lines repeated across most pages (>60% of pages)."""
    if len(pages_text) < 4:
        return set()

    line_page_counts: dict[str, int] = {}
    for text in pages_text:
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        if not lines:
            continue
        # Only inspect top 2 and bottom 2 lines per page as header/footer candidates
        candidates = set(lines[:2] + lines[-2:])
        for ln in candidates:
            if len(ln) <= 100 and not re.search(r"\d{3,}", ln):
                line_page_counts[ln] = line_page_counts.get(ln, 0) + 1

    threshold = max(3, int(len(pages_text) * 0.65))
    return {
        ln for ln, count in line_page_counts.items() if count >= threshold
    }


def _strip_boilerplate(text: str, boilerplate: set[str]) -> str:
    if not boilerplate or not text:
        return text
    lines = text.split("\n")
    kept = [ln for ln in lines if ln.strip() not in boilerplate]
    return "\n".join(kept).strip()


def extract_pdf_pages(
    source: Union[str, Path, bytes],
    min_chars_per_page: int = 20,
    min_total_chars: int = 50,
) -> PDFExtractionResult:
    """
    Extract cleaned, page-indexed text from a PDF file path or raw bytes using PyMuPDF.

    Gracefully detects encrypted, corrupted, empty, and scanned (image-only) PDFs.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise PDFExtractionError(f"PDF file not found: {path}")
        try:
            doc = fitz.open(str(path))
        except Exception as exc:
            raise PDFExtractionError(f"Failed to open PDF '{path.name}': {exc}") from exc
    elif isinstance(source, (bytes, bytearray)):
        if not bytes(source).startswith(b"%PDF-"):
            raise PDFExtractionError("Invalid file content: missing PDF magic header (%PDF-).")
        try:
            doc = fitz.open(stream=bytes(source), filetype="pdf")
        except Exception as exc:
            raise PDFExtractionError(f"Failed to parse PDF bytes: {exc}") from exc
    else:
        raise PDFExtractionError("Unsupported PDF source type.")

    try:
        if doc.is_encrypted:
            raise EncryptedPDFError(
                "PDF is encrypted or password-protected. Please upload an unlocked PDF."
            )

        page_count = len(doc)
        if page_count == 0:
            raise EmptyDocumentError("PDF contains zero pages.")

        raw_pages: List[tuple[int, str, int, int]] = []
        for idx in range(page_count):
            page = doc[idx]
            try:
                raw_text = page.get_text("text", sort=True) or ""
            except Exception as exc:
                logger.warning("Failed to extract text on page %d: %s", idx + 1, exc)
                raw_text = ""
            try:
                image_count = len(page.get_images(full=False))
            except Exception:
                image_count = 0
            cleaned = clean_financial_text(raw_text)
            raw_pages.append((idx + 1, cleaned, len(raw_text), image_count))

        # Remove repetitive headers/footers across long multi-page filings
        boilerplate = _detect_repeated_boilerplate_lines([p[1] for p in raw_pages])
        if boilerplate:
            logger.debug("Removed %d repeated header/footer line(s).", len(boilerplate))

        extracted_pages: List[ExtractedPage] = []
        scanned_pages: List[int] = []
        total_chars = 0

        for page_num, cleaned, raw_len, image_count in raw_pages:
            final_text = _strip_boilerplate(cleaned, boilerplate)
            # Re-normalize whitespace after stripping lines
            final_text = re.sub(r"\n{3,}", "\n\n", final_text).strip()
            char_len = len(final_text)
            total_chars += char_len

            likely_scanned = char_len < min_chars_per_page and image_count > 0
            if likely_scanned:
                scanned_pages.append(page_num)

            extracted_pages.append(
                ExtractedPage(
                    page_number=page_num,
                    text=final_text,
                    char_count=char_len,
                    raw_char_count=raw_len,
                    image_count=image_count,
                    likely_scanned=likely_scanned,
                )
            )

        warnings: List[str] = []
        if total_chars < min_total_chars:
            if scanned_pages or any(p.image_count > 0 for p in extracted_pages):
                raise ScannedPDFError(
                    "This PDF appears to be scanned or image-only with little/no selectable text "
                    f"({total_chars} characters extracted across {page_count} page(s)). "
                    "Please upload a text-based PDF or run OCR before uploading."
                )
            raise EmptyDocumentError(
                f"PDF contains insufficient extractable text ({total_chars} characters across {page_count} page(s))."
            )

        if scanned_pages:
            warnings.append(
                f"Pages {scanned_pages[:10]}"
                + ("..." if len(scanned_pages) > 10 else "")
                + " contain images with minimal extractable text and may be scanned."
            )

        empty_non_scanned = [
            p.page_number
            for p in extracted_pages
            if p.char_count < min_chars_per_page and not p.likely_scanned
        ]
        if empty_non_scanned and len(empty_non_scanned) < page_count:
            warnings.append(
                f"{len(empty_non_scanned)} page(s) had minimal text content and were skipped during chunking."
            )

        return PDFExtractionResult(
            pages=extracted_pages,
            page_count=page_count,
            total_chars=total_chars,
            scanned_page_numbers=scanned_pages,
            warnings=warnings,
        )
    finally:
        doc.close()
