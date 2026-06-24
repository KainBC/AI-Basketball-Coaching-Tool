from __future__ import annotations

import os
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


def download_from_r2(key: str, dest_path: str) -> None:
    """Download an R2 object to a local file."""
    bucket = os.environ["R2_BUCKET_NAME"]
    obj = _client().get_object(Bucket=bucket, Key=key)
    data = obj["Body"].read()
    with open(dest_path, "wb") as f:
        f.write(data)


def upload_to_r2(src_path: str, key: str) -> None:
    """Upload a local file to R2."""
    bucket = os.environ["R2_BUCKET_NAME"]
    _client().upload_file(src_path, bucket, key)
