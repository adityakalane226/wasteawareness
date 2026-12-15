"""
AWS Environment & Client Utilities
----------------------------------
Centralizes AWS credential detection and boto3 client/resource creation.
Supports both:
1. Local Development: Explicit AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY from .env
2. AWS Lambda Execution: Automatic IAM Execution Role credentials (including AWS_SESSION_TOKEN)
"""

import os
from pathlib import Path
from typing import Optional
import boto3


def is_running_in_lambda() -> bool:
    """Returns True when executing inside an AWS Lambda runtime environment."""
    return bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME"))


def get_upload_dir() -> Path:
    """
    Returns writable directory for temporary image staging.
    AWS Lambda's deployment directory (/var/task) is read-only; only /tmp is writable.
    """
    if is_running_in_lambda():
        return Path("/tmp/uploads")
    return Path("uploads")


def has_aws_credentials(
    access_key: Optional[str] = None,
    secret_key: Optional[str] = None
) -> bool:
    """
    Returns True if running on AWS Lambda (via IAM Execution Role) or if valid
    non-placeholder explicit AWS keys are provided.
    """
    if is_running_in_lambda():
        return True

    key = access_key if access_key is not None else os.getenv("AWS_ACCESS_KEY_ID")
    secret = secret_key if secret_key is not None else os.getenv("AWS_SECRET_ACCESS_KEY")

    if not key or not secret:
        return False
    if key.startswith("your_") or secret.startswith("your_"):
        return False
    return True


def create_boto3_client(
    service_name: str,
    region: Optional[str] = None,
    access_key: Optional[str] = None,
    secret_key: Optional[str] = None
):
    """Creates a boto3 client using IAM role in Lambda or explicit keys locally."""
    aws_region = region or os.getenv("AWS_REGION", "us-east-1")
    if is_running_in_lambda():
        return boto3.client(service_name, region_name=aws_region)

    key = access_key if access_key is not None else os.getenv("AWS_ACCESS_KEY_ID")
    secret = secret_key if secret_key is not None else os.getenv("AWS_SECRET_ACCESS_KEY")
    if key and secret and not key.startswith("your_") and not secret.startswith("your_"):
        return boto3.client(
            service_name,
            region_name=aws_region,
            aws_access_key_id=key,
            aws_secret_access_key=secret
        )
    return boto3.client(service_name, region_name=aws_region)


def create_boto3_resource(
    service_name: str,
    region: Optional[str] = None,
    access_key: Optional[str] = None,
    secret_key: Optional[str] = None
):
    """Creates a boto3 resource using IAM role in Lambda or explicit keys locally."""
    aws_region = region or os.getenv("AWS_REGION", "us-east-1")
    if is_running_in_lambda():
        return boto3.resource(service_name, region_name=aws_region)

    key = access_key if access_key is not None else os.getenv("AWS_ACCESS_KEY_ID")
    secret = secret_key if secret_key is not None else os.getenv("AWS_SECRET_ACCESS_KEY")
    if key and secret and not key.startswith("your_") and not secret.startswith("your_"):
        return boto3.resource(
            service_name,
            region_name=aws_region,
            aws_access_key_id=key,
            aws_secret_access_key=secret
        )
    return boto3.resource(service_name, region_name=aws_region)
