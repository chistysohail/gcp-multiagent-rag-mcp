variable "project_id" {
  description = "GCP project ID for all provisioned resources."
  type        = string
  default     = "project-05778878-b8ca-4804-b1f"
}

variable "region" {
  description = "Primary GCP region for Cloud Run, Artifact Registry, and Cloud SQL."
  type        = string
  default     = "us-central1"
}

variable "zone" {
  description = "Primary GCP zone for zonal Cloud SQL instance."
  type        = string
  default     = "us-central1-a"
}

variable "environment" {
  description = "Deployment environment label."
  type        = string
  default     = "portfolio"
}

variable "artifact_repo_id" {
  description = "Artifact Registry Docker repository ID."
  type        = string
  default     = "scada-rag-mcp"
}

variable "rag_image" {
  description = "Container image URI for the multi-agent RAG API."
  type        = string
  default     = "us-central1-docker.pkg.dev/project-05778878-b8ca-4804-b1f/scada-rag-mcp/scada-rag-api:latest"
}

variable "mcp_image" {
  description = "Container image URI for the private MCP tool server."
  type        = string
  default     = "us-central1-docker.pkg.dev/project-05778878-b8ca-4804-b1f/scada-rag-mcp/scada-mcp-server:latest"
}

variable "vertex_model" {
  description = "Vertex AI Gemini model name for engineering synthesis."
  type        = string
  default     = "gemini-2.5-flash"
}

variable "vertex_embedding_model" {
  description = "Vertex AI text embedding model name."
  type        = string
  default     = "text-embedding-004"
}

variable "allow_public_rag_api" {
  description = "Whether to grant unauthenticated invocation on the front-door RAG API for demo curl tests."
  type        = bool
  default     = true
}
