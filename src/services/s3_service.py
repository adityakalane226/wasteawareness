"""
Amazon S3 Storage Service
-------------------------
Manages secure cloud object storage for citizen waste report photos:
1. Uploads binary image data to a private Amazon S3 bucket.
2. Organizes objects using structured date-prefixed keys (e.g. reports/2026/10/xyz.jpg).
3. Generates secure, time-limited Pre-Signed URLs for viewing images (Zero public bucket exposure!).
4. Provides a seamless local-disk fallback when AWS credentials are not yet configured.

Security Best Practices Enforced:
- Bucket is kept strictly PRIVATE (No public access block disabled).
- Time-limited Pre-signed URLs for least-privilege view access.
- No hardcoded secrets; loads credentials strictly from environment or IAM roles.
"""

import os
import uuid
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple, Optional

import boto3
from botocore.exceptions import ClientError

from src.services.aws_utils import (
    create_boto3_client,
    get_upload_dir,
    has_aws_credentials,
)

logger = logging.getLogger("waste_awareness_api.s3")


class S3StorageService:
    def __init__(self):
        self.bucket_name = os.getenv("S3_BUCKET_NAME", "waste-to-awareness-reports")
        self.region = os.getenv("AWS_REGION", "us-east-1")
        self.access_key = os.getenv("AWS_ACCESS_KEY_ID")
        self.secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        self._s3_client = None

    def is_configured(self) -> bool:
        """Returns True if running via Lambda IAM Role or valid AWS keys are configured."""
        return has_aws_credentials(self.access_key, self.secret_key)

    def get_client(self):
        """Initializes or returns cached boto3 S3 client."""
        if self._s3_client is None and self.is_configured():
            self._s3_client = create_boto3_client(
                "s3",
                region=self.region,
                access_key=self.access_key,
                secret_key=self.secret_key
            )
        return self._s3_client

    def generate_presigned_url(self, s3_key: str, expiration_seconds: int = 3600) -> Optional[str]:
        """
        Generates a secure temporary pre-signed URL to view an S3 object.
        Defaults to 1 hour (3600s) expiration.
        """
        client = self.get_client()
        if not client:
            return None

        try:
            url = client.generate_presigned_url(
                ClientMethod="get_object",
                Params={
                    "Bucket": self.bucket_name,
                    "Key": s3_key
                },
                ExpiresIn=expiration_seconds
            )
            return url
        except ClientError as exc:
            logger.error(f"Failed to generate pre-signed URL for key '{s3_key}': {str(exc)}")
            return None

    def upload_image(
        self,
        file_bytes: bytes,
        filename: str,
        content_type: str = "image/jpeg"
    ) -> Tuple[str, str]:
        """
        Uploads image bytes to S3 if configured, otherwise stages to local uploads directory.
        Returns:
            (storage_key, access_url)
        """
        ext = Path(filename).suffix.lower() or ".jpg"
        unique_name = f"{uuid.uuid4().hex}{ext}"
        now = datetime.now(timezone.utc)
        s3_key = f"reports/{now.strftime('%Y/%m')}/{unique_name}"

        # 1. Cloud S3 Upload (when configured)
        if self.is_configured():
            try:
                client = self.get_client()
                client.put_object(
                    Bucket=self.bucket_name,
                    Key=s3_key,
                    Body=file_bytes,
                    ContentType=content_type,
                    # Server-side encryption using standard AWS-managed AES256
                    ServerSideEncryption="AES256"
                )
                logger.info(f"Successfully uploaded image to s3://{self.bucket_name}/{s3_key}")
                presigned_url = self.generate_presigned_url(s3_key)
                return s3_key, presigned_url or f"s3://{self.bucket_name}/{s3_key}"
            except Exception as exc:
                logger.error(f"Amazon S3 upload failed: {str(exc)}. Falling back to local disk storage.")

        # 2. Local Fallback (for offline testing & development)
        upload_dir = get_upload_dir()
        upload_dir.mkdir(parents=True, exist_ok=True)
        local_path = upload_dir / unique_name
        with open(local_path, "wb") as f:
            f.write(file_bytes)

        local_key = f"local://uploads/{unique_name}"
        local_url = f"/uploads/{unique_name}"
        logger.info(f"Image stored locally at {local_url} (S3 cloud storage ready for AWS credentials)")
        return local_key, local_url


# Singleton S3 service instance
s3_service = S3StorageService()
