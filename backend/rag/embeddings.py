"""Embedding generation providers (Sentence Transformers with BAAI/bge-small-en-v1.5)."""

from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from typing import List, Optional, Sequence

from rag.config import DEFAULT_BGE_QUERY_PREFIX

logger = logging.getLogger("stockmind.rag.embeddings")


class EmbeddingProvider(ABC):
    """Abstract interface for embedding models so providers can be swapped cleanly."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the underlying embedding model."""

    @property
    def is_loaded(self) -> bool:
        return True

    @abstractmethod
    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        """Generate L2-normalized embeddings for document passages."""

    @abstractmethod
    def embed_query(self, query: str) -> List[float]:
        """Generate an L2-normalized embedding for a user search query."""


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """
    Lazy-loaded Sentence Transformers embedding provider.

    Defaults to `BAAI/bge-small-en-v1.5` (384-dim, fast on CPU, strong retrieval quality).
    Automatically applies the BGE retrieval instruction prefix on queries when using BGE models.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-small-en-v1.5",
        batch_size: int = 32,
        query_prefix: Optional[str] = None,
        device: Optional[str] = None,
    ):
        self._model_name = model_name
        self.batch_size = batch_size
        self.device = device
        self._model = None
        self._lock = threading.Lock()

        if query_prefix is not None:
            self.query_prefix = query_prefix
        elif "bge" in model_name.lower():
            self.query_prefix = DEFAULT_BGE_QUERY_PREFIX
        else:
            self.query_prefix = ""

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _load_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                logger.info("Loading embedding model '%s'...", self._model_name)
                try:
                    from sentence_transformers import SentenceTransformer
                except ImportError as exc:
                    raise RuntimeError(
                        "sentence-transformers is not installed. Run `pip install sentence-transformers`."
                    ) from exc

                kwargs = {}
                if self.device:
                    kwargs["device"] = self.device
                self._model = SentenceTransformer(self._model_name, **kwargs)
                logger.info("Embedding model '%s' loaded successfully.", self._model_name)
        return self._model

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        if not texts:
            return []
        model = self._load_model()
        vectors = model.encode(
            list(texts),
            batch_size=self.batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return [vec.astype(float).tolist() for vec in vectors]

    def embed_query(self, query: str) -> List[float]:
        cleaned = (query or "").strip()
        if not cleaned:
            raise ValueError("Cannot embed an empty query.")
        model = self._load_model()
        prefixed = f"{self.query_prefix}{cleaned}" if self.query_prefix else cleaned
        vec = model.encode(
            prefixed,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return vec.astype(float).tolist()
