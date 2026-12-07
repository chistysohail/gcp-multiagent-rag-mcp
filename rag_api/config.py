"""Application configuration loaded from environment variables and GCP Secret Manager."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    gcp_project_id: str = "project-05778878-b8ca-4804-b1f"
    gcp_region: str = "us-central1"

    # LLM & Embedding configuration ("vertex" or "offline")
    llm_backend: str = "offline"
    vertex_model: str = "gemini-2.5-flash"
    vertex_embedding_model: str = "text-embedding-004"
    embedding_dim: int = 768

    # Vector store ("pgvector" or "memory")
    vector_store_backend: str = "memory"
    database_url: str | None = None
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "scada_rag"
    db_user: str = "scada_app"
    db_password: str | None = None
    db_password_secret_name: str | None = None
    cloud_sql_connection_name: str | None = None

    # Private MCP Server
    mcp_server_url: str = "http://localhost:8081"
    mcp_auth_mode: str = "none"  # "oidc" on Cloud Run, "none" locally
    mcp_timeout_seconds: float = 15.0

    # OpenTelemetry ("gcp", "console", or "none")
    otel_exporter_mode: str = "none"

    # Knowledge Base path
    docs_dir: str = str(Path(__file__).resolve().parent.parent / "data" / "docs")
    rag_top_k: int = 4
    auto_seed: bool = True
