"""
Automated Tests for Phase 10/12: Dashboard Stats, Security Headers & Rate Limiting
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.main import app
from src.services.security_middleware import RateLimitMiddleware, SecurityHeadersMiddleware

client = TestClient(app)


def test_dashboard_stats_endpoint():
    # Ensure at least one report exists and check stats shape
    client.post(
        "/api/v1/reports",
        data={
            "user_id": "stats_user",
            "description": "Paper waste near reading room",
            "location_name": "Reading Room",
            "waste_category": "paper"
        }
    )

    res = client.get("/api/v1/stats")
    assert res.status_code == 200
    data = res.json()
    assert data["total_reports"] >= 1
    assert "resolution_rate_percent" in data
    assert "reported" in data["by_status"]
    assert "paper" in data["by_category"]
    assert "low" in data["by_priority"]


def test_security_headers_are_attached():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_rate_limit_middleware_blocks_excess_requests():
    limited_app = FastAPI()
    limited_app.add_middleware(SecurityHeadersMiddleware)
    limited_app.add_middleware(RateLimitMiddleware, max_requests_per_minute=2)

    @limited_app.get("/ping")
    def ping():
        return {"ok": True}

    test_client = TestClient(limited_app)
    assert test_client.get("/ping").status_code == 200
    assert test_client.get("/ping").status_code == 200
    third = test_client.get("/ping")
    assert third.status_code == 429
    assert third.json()["error"] == "RateLimitExceeded"
