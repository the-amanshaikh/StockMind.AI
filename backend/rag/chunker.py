"""Configurable paragraph-aware text chunker with overlap and page provenance."""

from __future__ import annotations

import re
from typing import List, Optional

from rag.models import DocumentChunk, DocumentMetadata, ExtractedPage


def _split_long_segment(segment: str, max_len: int, overlap: int) -> List[str]:
    """Split a segment larger than max_len on sentence boundaries, then words, then hard cut."""
    if len(segment) <= max_len:
        return [segment]

    # Prefer sentence boundaries
    sentences = re.split(r"(?<=[.!?])\s+", segment)
    pieces: List[str] = []
    current = ""

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(sent) > max_len:
            if current:
                pieces.append(current.strip())
                current = ""
            # Fall back to word-level sliding window
            words = sent.split()
            word_buf = ""
            for w in words:
                candidate = f"{word_buf} {w}".strip() if word_buf else w
                if len(candidate) <= max_len:
                    word_buf = candidate
                else:
                    if word_buf:
                        pieces.append(word_buf)
                    # Hard-split single unusually long token
                    while len(w) > max_len:
                        pieces.append(w[:max_len])
                        w = w[max_len - overlap :] if overlap > 0 else w[max_len:]
                    word_buf = w
            if word_buf:
                current = word_buf
            continue

        candidate = f"{current} {sent}".strip() if current else sent
        if len(candidate) <= max_len:
            current = candidate
        else:
            if current:
                pieces.append(current.strip())
            if overlap > 0 and current:
                tail = current[-overlap:].lstrip()
                # Avoid starting mid-word if possible
                space_idx = tail.find(" ")
                if 0 < space_idx < len(tail) // 2:
                    tail = tail[space_idx + 1 :]
                current = f"{tail} {sent}".strip() if len(tail) + len(sent) + 1 <= max_len else sent
            else:
                current = sent

    if current.strip():
        pieces.append(current.strip())

    return pieces


def _tail_overlap(text: str, overlap: int) -> str:
    """Extract a clean word-boundary-aligned suffix of up to `overlap` characters."""
    if overlap <= 0 or not text:
        return ""
    if len(text) <= overlap:
        return text.strip()
    tail = text[-overlap:]
    # Trim partial leading word
    m = re.search(r"\s+", tail)
    if m and m.end() < len(tail):
        return tail[m.end() :].strip()
    return tail.strip()


def chunk_pages(
    pages: List[ExtractedPage],
    metadata: DocumentMetadata,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    min_chunk_chars: int = 20,
) -> List[DocumentChunk]:
    """
    Split extracted PDF pages into overlapping chunks while preserving exact page numbers.

    Each chunk stays grounded on its primary page (`page_number`) and keeps `page_numbers`
    for traceability. Keeping chunking page-scoped ensures accurate page citations.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and strictly less than chunk_size.")

    chunks: List[DocumentChunk] = []
    chunk_index = 0
    doc_type_str = (
        metadata.doc_type.value
        if hasattr(metadata.doc_type, "value")
        else str(metadata.doc_type)
    )

    for page in pages:
        page_text = (page.text or "").strip()
        if len(page_text) < min_chunk_chars:
            continue

        paragraphs = [p.strip() for p in re.split(r"\n{2,}", page_text) if p.strip()]
        units: List[str] = []
        for para in paragraphs:
            if len(para) <= chunk_size:
                units.append(para)
            else:
                units.extend(_split_long_segment(para, chunk_size, chunk_overlap))

        page_chunks: List[str] = []
        current = ""
        for unit in units:
            if not current:
                current = unit
            elif len(current) + 2 + len(unit) <= chunk_size:
                current = f"{current}\n\n{unit}"
            else:
                page_chunks.append(current.strip())
                overlap_text = _tail_overlap(current, chunk_overlap)
                if overlap_text and len(overlap_text) + 2 + len(unit) <= chunk_size:
                    current = f"{overlap_text}\n\n{unit}"
                elif overlap_text and len(unit) < chunk_size:
                    max_ov = max(0, chunk_size - len(unit) - 2)
                    trimmed_ov = _tail_overlap(overlap_text, max_ov)
                    current = f"{trimmed_ov}\n\n{unit}" if trimmed_ov else unit
                else:
                    current = unit

        if current.strip():
            page_chunks.append(current.strip())

        cursor = 0
        for raw_chunk in page_chunks:
            text = raw_chunk.strip()
            if len(text) < min_chunk_chars:
                continue
            # Best-effort character offsets within page text
            anchor = text[:40]
            pos = page_text.find(anchor, max(0, cursor - chunk_overlap))
            char_start = pos if pos != -1 else cursor
            char_end = char_start + len(text)
            cursor = max(cursor, char_start + max(1, len(text) - chunk_overlap))

            chunk_id = f"{metadata.document_id}::p{page.page_number}::c{chunk_index}"
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    document_id=metadata.document_id,
                    chunk_index=chunk_index,
                    text=text,
                    page_number=page.page_number,
                    page_numbers=[page.page_number],
                    company=metadata.company,
                    ticker=metadata.ticker,
                    financial_year=metadata.financial_year,
                    doc_type=doc_type_str,
                    title=metadata.title,
                    source_url=metadata.source_url,
                    filename=metadata.filename,
                    char_start=char_start,
                    char_end=char_end,
                )
            )
            chunk_index += 1

    return chunks


def preview_chunk_count(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> int:
    """Helper to estimate how many chunks a plain string produces."""
    dummy_page = ExtractedPage(page_number=1, text=text, char_count=len(text))
    dummy_meta = DocumentMetadata(
        document_id="preview",
        content_hash="preview",
        filename="preview.pdf",
        title="preview",
        company="preview",
        financial_year="FY2025",
        created_at="",
        updated_at="",
    )
    return len(chunk_pages([dummy_page], dummy_meta, chunk_size=chunk_size, chunk_overlap=chunk_overlap))
