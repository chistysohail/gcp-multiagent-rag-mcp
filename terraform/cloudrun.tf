# Private Cloud Run MCP Tool Server (IAM-authenticated only; NO allUsers binding)
resource "google_cloud_run_v2_service" "mcp_server" {
  project             = var.project_id
  name                = "scada-mcp-server"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account                  = google_service_account.mcp_server.email
    max_instance_request_concurrency = 10

    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }

    containers {
      image = var.mcp_image

      ports {
        container_port = 8081
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
      }

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }

      env {
        name  = "OTEL_EXPORTER_MODE"
        value = "gcp"
      }
    }
  }

  depends_on = [
    google_project_service.enabled_apis,
    google_project_iam_member.mcp_server_roles,
  ]
}

# Strictly enforce service-to-service IAM authentication: ONLY rag_api SA can invoke MCP server
resource "google_cloud_run_v2_service_iam_member" "rag_invokes_mcp" {
  project  = var.project_id
  location = google_cloud_run_v2_service.mcp_server.location
  name     = google_cloud_run_v2_service.mcp_server.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.rag_api.email}"
}

# Multi-Agent RAG API Cloud Run Service
resource "google_cloud_run_v2_service" "rag_api" {
  project             = var.project_id
  name                = "scada-rag-api"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account                  = google_service_account.rag_api.email
    max_instance_request_concurrency = 10

    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }

    volumes {
      name = "cloudsql"
      cloud_sql_instance {
        instances = [google_sql_database_instance.pgvector.connection_name]
      }
    }

    containers {
      image = var.rag_image

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
        cpu_idle = true
      }

      volume_mounts {
        name       = "cloudsql"
        mount_path = "/cloudsql"
      }

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }

      env {
        name  = "GCP_REGION"
        value = var.region
      }

      env {
        name  = "LLM_BACKEND"
        value = "vertex"
      }

      env {
        name  = "VERTEX_MODEL"
        value = var.vertex_model
      }

      env {
        name  = "VERTEX_EMBEDDING_MODEL"
        value = var.vertex_embedding_model
      }

      env {
        name  = "VECTOR_STORE_BACKEND"
        value = "pgvector"
      }

      env {
        name  = "CLOUD_SQL_CONNECTION_NAME"
        value = google_sql_database_instance.pgvector.connection_name
      }

      env {
        name  = "DB_NAME"
        value = google_sql_database.scada_rag.name
      }

      env {
        name  = "DB_USER"
        value = google_sql_user.scada_app.name
      }

      env {
        name = "DB_PASSWORD"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.db_password.secret_id
            version = "latest"
          }
        }
      }

      env {
        name  = "MCP_SERVER_URL"
        value = google_cloud_run_v2_service.mcp_server.uri
      }

      env {
        name  = "MCP_AUTH_MODE"
        value = "oidc"
      }

      env {
        name  = "OTEL_EXPORTER_MODE"
        value = "gcp"
      }
    }
  }

  depends_on = [
    google_project_service.enabled_apis,
    google_project_iam_member.rag_api_roles,
    google_secret_manager_secret_iam_member.rag_api_db_secret,
    google_secret_manager_secret_version.db_password,
    google_sql_user.scada_app,
    google_cloud_run_v2_service_iam_member.rag_invokes_mcp,
  ]
}

resource "google_cloud_run_v2_service_iam_member" "rag_api_public" {
  count    = var.allow_public_rag_api ? 1 : 0
  project  = var.project_id
  location = google_cloud_run_v2_service.rag_api.location
  name     = google_cloud_run_v2_service.rag_api.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
