# Architecture & Interview Notes — Industrial SCADA & DSP Multi-Agent RAG + MCP

This document captures the architectural trade-offs, security model, observability design, and failure-handling patterns implemented in `gcp-multiagent-rag-mcp`.

---

## 1. Architecture Trade-Offs

### Cloud Run (Serverless Containers) vs. GKE
- **Choice**: Two independent Cloud Run v2 services (`scada-rag-api` and `scada-mcp-server`) with `min_instance_count = 0`, `max_instance_count = 2`, and `concurrency = 10`.
- **Why**: Zero idle compute cost, sub-minute deployments, native Cloud SQL Auth Proxy mounting (`/cloudsql/...`), and automatic TLS + IAM OIDC validation at the Google Front End without paying ~$73/mo+ for a GKE control plane and node pool.
- **Trade-Off**: Cold starts (~1–3s on scale-from-zero) when `min_instance_count = 0`. In production with strict SLA (< 500 ms P95), we would set `min_instance_count = 1` on both services.

### Cloud SQL PostgreSQL (`pgvector`) vs. Vertex AI Vector Search
- **Choice**: Cloud SQL PostgreSQL 16 (`db-f1-micro`, zonal, 10 GB HDD) with the `pgvector` extension and an HNSW cosine index (`vector_cosine_ops`).
- **Why**: For an engineering SOP corpus of hundreds to hundreds of thousands of chunks, `pgvector` eliminates the ~$200+/mo minimum spend of a dedicated managed vector index while letting structured metadata (`source_file`, `section_title`, asset tags) live in the same transactional database as embeddings.
- **Trade-Off**: At >10M vectors or strict single-digit millisecond global ANN queries, Vertex AI Vector Search or AlloyDB (`ScaNN` index) scales better.

### Cloud SQL Unix Socket Mount vs. Private Service Access + Serverless VPC Connector
- **Choice**: Cloud Run's built-in Cloud SQL Auth Proxy Unix socket volume mount (`/cloudsql/<project>:<region>:<instance>`).
- **Why**: Connections are automatically encrypted via mTLS by the Cloud SQL Auth Proxy using the runtime service account's `roles/cloudsql.client` IAM permission, without provisioning a VPC Serverless Connector or NAT Gateway.
- **Trade-Off**: In regulated enterprise OT/SCADA environments requiring strictly private RFC1918 IP-only databases (`ipv4_enabled = false`), Direct VPC Egress + Private Service Access would be enabled.

