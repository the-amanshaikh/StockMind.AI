"""SQLite-backed metadata registry for indexed financial documents."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from rag.models import DocumentMetadata, DocumentType


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class DocumentStore:
    """Manages persistent document metadata, duplicate hashes, and filter facets."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS rag_documents (
                    document_id TEXT PRIMARY KEY,
                    content_hash TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    ticker TEXT,
                    financial_year TEXT NOT NULL,
                    doc_type TEXT NOT NULL,
                    source_url TEXT,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    storage_path TEXT,
                    status TEXT NOT NULL DEFAULT 'indexed',
                    warnings_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rag_docs_hash ON rag_documents(content_hash)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rag_docs_company ON rag_documents(company)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rag_docs_fy ON rag_documents(financial_year)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rag_docs_type ON rag_documents(doc_type)"
            )
            conn.commit()

    def _row_to_model(self, row: sqlite3.Row) -> DocumentMetadata:
        try:
            doc_type = DocumentType(row["doc_type"])
        except ValueError:
            doc_type = DocumentType.OTHER

        try:
            warnings = json.loads(row["warnings_json"] or "[]")
            if not isinstance(warnings, list):
                warnings = []
        except json.JSONDecodeError:
            warnings = []

        return DocumentMetadata(
            document_id=row["document_id"],
            content_hash=row["content_hash"],
            filename=row["filename"],
            title=row["title"],
            company=row["company"],
            ticker=row["ticker"],
            financial_year=row["financial_year"],
            doc_type=doc_type,
            source_url=row["source_url"],
            page_count=row["page_count"],
            chunk_count=row["chunk_count"],
            file_size_bytes=row["file_size_bytes"],
            storage_path=row["storage_path"],
            status=row["status"],
            warnings=warnings,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def save_document(self, doc: DocumentMetadata) -> DocumentMetadata:
        """Insert or replace a document record."""
        now = _utc_now_iso()
        created_at = doc.created_at or now
        updated_at = now
        warnings_json = json.dumps(doc.warnings)
        doc_type_str = doc.doc_type.value if isinstance(doc.doc_type, DocumentType) else str(doc.doc_type)

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO rag_documents (
                    document_id, content_hash, filename, title, company, ticker,
                    financial_year, doc_type, source_url, page_count, chunk_count,
                    file_size_bytes, storage_path, status, warnings_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    content_hash=excluded.content_hash,
                    filename=excluded.filename,
                    title=excluded.title,
                    company=excluded.company,
                    ticker=excluded.ticker,
                    financial_year=excluded.financial_year,
                    doc_type=excluded.doc_type,
                    source_url=excluded.source_url,
                    page_count=excluded.page_count,
                    chunk_count=excluded.chunk_count,
                    file_size_bytes=excluded.file_size_bytes,
                    storage_path=excluded.storage_path,
                    status=excluded.status,
                    warnings_json=excluded.warnings_json,
                    updated_at=excluded.updated_at
                """,
                (
                    doc.document_id,
                    doc.content_hash,
                    doc.filename,
                    doc.title,
                    doc.company,
                    doc.ticker,
                    doc.financial_year,
                    doc_type_str,
                    doc.source_url,
                    doc.page_count,
                    doc.chunk_count,
                    doc.file_size_bytes,
                    doc.storage_path,
                    doc.status,
                    warnings_json,
                    created_at,
                    updated_at,
                ),
            )
            conn.commit()
        return self.get_document(doc.document_id)  # type: ignore[return-value]

    def get_document(self, document_id: str) -> Optional[DocumentMetadata]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM rag_documents WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        return self._row_to_model(row) if row else None

    def find_by_hash(self, content_hash: str) -> Optional[DocumentMetadata]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM rag_documents WHERE content_hash = ? ORDER BY updated_at DESC LIMIT 1",
                (content_hash,),
            ).fetchone()
        return self._row_to_model(row) if row else None

    def list_documents(
        self,
        company: Optional[str] = None,
        ticker: Optional[str] = None,
        financial_year: Optional[str] = None,
        doc_type: Optional[str] = None,
    ) -> List[DocumentMetadata]:
        clauses: List[str] = []
        params: List[str] = []

        if company:
            clauses.append("LOWER(company) = LOWER(?)")
            params.append(company.strip())
        if ticker:
            clauses.append("LOWER(COALESCE(ticker, '')) = LOWER(?)")
            params.append(ticker.strip())
        if financial_year:
            clauses.append("LOWER(financial_year) = LOWER(?)")
            params.append(financial_year.strip())
        if doc_type:
            clauses.append("LOWER(doc_type) = LOWER(?)")
            params.append(doc_type.strip())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"SELECT * FROM rag_documents {where_sql} ORDER BY created_at DESC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._row_to_model(row) for row in rows]

    def update_metadata(
        self,
        document_id: str,
        updates: Dict[str, object],
    ) -> Optional[DocumentMetadata]:
        allowed_fields = {"title", "company", "ticker", "financial_year", "doc_type", "source_url"}
        filtered: Dict[str, object] = {}
        for k, v in updates.items():
            if k not in allowed_fields:
                continue
            if isinstance(v, DocumentType):
                filtered[k] = v.value
            else:
                filtered[k] = v

        if not filtered:
            return self.get_document(document_id)

        filtered["updated_at"] = _utc_now_iso()
        set_sql = ", ".join(f"{col} = ?" for col in filtered.keys())
        params = list(filtered.values()) + [document_id]

        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE rag_documents SET {set_sql} WHERE document_id = ?",
                params,
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
        return self.get_document(document_id)

    def delete_document(self, document_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM rag_documents WHERE document_id = ?",
                (document_id,),
            )
            conn.commit()
            return cur.rowcount > 0

    def get_facets(self) -> Dict[str, List[str]]:
        """Return distinct companies, financial years, and doc types."""
        with self._connect() as conn:
            companies = [
                r[0]
                for r in conn.execute(
                    "SELECT DISTINCT company FROM rag_documents ORDER BY company ASC"
                ).fetchall()
            ]
            years = [
                r[0]
                for r in conn.execute(
                    "SELECT DISTINCT financial_year FROM rag_documents ORDER BY financial_year DESC"
                ).fetchall()
            ]
            doc_types = [
                r[0]
                for r in conn.execute(
                    "SELECT DISTINCT doc_type FROM rag_documents ORDER BY doc_type ASC"
                ).fetchall()
            ]
        return {
            "companies": companies,
            "financial_years": years,
            "doc_types": doc_types,
        }

    def count_documents(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM rag_documents").fetchone()
        return int(row[0]) if row else 0

    def health_check(self) -> bool:
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False
