resource "google_service_account" "rag_api" {
  project      = var.project_id
  account_id   = "scada-rag-api-sa"
  display_name = "SCADA Multi-Agent RAG API Runtime SA"
  description  = "Least-privilege service account for Cloud Run RAG API (Vertex AI, Cloud SQL, Trace, MCP invoker)."

  depends_on = [google_project_service.enabled_apis]
}

resource "google_service_account" "mcp_server" {
  project      = var.project_id
  account_id   = "scada-mcp-server-sa"
  display_name = "SCADA Private MCP Server Runtime SA"
  description  = "Least-privilege service account for the private Cloud Run MCP tool server."

  depends_on = [google_project_service.enabled_apis]
}

locals {
  rag_api_project_roles = toset([
    "roles/aiplatform.user",
    "roles/cloudsql.client",
    "roles/cloudtrace.agent",
    "roles/logging.logWriter",
  ])

  mcp_server_project_roles = toset([
    "roles/cloudtrace.agent",
    "roles/logging.logWriter",
  ])
}

resource "google_project_iam_member" "rag_api_roles" {
  for_each = local.rag_api_project_roles
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.rag_api.email}"
}

resource "google_project_iam_member" "mcp_server_roles" {
  for_each = local.mcp_server_project_roles
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.mcp_server.email}"
}

# Scoped secret access: only the RAG API SA may read the Cloud SQL DB password secret
resource "google_secret_manager_secret_iam_member" "rag_api_db_secret" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.db_password.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.rag_api.email}"
}
