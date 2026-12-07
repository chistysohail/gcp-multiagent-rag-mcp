"""GCP Secret Manager integration and Cloud SQL PostgreSQL DSN builder."""

from __future__ import annotations

import logging
from urllib.parse import quote_plus

from rag_api.config import Settings

logger = logging.getLogger("scada.rag_api.secrets")


def access_secret_version(secret_resource_name: str) -> str:
    """Fetch a secret payload from GCP Secret Manager.

    Args:
        secret_resource_name: Full resource path like
            'projects/<project>/secrets/<secret>/versions/latest'.
    """
    from google.cloud import secretmanager

    client = secretmanager.SecretManagerServiceClient()
    response = client.access_secret_version(request={"name": secret_resource_name})
    return response.payload.data.decode("utf-8").strip()


def resolve_db_password(settings: Settings) -> str:
    """Resolve DB password from env var (Cloud Run Secret Manager mount) or Secret Manager API."""
    if settings.db_password:
        return settings.db_password

    if settings.db_password_secret_name:
        resource_name = settings.db_password_secret_name
        if not resource_name.startswith("projects/"):
            resource_name = (
                f"projects/{settings.gcp_project_id}/secrets/{resource_name}/versions/latest"
            )
        logger.info("Fetching database password from GCP Secret Manager: %s", resource_name)
        return access_secret_version(resource_name)

    return ""


def build_database_url(settings: Settings) -> str:
    """Construct PostgreSQL connection URI supporting both Cloud SQL Unix sockets and TCP."""
    if settings.database_url:
        return settings.database_url

    password = resolve_db_password(settings)
    user_enc = quote_plus(settings.db_user)
    pwd_enc = quote_plus(password)

    if settings.cloud_sql_connection_name:
        socket_dir = f"/cloudsql/{settings.cloud_sql_connection_name}"
        return f"postgresql://{user_enc}:{pwd_enc}@/{settings.db_name}?host={socket_dir}"

    return (
        f"postgresql://{user_enc}:{pwd_enc}@"
        f"{settings.db_host}:{settings.db_port}/{settings.db_name}"
    )
