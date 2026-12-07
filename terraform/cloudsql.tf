resource "random_id" "sql_suffix" {
  byte_length = 3
}

# Cost-guarded Cloud SQL PostgreSQL 16 instance for pgvector
# Guardrails: db-f1-micro, ZONAL (no HA), 10GB PD_HDD, no autoresize, no NAT/GKE
resource "google_sql_database_instance" "pgvector" {
  project             = var.project_id
  name                = "scada-pgvector-${random_id.sql_suffix.hex}"
  region              = var.region
  database_version    = "POSTGRES_16"
  deletion_protection = false

  settings {
    tier              = "db-f1-micro"
    availability_type = "ZONAL"
    disk_type         = "PD_HDD"
    disk_size         = 10
    disk_autoresize   = false
    edition           = "ENTERPRISE"

    location_preference {
      zone = var.zone
    }

    backup_configuration {
      enabled = false
    }

    ip_configuration {
      ipv4_enabled = true
    }

    user_labels = {
      project     = "gcp-multiagent-rag-mcp"
      environment = var.environment
    }
  }

  depends_on = [google_project_service.enabled_apis]
}

resource "google_sql_database" "scada_rag" {
  project         = var.project_id
  name            = "scada_rag"
  instance        = google_sql_database_instance.pgvector.name
  deletion_policy = "ABANDON"
}

resource "google_sql_user" "scada_app" {
  project         = var.project_id
  name            = "scada_app"
  instance        = google_sql_database_instance.pgvector.name
  password        = random_password.db_password.result
  deletion_policy = "ABANDON"
}
