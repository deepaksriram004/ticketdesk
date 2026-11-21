"""All configuration comes from environment variables. No secrets in code."""
import os
import secrets
import logging

log = logging.getLogger("ticketdesk.config")


def _db_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./ticketdesk.db")
    # Use psycopg v3 driver for PostgreSQL URLs
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


class Settings:
    APP_ENV = os.getenv("APP_ENV", "development")
    DATABASE_URL = _db_url()

    SESSION_SECRET = os.getenv("SESSION_SECRET") or ""

    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local")  # "s3" on AWS
    S3_BUCKET = os.getenv("S3_BUCKET", "")
    S3_PREFIX = "attachments/"
    AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-2")
    LOCAL_UPLOAD_DIR = os.getenv("LOCAL_UPLOAD_DIR", "./uploads")

    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
    ALLOWED_CONTENT_TYPES = {"image/png", "image/jpeg", "application/pdf", "text/plain"}


settings = Settings()

if not settings.SESSION_SECRET:
    if settings.APP_ENV == "production":
        raise RuntimeError("SESSION_SECRET must be set in production")
    settings.SESSION_SECRET = secrets.token_urlsafe(32)
    log.warning("SESSION_SECRET not set - using a random dev key (sessions reset on restart)")
