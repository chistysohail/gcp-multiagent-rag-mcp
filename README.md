# Industrial SCADA & Signal Processing (DSP) Multi-Agent RAG + Private MCP on GCP

An engineering assistant built with **FastAPI**, **LangGraph**, **Vertex AI (Gemini + text-embedding-004)**, **Cloud SQL for PostgreSQL (`pgvector`)**, **GCP Secret Manager**, **OpenTelemetry (Cloud Trace)**, and a **private IAM-authenticated Cloud Run MCP Tool Server**.

It combines grounded retrieval over 8 SCADA/PLC/DSP engineering SOP documents with live tool execution (`get_rtu_telemetry` and `analyze_signal`) to diagnose industrial vibration alarms, detect Nyquist-Shannon aliasing, and recommend hardware/DSP remediations.

---

## Architecture

```mermaid
flowchart LR
    User["SCADA / DSP Engineer<br/>(curl / API Client)"] --> RagAPI["Cloud Run: scada-rag-api<br/>FastAPI + LangGraph<br/>max_instances=2, concurrency=10"]

    subgraph Agents["LangGraph Multi-Agent Workflow"]
        direction TB
        Router["1. Router Agent<br/>Intent & RTU/Freq Extraction"]
        Retriever["2. RAG Retriever Agent<br/>pgvector Cosine Search"]
        MCPAgent["3. MCP Tool Agent<br/>OIDC S2S Tool Chaining"]
        Synth["4. Synthesizer Agent<br/>Vertex AI Gemini"]
        Router --> Retriever
        Retriever -->|RTU or Freq detected| MCPAgent
        Retriever -->|KB-only query| Synth
        MCPAgent --> Synth
    end

    RagAPI --> Router
    Retriever -->|"Cloud SQL Unix Socket<br/>(/cloudsql/...)"| CloudSQL[("Cloud SQL PostgreSQL 16<br/>pgvector HNSW<br/>db-f1-micro, Zonal, 10GB HDD")]
    Synth -->|"IAM: aiplatform.user"| VertexAI["Vertex AI<br/>Gemini + text-embedding-004"]
    MCPAgent -->|"IAM OIDC ID Token<br/>(roles/run.invoker)"| MCPServer["Private Cloud Run: scada-mcp-server<br/>JSON-RPC 2.0 MCP<br/>get_rtu_telemetry & analyze_signal"]

    SecretMgr["GCP Secret Manager<br/>scada-rag-pg-password"] -.->|"Secret Env Mount"| RagAPI
    RagAPI -.->|"OpenTelemetry Traces +<br/>Correlated JSON Logs"| Obs["Cloud Trace &<br/>Cloud Logging"]
    MCPServer -.->|"W3C traceparent<br/>Child Spans"| Obs
```

---

## Domain & Capabilities

### 1. Seeded Knowledge Base (`data/docs/` — 8 Reference Documents)
- `01_scada_plc_rtu_alarm_troubleshooting.md` — ISA-18.2 alarm priority tiers, PLC watchdog timers, 4–20 mA faults, spurious vibration triage.
- `02_nyquist_shannon_sampling_theorem.md` — Nyquist limit ($f_s / 2$), folded alias frequency formula, 2.5x anti-aliasing guard bands, PLC scan-time limits.
- `03_fft_spectral_analysis_vibration.md` — FFT frequency resolution ($\Delta f = f_s / N$), Hann vs Flat-Top windowing, bearing & shaft harmonics.
- `04_sensor_noise_probability_statistics.md` — AWGN Gaussian noise, SNR in dB, $3\sigma$ alarm deadbands, $\sqrt{N}$ ensemble averaging.
- `05_anti_aliasing_digital_filters.md` — Analog Butterworth/Bessel/Chebyshev front-ends vs post-ADC FIR/IIR/notch filters.
- `06_dnp3_modbus_telemetry_integrity.md` — Modbus polling jitter vs DNP3 time-stamped buffered acquisition & SOE.
- `07_rotating_machinery_condition_monitoring.md` — Pump blade-pass frequency & cavitation, turbine oil whirl, compressor surge.
- `08_kalman_and_moving_average_denoising.md` — MA, EWMA, and 1D Kalman filters for noisy industrial transmitters.

### 2. Private MCP Tool Server (`mcp_server/`)
Exposed via standard MCP JSON-RPC 2.0 (`POST /mcp` supporting `initialize`, `tools/list`, `tools/call`) on a private Cloud Run service requiring IAM authentication:
1. **`get_rtu_telemetry(rtu_id)`** — Returns simulated PLC/RTU telemetry (`sampling_rate_hz`, `dominant_signal_freq_hz`, `snr_db`, sensor readings, and active SCADA alarms). For example, `RTU-PUMP-01` samples a 72 Hz blade-pass vibration at 100 Hz, creating a false 28 Hz alias alarm.
2. **`analyze_signal(sampling_rate_hz, signal_freq_hz)`** — Computes Nyquist limit, aliasing detection, exact folded apparent frequency $|f_{\text{sig}} - k f_s|$, practical 2.5x minimum sampling rate, analog filter cutoff ($0.4 f_s$), and engineering actions.

