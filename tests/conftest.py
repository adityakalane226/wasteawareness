"""
Pytest Fixture Configuration
Ensures unit tests run fast and offline without touching real AWS resources or
consuming AWS Free Tier quota.
"""

import os
import pytest


@pytest.fixture(autouse=True)
def isolate_aws_env(monkeypatch):
    if os.getenv("RUN_LIVE_AWS_TESTS") == "1":
        return

    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "your_aws_access_key_here")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "your_aws_secret_key_here")
    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    monkeypatch.setenv("SNS_TOPIC_ARN", "")
    monkeypatch.setenv("MAKE_WEBHOOK_URL", "")

    # Reset cached singleton AWS clients so tests stay offline
    from src.services.s3_service import s3_service
    from src.services.dynamodb_service import dynamo_repository
    from src.services.polly_service import polly_service

    s3_service.access_key = "your_aws_access_key_here"
    s3_service.secret_key = "your_aws_secret_key_here"
    s3_service._s3_client = None

    dynamo_repository.access_key = "your_aws_access_key_here"
    dynamo_repository.secret_key = "your_aws_secret_key_here"
    dynamo_repository._dynamodb_resource = None
    dynamo_repository._table = None

    polly_service._client = None
