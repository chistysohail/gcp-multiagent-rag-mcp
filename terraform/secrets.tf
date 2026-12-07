resource "random_password" "db_password" {
  length           = 24
  special          = true
  override_special = "!#$%&*()-_=+[]{}<>:?"
}

resource "google_secret_manager_secret" "db_password" {
  project   = var.project_id
  secret_id = "scada-rag-pg-password"

  replication {
    auto {}
  }

  labels = {
    project     = "gcp-multiagent-rag-mcp"
    environment = var.environment
  }

  depends_on = [google_project_service.enabled_apis]
}

resource "google_secret_manager_secret_version" "db_password" {
  secret      = google_secret_manager_secret.db_password.id
  secret_data = random_password.db_password.result
}
