from __future__ import annotations

import os
import uuid
import boto3
from botocore.config import Config


def _client():
    return boto3.client(
        "s3",
        endpoint_url=os.environ["R2_ENDPOINT_URL"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4"),
    )


def generate_presigned_upload_url(filename: str) -> tuple[str, str]:
    """Return (presigned_url, object_key) for a direct R2 upload."""
    ext = filename.rsplit(".", 1)[-1] if "." in filename else "mov"
    key = f"uploads/raw/{uuid.uuid4()}.{ext}"
    url = _client().generate_presigned_url(
        "put_object",
        Params={"Bucket": os.environ["R2_BUCKET_NAME"], "Key": key},
        ExpiresIn=3600,
    )
    return url, key


def delete_from_r2(key: str) -> None:
    """Delete an object from R2. Raises on failure (callers may treat as best-effort)."""
    _client().delete_object(Bucket=os.environ["R2_BUCKET_NAME"], Key=key)


def generate_presigned_get_url(key: str, expires: int = 3600) -> str:
    """Return a presigned GET URL for an R2 object."""
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": os.environ["R2_BUCKET_NAME"], "Key": key},
        ExpiresIn=expires,
    )
