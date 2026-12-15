"""
Automated Tests for Phase 5: Amazon S3 Storage Service
"""

import io
from unittest.mock import MagicMock
from PIL import Image
from fastapi.testclient import TestClient

from src.main import app
from src.services.s3_service import S3StorageService

client = TestClient(app)


def create_sample_image_bytes(format="JPEG") -> bytes:
    img = Image.new("RGB", (100, 100), color=(50, 150, 250))
    buf = io.BytesIO()
    img.save(buf, format=format)
    buf.seek(0)
    return buf.getvalue()


def test_s3_service_fallback_returns_storage_key_and_url():
    service = S3StorageService()
    # In local testing without live AWS credentials, it falls back to local storage
    img_bytes = create_sample_image_bytes("JPEG")
    key, url = service.upload_image(img_bytes, "litter.jpg", "image/jpeg")

    assert key.startswith("local://uploads/") or key.startswith("reports/")
    assert url.startswith("/uploads/") or url.startswith("https://")


def test_report_creation_includes_s3_key():
    img_bytes = create_sample_image_bytes("JPEG")
    files = {
        "image": ("park_litter.jpg", img_bytes, "image/jpeg")
    }
    data = {
        "user_id": "+919876543210",
        "description": "Discarded plastic packaging at park",
        "location_name": "Central Park Playground",
        "waste_category": "plastic"
    }

    response = client.post("/api/v1/reports", data=data, files=files)
    assert response.status_code == 201
    res_data = response.json()

    assert res_data["image_url"] is not None
    assert "s3_key" in res_data
    assert res_data["s3_key"] is not None


def test_presigned_url_generation():
    service = S3StorageService()
    # Mock the boto3 client to test pre-signed URL generation logic
    mock_boto_client = MagicMock()
    mock_boto_client.generate_presigned_url.return_value = "https://s3.amazonaws.com/test-bucket/reports/test.jpg?AWSAccessKeyId=123"
    service._s3_client = mock_boto_client

    url = service.generate_presigned_url("reports/test.jpg", expiration_seconds=1800)
    assert url is not None
    assert "AWSAccessKeyId" in url
    mock_boto_client.generate_presigned_url.assert_called_once_with(
        ClientMethod="get_object",
        Params={"Bucket": service.bucket_name, "Key": "reports/test.jpg"},
        ExpiresIn=1800
    )