### Separate Private MCP Server vs. In-Process Python Functions
- **Choice**: Separate Cloud Run service (`scada-mcp-server`) implementing MCP JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`).
- **Why**: Decouples OT/SCADA telemetry access from the LLM orchestration tier. Multiple agents or teams can share the same audited MCP tool boundary, independently scale/patch telemetry connectors, and enforce least-privilege IAM per caller.
- **Trade-Off**: Adds one internal HTTP hop (~10–40 ms) and OIDC token fetch overhead (mitigated via `google-auth` token caching).

---

## 2. Multi-Agent LangGraph Design

Rather than letting a single monolithic LLM prompt hallucinate DSP arithmetic or invoke arbitrary code, the LangGraph `StateGraph` splits responsibilities across 4 deterministic/agentic nodes:

1. **`router_agent`**: Extracts asset IDs (`RTU-*`) and explicit sampling/signal frequencies, setting explicit routing flags (`needs_mcp`) so purely conceptual DSP questions skip the MCP network hop entirely.
2. **`rag_retriever_agent`**: Embeds the query (`text-embedding-004`, 768-dim) and retrieves top-$k$ chunks from `pgvector` via cosine distance (`<=>`).
3. **`mcp_tool_agent`** *(conditional)*: Calls `get_rtu_telemetry(rtu_id)` via authenticated JSON-RPC 2.0, then automatically chains the returned `sampling_rate_hz` and `dominant_signal_freq_hz` into `analyze_signal(...)` so Nyquist math is computed deterministically in Python—never guessed by an LLM.
4. **`synthesizer_agent`**: Passes retrieved SOP citations, raw telemetry, and exact DSP metrics to Vertex AI Gemini (`temperature = 0.2`) to produce a grounded, cited engineering assessment.

---

## 3. Security Architecture (IAM & Secret Manager)

- **Zero Static Keys**: Both Cloud Run services run under dedicated least-privilege service accounts (`scada-rag-api-sa` and `scada-mcp-server-sa`). No JSON service account keys are created or committed.
- **Service-to-Service IAM (OIDC) for Private MCP**:
  - `scada-mcp-server` has **no** `allUsers` IAM binding.
  - Terraform grants `roles/run.invoker` on `scada-mcp-server` **exclusively** to `scada-rag-api-sa`.
  - `rag_api/mcp_client.py` calls `google.oauth2.id_token.fetch_id_token(Request(), mcp_server_url)` to mint a short-lived Google-signed OIDC JWT targeting the MCP server's audience URL and attaches `Authorization: Bearer <token>`.
- **Secret Manager**:
  - Terraform generates a 24-character `random_password` for Cloud SQL (`scada_app`), stores it in `google_secret_manager_secret.db_password`, grants `roles/secretmanager.secretAccessor` **scoped to that single secret** (not project-wide) to `scada-rag-api-sa`, and mounts it at runtime via Cloud Run's `secret_key_ref`.
  - `rag_api/secrets.py` also supports runtime Secret Manager API lookups when running outside Cloud Run env injection.

---

## 4. Observability (OpenTelemetry + Cloud Trace + Cloud Logging)

- **Distributed Tracing**: Both FastAPI services initialize an OpenTelemetry `TracerProvider` with `CloudTraceSpanExporter` (`OTEL_EXPORTER_MODE=gcp`).
- **Cross-Service Context Propagation**: `HTTPXClientInstrumentor` automatically injects W3C `traceparent` headers into outbound MCP JSON-RPC calls, linking `agent.mcp_tool_agent` in `scada-rag-api` directly to `mcp.tools/call` spans inside `scada-mcp-server` under a single trace ID.
- **Per-Agent Spans**: Each LangGraph node wraps its execution in a child span (`agent.router`, `agent.rag_retriever`, `agent.mcp_tool_agent`, `agent.synthesizer`) with custom attributes (`agent.rtu_id`, `rag.chunks_retrieved`, `mcp.tool_call_count`, `llm.model_used`).
- **Log-to-Trace Correlation**: HTTP middleware emits structured JSON logs containing `latency_ms`, `status_code`, `trace_id`, and `logging.googleapis.com/trace`, allowing one-click navigation between Cloud Logging entries and Cloud Trace waterfalls.

---

## 5. Failure Handling & Resilience

| Failure Scenario | System Behavior |
| --- | --- |
| **Private MCP Server Timeout / 5xx** | `mcp_tool_agent` catches `MCPClientError`/network exceptions with a bounded 15s timeout, logs the error into `mcp_errors`, and degrades gracefully—returning a valid HTTP 200 response with RAG SOP guidance and explicit notice that live telemetry was unavailable. |
| **Invalid DSP Inputs (`fs <= 0` or `f_sig < 0`)** | MCP server validates parameters before math execution and returns a standards-compliant JSON-RPC `-32602` (`Invalid params`) error without crashing. |
| **Vertex AI Transient Error / Quota Exhaustion** | Both `EmbeddingClient` and `GeminiSynthesizer` catch API errors and degrade gracefully to deterministic local synthesis/fallback while preserving exact MCP tool telemetry & DSP calculations, logging a warning for alerting. |
| **Cold Start / Empty Database** | FastAPI's `lifespan` hook runs idempotent `CREATE EXTENSION IF NOT EXISTS vector`, creates the HNSW table/index, and auto-seeds `data/docs/*.md` if `count_chunks() == 0` (`ON CONFLICT DO UPDATE`). |
| **Cost Runaway Protection** | Hard caps in Terraform (`max_instance_count = 2`, `concurrency = 10`, `db-f1-micro` with `disk_autoresize = false`) plus documented `terraform destroy` cleanup. |
