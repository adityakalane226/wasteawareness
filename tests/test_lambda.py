"""
Automated Tests for Phase 7: AWS Lambda Handler & Serverless Configuration
Simulates real Amazon API Gateway HTTP API (v2) events hitting Mangum + FastAPI.
"""

import json
from pathlib import Path
from types import SimpleNamespace

from src.lambda_handler import handler
from src.services.aws_utils import get_upload_dir, has_aws_credentials, is_running_in_lambda


def _build_apigw_v2_event(method: str, path: str, body: dict = None) -> dict:
    """Constructs a minimal AWS API Gateway HTTP API v2.0 payload event."""
    headers = {"host": "api.waste-awareness.example.com"}
    raw_body = None
    if body is not None:
        raw_body = json.dumps(body)
        headers["content-type"] = "application/json"

    return {
        "version": "2.0",
        "routeKey": f"{method} {path}",
        "rawPath": path,
        "rawQueryString": "",
        "headers": headers,
        "requestContext": {
            "accountId": "123456789012",
            "apiId": "testapi123",
            "domainName": "api.waste-awareness.example.com",
            "http": {
                "method": method,
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": "pytest-lambda-simulator"
            },
            "requestId": "req-test-001",
            "stage": "$default",
            "timeEpoch": 1760000000000
        },
        "body": raw_body,
        "isBase64Encoded": False
    }


def test_lambda_health_endpoint():
    event = _build_apigw_v2_event("GET", "/health")
    fake_context = SimpleNamespace(aws_request_id="lambda-req-12345")

    response = handler(event, fake_context)

    assert response["statusCode"] == 200
    payload = json.loads(response["body"])
    assert payload["status"] == "healthy"
    assert payload["app_name"] == "Waste to Awareness API"


def test_lambda_validate_report_endpoint():
    body = {
        "user_id": "+919876543210",
        "description": "Overflowing plastic bin near library entrance",
        "location_name": "Campus Library Gate",
        "latitude": 19.076,
        "longitude": 72.877
    }
    event = _build_apigw_v2_event("POST", "/api/v1/reports/validate", body=body)
    response = handler(event, None)

    assert response["statusCode"] == 200
    payload = json.loads(response["body"])
    assert payload["priority"] == "critical"
    assert payload["location_name"] == "Campus Library Gate"


def test_lambda_not_found_returns_404():
    event = _build_apigw_v2_event("GET", "/api/v1/reports/WTA-DOES-NOT-EXIST")
    response = handler(event, None)

    assert response["statusCode"] == 404
    payload = json.loads(response["body"])
    assert "not found" in payload["detail"].lower()


def test_lambda_environment_detection_and_tmp_upload_dir(monkeypatch):
    # Locally (without AWS_LAMBDA_FUNCTION_NAME)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    assert is_running_in_lambda() is False
    assert get_upload_dir() == Path("uploads")

    # Inside AWS Lambda runtime
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "WasteAwarenessApiFunction")
    assert is_running_in_lambda() is True
    assert get_upload_dir() == Path("/tmp/uploads")
    assert has_aws_credentials(None, None) is True
