from typing import Any, cast

import boto3

from app.core.config import get_settings


class S3Storage:
    """Handles document storage operations using AWS S3."""

    def __init__(self, client: Any = None) -> None:
        settings = get_settings()

        if not settings.s3_bucket_name:
            raise ValueError("S3_BUCKET_NAME is not configured.")

        self.bucket_name = settings.s3_bucket_name

        if bool(settings.aws_access_key_id) != bool(settings.aws_secret_access_key):
            raise ValueError(
                "Both AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be configured together."
            )

        if client is not None:
            self.client = client
        else:
            self.client = boto3.client(
                "s3",
                region_name=settings.aws_region,
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
            )

    def upload_file(
        self,
        file_content: bytes,
        storage_key: str,
        content_type: str,
    ) -> None:
        if not file_content:
            raise ValueError("File content cannot be empty.")

        if not storage_key or not storage_key.strip():
            raise ValueError("Storage key cannot be empty.")

        self.client.put_object(
            Bucket=self.bucket_name,
            Key=storage_key,
            Body=file_content,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )

    def delete_object(self, storage_key: str) -> None:
        """Delete an object from S3."""
        if not storage_key or not storage_key.strip():
            raise ValueError("Storage key cannot be empty.")

        self.client.delete_object(
            Bucket=self.bucket_name,
            Key=storage_key,
        )

    def download_file(self, storage_key: str) -> bytes:
        """Download a document from S3."""
        if not storage_key or not storage_key.strip():
            raise ValueError("Storage key cannot be empty.")

        try:
            response = self.client.get_object(
                Bucket=self.bucket_name,
                Key=storage_key,
            )

            file_content = cast(bytes, response["Body"].read())

            if not file_content:
                raise ValueError("Downloaded document is empty.")

            return file_content

        except Exception:
            raise
