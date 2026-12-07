output "artifact_registry_repository" {
  description = "Full Artifact Registry Docker repository path."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.docker_repo.repository_id}"
}

output "cloud_sql_connection_name" {
  description = "Cloud SQL PostgreSQL instance connection name."
  value       = google_sql_database_instance.pgvector.connection_name
}

output "mcp_server_url" {
  description = "Private Cloud Run URL for the MCP tool server (requires IAM OIDC auth)."
  value       = google_cloud_run_v2_service.mcp_server.uri
}

output "rag_api_url" {
  description = "Cloud Run URL for the SCADA & DSP Multi-Agent RAG API."
  value       = google_cloud_run_v2_service.rag_api.uri
}

output "rag_api_service_account" {
  description = "Service account email running the RAG API."
  value       = google_service_account.rag_api.email
}

output "mcp_server_service_account" {
  description = "Service account email running the private MCP server."
  value       = google_service_account.mcp_server.email
}
