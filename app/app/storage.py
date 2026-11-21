"""File storage: S3 on AWS, local disk for development."""
import os
import re
import uuid
from pathlib import Path

from .config import settings


def safe_filename(name: str) -> str:
    name = os.path.basename(name or "file")
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name[:150] or "file"


def build_key(ticket_id: int, filename: str) -> str:
    return f"{settings.S3_PREFIX}{ticket_id}/{uuid.uuid4().hex}-{safe_filename(filename)}"


class S3Storage:
    def __init__(self):
        import boto3  # credentials come from the EC2 instance role, never from code
        self.client = boto3.client("s3", region_name=settings.AWS_REGION)
        self.bucket = settings.S3_BUCKET

    def save(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket, Key=key, Body=data,
            ContentType=content_type, ServerSideEncryption="AES256",
        )

    def download_url(self, key: str, filename: str) -> str:
        # Short-lived presigned URL; bucket itself stays private
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key,
                    "ResponseContentDisposition": f'attachment; filename="{filename}"'},
            ExpiresIn=300,
        )

    def ping(self) -> bool:
        self.client.list_objects_v2(Bucket=self.bucket, Prefix=settings.S3_PREFIX, MaxKeys=1)
        return True


class LocalStorage:
    def __init__(self):
        self.root = Path(settings.LOCAL_UPLOAD_DIR)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("invalid key")
        return p

    def save(self, key: str, data: bytes, content_type: str) -> None:
        p = self.path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def download_url(self, key: str, filename: str) -> str | None:
        return None  # served directly by the app

    def ping(self) -> bool:
        return self.root.exists()


_storage = None


def get_storage():
    global _storage
    if _storage is None:
        _storage = S3Storage() if settings.STORAGE_BACKEND == "s3" else LocalStorage()
    return _storage
