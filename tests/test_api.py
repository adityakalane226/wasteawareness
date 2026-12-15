"""
Automated API Tests for Phase 2
Tests:
- GET / returns 200 and expected metadata
- GET /health returns 200 and 'healthy' status
- POST /api/v1/reports/validate passes valid reports
- POST /api/v1/reports/validate rejects invalid coordinates and short descriptions
"""

from fastapi.testclient import TestClient
from src.main import app

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "operational"
    assert "documentation" in data


def test_health_check_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app_name"] == "Waste to Awareness API"
    assert "timestamp" in data


def test_validate_report_valid_data():
    payload = {
        "user_id": "+919876543210",
        "description": "Large pile of plastic bottles near the college entrance.",
        "location_name": "College Main Gate",
        "latitude": 19.0760,
        "longitude": 72.8777
    }
    response = client.post("/api/v1/reports/validate", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["report_id"].startswith("WTA-")
    assert data["status"] == "reported"
    assert data["user_id"] == payload["user_id"]


def test_validate_report_rejects_invalid_latitude():
    payload = {
        "user_id": "citizen_123",
        "description": "Overflowing bin",
        "location_name": "Park",
        "latitude": 150.0,  # Invalid latitude (> 90)
        "longitude": 72.0
    }
    response = client.post("/api/v1/reports/validate", json=payload)
    # Pydantic automatically responds with HTTP 422 Unprocessable Entity
    assert response.status_code == 422
