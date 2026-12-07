"""Vector Store implementations: Cloud SQL PostgreSQL + pgvector and in-memory cosine store."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

logger = logging.getLogger("scada.rag_api.vectorstore")


@dataclass(frozen=True)
class DocumentChunk:
    chunk_id: str
    source_file: str
    doc_title: str
    section_title: str
    content: str


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    source_file: str
    doc_title: str
    section_title: str
    content: str
    score: float


def load_and_chunk_markdown_docs(docs_dir: str | Path) -> list[DocumentChunk]:
    """Read markdown reference docs and split them cleanly by H2 ('## ') sections."""
    base = Path(docs_dir)
    if not base.exists():
        raise FileNotFoundError(f"Knowledge base directory not found: {base}")

    chunks: list[DocumentChunk] = []
    for md_path in sorted(base.glob("*.md")):
        raw = md_path.read_text(encoding="utf-8").strip()
        if not raw:
            continue

        lines = raw.splitlines()
        doc_title = md_path.stem
        for line in lines:
            if line.startswith("# "):
                doc_title = line[2:].strip()
                break

        sections: list[tuple[str, list[str]]] = []
        current_heading = "Overview"
        current_body: list[str] = []

        for line in lines:
            if line.startswith("## "):
                if current_body and any(b.strip() for b in current_body):
                    sections.append((current_heading, current_body))
                current_heading = line[3:].strip()
                current_body = [line]
            else:
                current_body.append(line)

        if current_body and any(b.strip() for b in current_body):
            sections.append((current_heading, current_body))

        for idx, (section_title, body_lines) in enumerate(sections):
            content = "\n".join(body_lines).strip()
            if len(content) < 20:
                continue
            chunk_id = f"{md_path.stem}::chunk-{idx:02d}"
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    source_file=md_path.name,
                    doc_title=doc_title,
                    section_title=section_title,
                    content=content,
                )
            )

    return chunks


class VectorStore(Protocol):
    backend_name: str

    def initialize(self) -> None: ...

    def upsert_chunks(self, chunks: list[DocumentChunk], embeddings: list[list[float]]) -> int: ...

    def search(self, query_embedding: list[float], top_k: int = 4) -> list[RetrievedChunk]: ...

    def list_documents(self) -> list[dict[str, object]]: ...

    def count_chunks(self) -> int: ...


class InMemoryVectorStore:
    """Cosine-similarity vector store in memory for isolated unit tests."""

    backend_name = "memory"

    def __init__(self) -> None:
        self._chunks: dict[str, DocumentChunk] = {}
        self._vectors: dict[str, np.ndarray] = {}

    def initialize(self) -> None:
        return None

    def upsert_chunks(self, chunks: list[DocumentChunk], embeddings: list[list[float]]) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have identical lengths.")
        for chunk, emb in zip(chunks, embeddings, strict=True):
            self._chunks[chunk.chunk_id] = chunk
            arr = np.asarray(emb, dtype=np.float32)
            norm = float(np.linalg.norm(arr))
            self._vectors[chunk.chunk_id] = arr / norm if norm > 0 else arr
        return len(chunks)

    def search(self, query_embedding: list[float], top_k: int = 4) -> list[RetrievedChunk]:
        if not self._chunks:
            return []
        q = np.asarray(query_embedding, dtype=np.float32)
        q_norm = float(np.linalg.norm(q))
        if q_norm > 0:
            q = q / q_norm

        scored: list[tuple[float, DocumentChunk]] = []
        for chunk_id, chunk in self._chunks.items():
            vec = self._vectors[chunk_id]
            score = float(np.dot(q, vec))
            scored.append((score, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            RetrievedChunk(
                chunk_id=c.chunk_id,
                source_file=c.source_file,
                doc_title=c.doc_title,
                section_title=c.section_title,
                content=c.content,
                score=round(score, 4),
            )
            for score, c in scored[:top_k]
        ]

    def list_documents(self) -> list[dict[str, object]]:
        docs: dict[str, dict[str, object]] = {}
        for chunk in self._chunks.values():
            entry = docs.setdefault(
                chunk.source_file,
                {"source_file": chunk.source_file, "doc_title": chunk.doc_title, "chunks": 0},
            )
            entry["chunks"] = int(entry["chunks"]) + 1
        return sorted(docs.values(), key=lambda d: str(d["source_file"]))

    def count_chunks(self) -> int:
        return len(self._chunks)


class PgVectorStore:
    """PostgreSQL + pgvector vector store for Cloud SQL and containerized Postgres."""

    backend_name = "pgvector"

    def __init__(self, database_url: str, embedding_dim: int = 768) -> None:
        self.database_url = database_url
        self.embedding_dim = embedding_dim

    def _connect(self):
        import psycopg
        from pgvector.psycopg import register_vector

        conn = psycopg.connect(self.database_url, autocommit=True)
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        register_vector(conn)
        return conn

    def initialize(self) -> None:
        with self._connect() as conn:
            conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS scada_knowledge_chunks (
                    id TEXT PRIMARY KEY,
                    source_file TEXT NOT NULL,
                    doc_title TEXT NOT NULL,
                    section_title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding vector({self.embedding_dim}) NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_scada_chunks_embedding_hnsw
                ON scada_knowledge_chunks
                USING hnsw (embedding vector_cosine_ops);
                """
            )

    def upsert_chunks(self, chunks: list[DocumentChunk], embeddings: list[list[float]]) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings must have identical lengths.")
        with self._connect() as conn:
            with conn.cursor() as cur:
                for chunk, emb in zip(chunks, embeddings, strict=True):
                    cur.execute(
                        """
                        INSERT INTO scada_knowledge_chunks
                            (id, source_file, doc_title, section_title, content, embedding)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            source_file = EXCLUDED.source_file,
                            doc_title = EXCLUDED.doc_title,
                            section_title = EXCLUDED.section_title,
                            content = EXCLUDED.content,
                            embedding = EXCLUDED.embedding;
                        """,
                        (
                            chunk.chunk_id,
                            chunk.source_file,
                            chunk.doc_title,
                            chunk.section_title,
                            chunk.content,
                            emb,
                        ),
                    )
        return len(chunks)

    def search(self, query_embedding: list[float], top_k: int = 4) -> list[RetrievedChunk]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        id,
                        source_file,
                        doc_title,
                        section_title,
                        content,
                        1 - (embedding <=> %s::vector) AS similarity
                    FROM scada_knowledge_chunks
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s;
                    """,
                    (query_embedding, query_embedding, top_k),
                )
                rows = cur.fetchall()
        return [
            RetrievedChunk(
                chunk_id=row[0],
                source_file=row[1],
                doc_title=row[2],
                section_title=row[3],
                content=row[4],
                score=round(float(row[5]), 4),
            )
            for row in rows
        ]

    def list_documents(self) -> list[dict[str, object]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT source_file, doc_title, COUNT(*) AS chunks
                    FROM scada_knowledge_chunks
                    GROUP BY source_file, doc_title
                    ORDER BY source_file ASC;
                    """
                )
                rows = cur.fetchall()
        return [
            {"source_file": row[0], "doc_title": row[1], "chunks": int(row[2])} for row in rows
        ]

    def count_chunks(self) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM scada_knowledge_chunks;")
                row = cur.fetchone()
                return int(row[0]) if row else 0
