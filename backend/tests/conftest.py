"""Shared pytest fixtures and deterministic mocks for StockMind.AI tests."""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import pymupdf as fitz
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from rag.config import RAGConfig
from rag.embeddings import EmbeddingProvider
from rag.llm_provider import LLMGenerationResult, LLMProvider
from rag.pipeline import RAGPipeline


class DeterministicEmbeddingProvider(EmbeddingProvider):
    """
    Fast, offline, deterministic bag-of-words hashed embedding provider for unit tests.

    Produces normalized vectors where texts sharing domain terms have high cosine similarity.
    """

    def __init__(self, dim: int = 128):
        self.dim = dim
        self._loaded = True

    @property
    def model_name(self) -> str:
        return "mock/deterministic-bow-128"

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def _encode_one(self, text: str) -> List[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-zA-Z0-9]+", (text or "").lower())
        for tok in tokens:
            idx = hash(tok) % self.dim
            # Use stable polynomial hash instead of salted Python hash for repeatability
            h = 0
            for ch in tok:
                h = (h * 131 + ord(ch)) & 0xFFFFFFFF
            idx = h % self.dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        return [self._encode_one(t) for t in texts]

    def embed_query(self, query: str) -> List[float]:
        return self._encode_one(query)


class MockLLMProvider(LLMProvider):
    """Captures prompts and returns deterministic cited answers without external calls."""

    def __init__(self, response_text: str = ""):
        self.response_text = response_text
        self.last_system_prompt: Optional[str] = None
        self.last_user_prompt: Optional[str] = None
        self.last_messages: Optional[List[Dict[str, str]]] = None
        self.call_count = 0

    @property
    def provider_name(self) -> str:
        return "mock-groq"

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1500,
        messages: Optional[List[Dict[str, str]]] = None,
    ) -> LLMGenerationResult:
        self.call_count += 1
        self.last_system_prompt = system_prompt
        self.last_user_prompt = user_prompt
        self.last_messages = messages
        content = self.response_text or (
            "**Key Findings (Document Evidence)**\n"
            "Revenue was ₹24,500 crore, growing 9.4% YoY [1].\n\n"
            "**Interpretation / Takeaways**\n"
            "Growth remained steady relative to the prior year based on the filing [1]."
        )
        return LLMGenerationResult(
            content=content,
            provider=self.provider_name,
            model="mock-model-v1",
        )


def make_text_pdf_bytes(pages: List[str]) -> bytes:
    """Create a valid text-based PDF in memory with PyMuPDF."""
    doc = fitz.open()
    try:
        for text in pages:
            page = doc.new_page(width=612, height=792)
            page.insert_textbox(fitz.Rect(50, 50, 562, 742), text, fontsize=11)
        return doc.tobytes()
    finally:
        doc.close()


def make_scanned_image_pdf_bytes() -> bytes:
    """Create a PDF containing only an image (no selectable text) to simulate a scanned PDF."""
    # Create a tiny solid RGB pixmap and insert it into a PDF page
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 100, 100), 0)
    pix.clear_with(255)
    doc = fitz.open()
    try:
        page = doc.new_page(width=612, height=792)
        page.insert_image(fitz.Rect(50, 50, 550, 700), pixmap=pix)
        return doc.tobytes()
    finally:
        doc.close()


def make_encrypted_pdf_bytes(text: str = "Confidential financial data") -> bytes:
    """Create a password-protected PDF in memory."""
    doc = fitz.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), text)
        return doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw="secret123",
            owner_pw="owner456",
        )
    finally:
        doc.close()


@pytest.fixture
def temp_rag_config(tmp_path: Path) -> RAGConfig:
    return RAGConfig(
        data_dir=tmp_path / "rag_data",
        chroma_collection_name="test_financial_docs",
        chunk_size=500,
        chunk_overlap=100,
        top_k=5,
        similarity_threshold=0.1,
    )


@pytest.fixture
def mock_embeddings() -> DeterministicEmbeddingProvider:
    return DeterministicEmbeddingProvider()


@pytest.fixture
def mock_llm() -> MockLLMProvider:
    return MockLLMProvider()


@pytest.fixture
def rag_pipeline(
    temp_rag_config: RAGConfig,
    mock_embeddings: DeterministicEmbeddingProvider,
    mock_llm: MockLLMProvider,
) -> RAGPipeline:
    return RAGPipeline(
        config=temp_rag_config,
        embedding_provider=mock_embeddings,
        llm_provider=mock_llm,
    )
