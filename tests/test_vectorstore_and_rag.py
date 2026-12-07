"""Unit & integration tests for markdown chunking, embeddings, pgvector, and secrets."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from rag_api.config import Settings
from rag_api.embeddings import EmbeddingClient
from rag_api.secrets import build_database_url, resolve_db_password
from rag_api.vectorstore import (
    InMemoryVectorStore,
    PgVectorStore,
    load_and_chunk_markdown_docs,
)

DOCS_DIR = Path(__file__).resolve().parent.parent / "data" / "docs"


def test_load_and_chunk_markdown_docs():
    chunks = load_and_chunk_markdown_docs(DOCS_DIR)
    source_files = {c.source_file for c in chunks}
    assert 5 <= len(source_files) <= 10
    assert len(source_files) == 8
    assert len(chunks) >= 20


def test_offline_embeddings_normalized_and_deterministic():
    settings = Settings(llm_backend="offline")
    embedder = EmbeddingClient(settings)
    v1 = embedder.embed_query("Nyquist sampling theorem aliasing frequency")
    v2 = embedder.embed_query("Nyquist sampling theorem aliasing frequency")
    assert len(v1) == 768
    assert v1 == v2
    assert np.linalg.norm(v1) == pytest.approx(1.0, abs=1e-4)


def test_in_memory_vector_store_retrieval_relevance():
    settings = Settings(llm_backend="offline")
    embedder = EmbeddingClient(settings)
    store = InMemoryVectorStore()
    chunks = load_and_chunk_markdown_docs(DOCS_DIR)
    vectors = embedder.embed_texts(
        [f"{c.doc_title}\n{c.section_title}\n{c.content}" for c in chunks]
    )
    store.upsert_chunks(chunks, vectors)

    assert store.count_chunks() == len(chunks)
    assert len(store.list_documents()) == 8

    nyquist_hits = store.search(
        embedder.embed_query("Nyquist limit folded alias frequency anti-aliasing guard band"),
        top_k=3,
    )
    assert nyquist_hits[0].source_file == "02_nyquist_shannon_sampling_theorem.md"

    fft_hits = store.search(
        embedder.embed_query("FFT spectral leakage Hann window Flat-Top frequency resolution"),
        top_k=3,
    )
    assert fft_hits[0].source_file == "03_fft_spectral_analysis_vibration.md"

    noise_hits = store.search(
        embedder.embed_query(
            "Gaussian sensor noise SNR dB 3 sigma alarm deadband ensemble averaging"
        ),
        top_k=3,
    )
    assert noise_hits[0].source_file == "04_sensor_noise_probability_statistics.md"


def test_build_database_url_modes():
    tcp_settings = Settings(
        db_user="scada_app",
        db_password="p@ss/word",
        db_host="10.0.0.5",
        db_port=5432,
        db_name="scada_rag",
    )
    tcp_dsn = build_database_url(tcp_settings)
    assert tcp_dsn == "postgresql://scada_app:p%40ss%2Fword@10.0.0.5:5432/scada_rag"

    socket_settings = Settings(
        db_user="scada_app",
        db_password="secret",
        db_name="scada_rag",
        cloud_sql_connection_name="project-05778878-b8ca-4804-b1f:us-central1:scada-pgvector",
    )
    socket_dsn = build_database_url(socket_settings)
    assert (
        socket_dsn
        == "postgresql://scada_app:secret@/scada_rag?host=/cloudsql/project-05778878-b8ca-4804-b1f:us-central1:scada-pgvector"
    )


def test_resolve_db_password_from_secret_manager():
    settings = Settings(
        gcp_project_id="project-05778878-b8ca-4804-b1f",
        db_password=None,
        db_password_secret_name="scada-rag-pg-password",
    )
    with patch("rag_api.secrets.access_secret_version", return_value="from-secret-mgr") as mock_sm:
        pwd = resolve_db_password(settings)
    assert pwd == "from-secret-mgr"
    mock_sm.assert_called_once_with(
        "projects/project-05778878-b8ca-4804-b1f/secrets/scada-rag-pg-password/versions/latest"
    )


def test_pgvector_store_sql_contract_mocked():
    """Verify PgVectorStore creates vector extension, HNSW index, upserts, and queries."""
    fake_cursor = MagicMock()
    fake_cursor.fetchall.return_value = [
        (
            "02_nyquist::chunk-00",
            "02_nyquist_shannon_sampling_theorem.md",
            "Nyquist",
            "Theorem",
            "fs > 2 * fmax",
            0.9123,
        )
    ]
    fake_cursor.__enter__.return_value = fake_cursor

    fake_conn = MagicMock()
    fake_conn.cursor.return_value = fake_cursor
    fake_conn.__enter__.return_value = fake_conn

    store = PgVectorStore("postgresql://scada_app:pass@localhost:5432/scada_rag", embedding_dim=768)
    with patch.object(store, "_connect", return_value=fake_conn):
        store.initialize()
        hits = store.search([0.1] * 768, top_k=2)

    assert len(hits) == 1
    assert hits[0].score == 0.9123
    executed_sql = " ".join(str(call.args[0]) for call in fake_conn.execute.call_args_list)
    assert "CREATE TABLE IF NOT EXISTS scada_knowledge_chunks" in executed_sql
    assert "USING hnsw" in executed_sql


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL (pgvector/pgvector:pg16 container) for live pgvector test.",
)
def test_pgvector_live_container_integration():
    """Real PostgreSQL + pgvector integration test (runs in Docker Compose and CI)."""
    dsn = os.environ["TEST_DATABASE_URL"]
    settings = Settings(llm_backend="offline")
    embedder = EmbeddingClient(settings)
    store = PgVectorStore(database_url=dsn, embedding_dim=768)
    store.initialize()

    chunks = load_and_chunk_markdown_docs(DOCS_DIR)
    embeddings = embedder.embed_texts(
        [f"{c.doc_title}\n{c.section_title}\n{c.content}" for c in chunks]
    )
    ingested = store.upsert_chunks(chunks, embeddings)

    assert ingested == len(chunks)
    assert store.count_chunks() >= len(chunks)
    results = store.search(
        embedder.embed_query("Nyquist limit folded alias frequency anti-aliasing guard band"),
        top_k=3,
    )
    assert len(results) == 3
    assert results[0].source_file == "02_nyquist_shannon_sampling_theorem.md"
