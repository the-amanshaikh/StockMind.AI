"""Centralized configuration for the Financial RAG subsystem."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_DEFAULT_DATA_DIR = _BACKEND_DIR / "data" / "rag"

DEFAULT_BGE_QUERY_PREFIX = (
    "Represent this sentence for searching relevant passages: "
)

VALID_DOCUMENT_TYPES = (
    "annual_report",
    "financial_statement",
    "investor_presentation",
    "financial_announcement",
    "earnings_transcript",
    "other",
)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass
class RAGConfig:
    """Configuration for ingestion, embeddings, vector storage, retrieval, and generation."""

    # Persistent storage paths
    data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("RAG_DATA_DIR", str(_DEFAULT_DATA_DIR)))
    )
    chroma_persist_dir: Path = field(default_factory=lambda: Path(""))
    chroma_collection_name: str = field(
        default_factory=lambda: os.getenv(
            "RAG_CHROMA_COLLECTION", "stockmind_financial_docs"
        )
    )
    metadata_db_path: Path = field(default_factory=lambda: Path(""))
    upload_dir: Path = field(default_factory=lambda: Path(""))

    # Embeddings
    embedding_model: str = field(
        default_factory=lambda: os.getenv(
            "RAG_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"
        )
    )
    embedding_batch_size: int = field(
        default_factory=lambda: _env_int("RAG_EMBEDDING_BATCH_SIZE", 32)
    )
    bge_query_prefix: str = field(
        default_factory=lambda: os.getenv(
            "RAG_BGE_QUERY_PREFIX", DEFAULT_BGE_QUERY_PREFIX
        )
    )

    # Chunking
    chunk_size: int = field(default_factory=lambda: _env_int("RAG_CHUNK_SIZE", 1000))
    chunk_overlap: int = field(
        default_factory=lambda: _env_int("RAG_CHUNK_OVERLAP", 200)
    )

    # Retrieval
    top_k: int = field(default_factory=lambda: _env_int("RAG_TOP_K", 5))
    similarity_threshold: float = field(
        default_factory=lambda: _env_float("RAG_SIMILARITY_THRESHOLD", 0.25)
    )
    min_evidence_chunks: int = field(
        default_factory=lambda: _env_int("RAG_MIN_EVIDENCE_CHUNKS", 1)
    )

    # Generation / LLM
    llm_provider: str = field(
        default_factory=lambda: os.getenv("RAG_LLM_PROVIDER", "auto").strip().lower()
    )
    groq_model: str = field(
        default_factory=lambda: os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    )
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    )
    llm_temperature: float = field(
        default_factory=lambda: _env_float("RAG_LLM_TEMPERATURE", 0.1)
    )
    llm_max_tokens: int = field(
        default_factory=lambda: _env_int("RAG_LLM_MAX_TOKENS", 1500)
    )

    # PDF Extraction & Upload Security
    max_upload_size_mb: int = field(
        default_factory=lambda: _env_int("RAG_MAX_UPLOAD_SIZE_MB", 25)
    )
    min_extracted_chars_per_page: int = field(
        default_factory=lambda: _env_int("RAG_MIN_CHARS_PER_PAGE", 20)
    )
    min_total_extracted_chars: int = field(
        default_factory=lambda: _env_int("RAG_MIN_TOTAL_CHARS", 50)
    )

    # Logging
    log_level: str = field(
        default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper()
    )

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir)
        env_chroma = os.getenv("RAG_CHROMA_PERSIST_DIR")
        env_db = os.getenv("RAG_METADATA_DB_PATH")
        env_uploads = os.getenv("RAG_UPLOAD_DIR")

        if str(self.chroma_persist_dir) in ("", "."):
            self.chroma_persist_dir = (
                Path(env_chroma) if env_chroma else self.data_dir / "chroma_db"
            )
        else:
            self.chroma_persist_dir = Path(self.chroma_persist_dir)

        if str(self.metadata_db_path) in ("", "."):
            self.metadata_db_path = (
                Path(env_db) if env_db else self.data_dir / "rag_metadata.db"
            )
        else:
            self.metadata_db_path = Path(self.metadata_db_path)

        if str(self.upload_dir) in ("", "."):
            self.upload_dir = (
                Path(env_uploads) if env_uploads else self.data_dir / "uploads"
            )
        else:
            self.upload_dir = Path(self.upload_dir)

        if self.chunk_overlap >= self.chunk_size:
            raise ValueError(
                f"chunk_overlap ({self.chunk_overlap}) must be smaller than chunk_size ({self.chunk_size})."
            )
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be positive.")
        if not (0.0 <= self.similarity_threshold <= 1.0):
            raise ValueError("similarity_threshold must be between 0.0 and 1.0.")

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    def ensure_directories(self) -> None:
        """Create persistent directories required for the RAG subsystem."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_persist_dir.mkdir(parents=True, exist_ok=True)
        self.metadata_db_path.parent.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)


def configure_rag_logging(level: str = "INFO") -> logging.Logger:
    """Configure structured logging for the rag namespace."""
    logger = logging.getLogger("stockmind.rag")
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger


def get_rag_config() -> RAGConfig:
    """Return a RAGConfig populated from current environment variables."""
    config = RAGConfig()
    configure_rag_logging(config.log_level)
    return config
