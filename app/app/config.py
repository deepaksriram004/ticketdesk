"""All configuration comes from environment variables. No secrets in code.

Secrets can be given two ways:
  1. Directly (DATABASE_URL, ADMIN_PASSWORD, SESSION_SECRET) - used on EC2 by start.sh,
     and locally via .env / docker-compose.
  2. By reference (DB_SECRET_ARN + DB_HOST/DB_PORT/DB_NAME, APP_SECRET_ARN) - the app
     reads Secrets Manager itself using its IAM role. Used on Elastic Beanstalk so no
     password ever appears in the environment configuration.
"""
import json
import logging
import os
import secrets
import urllib.parse

log = logging.getLogger("ticketdesk.config")

AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-2")


def _read_secret(arn: str) -> dict:
    import boto3  # credentials from the instance role
    client = boto3.client("secretsmanager", region_name=AWS_REGION)
    return json.loads(client.get_secret_value(SecretId=arn)["SecretString"])


def _db_url() -> str:
    url = os.getenv("DATABASE_URL", "")
    if not url and os.getenv("DB_SECRET_ARN"):
        creds = _read_secret(os.environ["DB_SECRET_ARN"])
        user = urllib.parse.quote(creds["username"], safe="")
        pwd = urllib.parse.quote(creds["password"], safe="")
        host = os.environ["DB_HOST"]
        port = os.getenv("DB_PORT", "5432")
        name = os.getenv("DB_NAME", "ticketdesk")
        url = f"postgresql://{user}:{pwd}@{host}:{port}/{name}"
        log.info("database credentials loaded from Secrets Manager")
    url = url or "sqlite:///./ticketdesk.db"
    # Use psycopg v3 driver for PostgreSQL URLs
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def _app_secrets() -> dict:
    arn = os.getenv("APP_SECRET_ARN")
    if arn and not (os.getenv("ADMIN_PASSWORD") and os.getenv("SESSION_SECRET")):
        log.info("app secrets loaded from Secrets Manager")
        return _read_secret(arn)
    return {}


_app = _app_secrets()


class Settings:
    APP_ENV = os.getenv("APP_ENV", "development")
    DATABASE_URL = _db_url()

    SESSION_SECRET = os.getenv("SESSION_SECRET") or _app.get("session_secret", "")

    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local")  # "s3" on AWS
    S3_BUCKET = os.getenv("S3_BUCKET", "")
    S3_PREFIX = "attachments/"
    AWS_REGION = AWS_REGION
    LOCAL_UPLOAD_DIR = os.getenv("LOCAL_UPLOAD_DIR", "./uploads")

    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME") or _app.get("admin_username", "admin")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD") or _app.get("admin_password", "")

    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
    ALLOWED_CONTENT_TYPES = {"image/png", "image/jpeg", "application/pdf", "text/plain"}


settings = Settings()

if not settings.SESSION_SECRET:
    if settings.APP_ENV == "production":
        raise RuntimeError("SESSION_SECRET must be set in production")
    settings.SESSION_SECRET = secrets.token_urlsafe(32)
    log.warning("SESSION_SECRET not set - using a random dev key (sessions reset on restart)")
