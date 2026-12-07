"""FastAPI entrypoint for the Industrial SCADA & DSP Multi-Agent RAG Service."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from rag_api.config import Settings
from rag_api.embeddings import EmbeddingClient
from rag_api.graph import build_engineering_graph
from rag_api.llm import GeminiSynthesizer
from rag_api.mcp_client import MCPClient
from rag_api.secrets import build_database_url
from rag_api.telemetry import get_current_trace_id, setup_telemetry, structured_logging_middleware
from rag_api.vectorstore import (
    InMemoryVectorStore,
    PgVectorStore,
    VectorStore,
    load_and_chunk_markdown_docs,
)

logger = logging.getLogger("scada.rag_api")


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, description="SCADA or DSP engineering question.")
    rtu_id: str | None = Field(default=None, description="Optional RTU ID override.")
    sampling_rate_hz: float | None = Field(default=None, gt=0)
    signal_freq_hz: float | None = Field(default=None, ge=0)


class QueryResponse(BaseModel):
    answer: str
    model_used: str
    route: list[str]
    citations: list[dict[str, Any]]
    mcp_tool_calls: list[dict[str, Any]]
    telemetry: dict[str, Any] | None = None
    dsp_analysis: dict[str, Any] | None = None
    mcp_errors: list[str] = Field(default_factory=list)
    trace_id: str
    latency_ms: float


def _build_vector_store(settings: Settings) -> VectorStore:
    if settings.vector_store_backend.lower() == "pgvector":
        dsn = build_database_url(settings)
        return PgVectorStore(database_url=dsn, embedding_dim=settings.embedding_dim)
    return InMemoryVectorStore()


def create_app(
    settings: Settings | None = None,
    vector_store: VectorStore | None = None,
    embedding_client: EmbeddingClient | None = None,
    mcp_client: MCPClient | None = None,
    synthesizer: GeminiSynthesizer | None = None,
) -> FastAPI:
    cfg = settings or Settings()
    store = vector_store or _build_vector_store(cfg)
    embedder = embedding_client or EmbeddingClient(cfg)
    mcp = mcp_client or MCPClient(
        base_url=cfg.mcp_server_url,
        auth_mode=cfg.mcp_auth_mode,
        timeout_seconds=cfg.mcp_timeout_seconds,
    )
    llm = synthesizer or GeminiSynthesizer(cfg)
    compiled_graph = build_engineering_graph(
        vector_store=store,
        embedding_client=embedder,
        mcp_client=mcp,
        synthesizer=llm,
        top_k=cfg.rag_top_k,
    )

    def seed_documents() -> dict[str, Any]:
        store.initialize()
        chunks = load_and_chunk_markdown_docs(cfg.docs_dir)
        embeddings = embedder.embed_texts(
            [f"{c.doc_title}\n{c.section_title}\n{c.content}" for c in chunks]
        )
        ingested = store.upsert_chunks(chunks, embeddings)
        return {
            "status": "ok",
            "backend": store.backend_name,
            "documents_indexed": len(store.list_documents()),
            "chunks_ingested": ingested,
        }

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            store.initialize()
            if cfg.auto_seed and store.count_chunks() == 0:
                result = seed_documents()
                logger.info("Auto-seeded SCADA/DSP knowledge base: %s", result)
        except Exception as exc:  # pragma: no cover - defensive startup log
            logger.error("Vector store initialization/seeding failed on startup: %s", exc)
        yield

    app = FastAPI(
        title="Industrial SCADA & DSP Multi-Agent RAG Assistant",
        version="1.0.0",
        description=(
            "LangGraph multi-agent RAG service backed by Vertex AI (Gemini), "
            "Cloud SQL pgvector, Secret Manager, OpenTelemetry Cloud Trace, and a "
            "private IAM-authenticated Cloud Run MCP tool server."
        ),
        lifespan=lifespan,
    )

    setup_telemetry(
        app,
        service_name="scada-rag-api",
        exporter_mode=cfg.otel_exporter_mode,
        gcp_project_id=cfg.gcp_project_id,
    )
    app.middleware("http")(structured_logging_middleware)

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "scada-rag-api",
            "vector_store_backend": store.backend_name,
            "indexed_chunks": store.count_chunks(),
            "llm_backend": cfg.llm_backend,
            "vertex_model": cfg.vertex_model,
            "mcp_server_url": cfg.mcp_server_url,
            "mcp_auth_mode": cfg.mcp_auth_mode,
        }

    @app.get("/api/v1/docs")
    async def list_docs() -> dict[str, Any]:
        docs = store.list_documents()
        return {"backend": store.backend_name, "document_count": len(docs), "documents": docs}

    @app.post("/api/v1/ingest")
    async def ingest_docs() -> dict[str, Any]:
        try:
            return seed_documents()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/query", response_model=QueryResponse)
    async def query_assistant(req: QueryRequest) -> QueryResponse:
        start = time.perf_counter()
        initial_state = {
            "question": req.question,
            "rtu_id": req.rtu_id,
            "sampling_rate_hz": req.sampling_rate_hz,
            "signal_freq_hz": req.signal_freq_hz,
        }
        final_state = await compiled_graph.ainvoke(initial_state)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        return QueryResponse(
            answer=final_state["answer"],
            model_used=final_state.get("model_used", "unknown"),
            route=final_state.get("route", []),
            citations=final_state.get("citations", []),
            mcp_tool_calls=final_state.get("mcp_tool_calls", []),
            telemetry=final_state.get("telemetry"),
            dsp_analysis=final_state.get("dsp_analysis"),
            mcp_errors=final_state.get("mcp_errors", []),
            trace_id=get_current_trace_id(),
            latency_ms=latency_ms,
        )

    return app


app = create_app()