---

## Local Setup & Testing

### 1. Run Unit & Integration Tests (Virtualenv)
```bash
source ~/venv/bin/activate
pip install -r requirements.txt
ruff check rag_api mcp_server tests
pytest -v
```

### 2. Run Full Stack Locally with Containerized `pgvector`
```bash
docker compose up --build -d
# Verify RAG API + pgvector + MCP server
curl -s http://localhost:8080/health | jq
# Run real pgvector integration test
TEST_DATABASE_URL="postgresql://scada_app:localdevpassword@localhost:5432/scada_rag" pytest -v
```

---

## GCP Deployment (Terraform + Cloud Run)

### Cost Guardrails Enforced in `/terraform`
- **Cloud Run (`scada-rag-api` & `scada-mcp-server`)**: `min_instance_count = 0`, `max_instance_count = 2`, `max_instance_request_concurrency = 10`.
- **Cloud SQL (`POSTGRES_16` + `pgvector`)**: `tier = "db-f1-micro"`, `availability_type = "ZONAL"` (no HA), `disk_size = 10` GB, `disk_type = "PD_HDD"`, `disk_autoresize = false`.
- **Zero Expensive Networking**: No NAT Gateways, no GKE clusters, no VPC Serverless Connectors (Cloud SQL connects via native Cloud Run Unix socket `/cloudsql/...`).

### Provisioning Steps
```bash
# 1. Validate & plan Terraform
cd terraform
terraform fmt -check -recursive
terraform init
terraform validate
terraform plan

# 2. Create Artifact Registry repo first, then build & push container images
terraform apply -target=google_artifact_registry_repository.docker_repo -auto-approve

gcloud builds submit --tag us-central1-docker.pkg.dev/project-05778878-b8ca-4804-b1f/scada-rag-mcp/scada-mcp-server:latest -f mcp_server/Dockerfile ..
gcloud builds submit --tag us-central1-docker.pkg.dev/project-05778878-b8ca-4804-b1f/scada-rag-mcp/scada-rag-api:latest -f rag_api/Dockerfile ..

# 3. Deploy Cloud SQL, Secret Manager, IAM, and both Cloud Run services
terraform apply -auto-approve
```

### Sample API Queries
```bash
RAG_URL=$(terraform -chdir=terraform output -raw rag_api_url)

# Query 1: Pure RAG (FFT & Windowing)
curl -s -X POST "$RAG_URL/api/v1/query" \
  -H "Content-Type: application/json" \
  -d '{"question": "When should I use a Hann window vs a Flat-Top window for SCADA vibration FFT analysis?"}'

# Query 2: Multi-Agent RAG + Private MCP Chain (get_rtu_telemetry -> analyze_signal)
curl -s -X POST "$RAG_URL/api/v1/query" \
  -H "Content-Type: application/json" \
  -d '{"question": "Troubleshoot the active vibration alarm on RTU-PUMP-01 and check for Nyquist aliasing."}'

# Query 3: Direct DSP Aliasing Calculation + Sensor Noise Guidance
curl -s -X POST "$RAG_URL/api/v1/query" \
  -H "Content-Type: application/json" \
  -d '{"question": "Analyze a signal frequency of 300 Hz captured at a sampling rate of 400 Hz and advise on alarm deadbands."}'
```

---

## Cost Cleanup (Teardown)

Always destroy billable GCP resources (Cloud SQL instance, Cloud Run services, Secret Manager secrets, Artifact Registry repository) after testing:

```bash
cd terraform
terraform destroy -auto-approve
```

---

## Evidence & Documentation

- Architecture & Interview Deep-Dive: [`docs/INTERVIEW_NOTES.md`](docs/INTERVIEW_NOTES.md)
- Pytest Verification Log: [`docs/evidence/test_results.txt`](docs/evidence/test_results.txt)
- Terraform Format/Validate/Plan Output: [`docs/evidence/terraform_plan.txt`](docs/evidence/terraform_plan.txt)
- Live Cloud Run API Evidence: [`docs/evidence/live_api_evidence.json`](docs/evidence/live_api_evidence.json)
- Cloud Trace / Cloud Logging Latency Evidence: [`docs/evidence/observability_log.txt`](docs/evidence/observability_log.txt)
- Terraform Teardown Log: [`docs/evidence/teardown.log`](docs/evidence/teardown.log)
