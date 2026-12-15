"""
Automated Tests for Phase 3: Waste Reporting Endpoints
"""

import io
from PIL import Image
from fastapi.testclient import TestClient
from src.main import app

client = TestClient(app)


def create_dummy_image_bytes(format="JPEG") -> bytes:
    """Helper to generate a minimal valid in-memory image for upload testing."""
    img = Image.new("RGB", (100, 100), color=(73, 109, 137))
    buf = io.BytesIO()
    img.save(buf, format=format)
    buf.seek(0)
    return buf.getvalue()


def test_create_report_without_image():
    payload = {
        "user_id": "+919876543210",
        "description": "Scattered plastic wrappers in front of library.",
        "location_name": "Library Garden",
        "waste_category": "plastic"
    }
    response = client.post("/api/v1/reports", data=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["report_id"].startswith("WTA-")
    assert data["status"] == "reported"
    assert data["priority"] == "medium"
    assert data["image_url"] is None


def test_priority_calculation_critical():
    payload = {
        "user_id": "+919876543210",
        "description": "Emergency: blocked drain overflowing with foul sewage!",
        "location_name": "Hostel Road",
        "waste_category": "general"
    }
    response = client.post("/api/v1/reports", data=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["priority"] == "critical"


def test_create_report_with_valid_image():
    image_bytes = create_dummy_image_bytes("JPEG")
    files = {
        "image": ("test_waste.jpg", image_bytes, "image/jpeg")
    }
    data = {
        "user_id": "student_42",
        "description": "Metal cans and beverage containers.",
        "location_name": "College Main Gate",
        "waste_category": "metal"
    }
    response = client.post("/api/v1/reports", data=data, files=files)
    assert response.status_code == 201
    res_data = response.json()
    assert res_data["image_url"] is not None
    assert res_data["image_url"].startswith("/uploads/")
    assert res_data["priority"] == "high"  # Due to "gate" keyword


def test_reject_invalid_image_format():
    # Sending a fake text file as image
    fake_file = io.BytesIO(b"Hello world, not an image")
    files = {
        "image": ("bad_file.txt", fake_file, "text/plain")
    }
    data = {
        "user_id": "citizen_99",
        "description": "Some waste here",
        "location_name": "Park Corner",
        "waste_category": "general"
    }
    response = client.post("/api/v1/reports", data=data, files=files)
    assert response.status_code == 400
    assert "Unsupported image format" in response.json()["detail"]


def test_get_and_update_report_lifecycle():
    # 1. Create
    data = {
        "user_id": "warden_1",
        "description": "Old computer monitor abandoned behind lab",
        "location_name": "Computer Science Lab Backside",
        "waste_category": "electronic"
    }
    create_res = client.post("/api/v1/reports", data=data)
    assert create_res.status_code == 201
    report_id = create_res.json()["report_id"]

    # 2. Get single
    get_res = client.get(f"/api/v1/reports/{report_id}")
    assert get_res.status_code == 200
    assert get_res.json()["report_id"] == report_id

    # 3. Update status to IN_PROGRESS
    update_res = client.patch(
        f"/api/v1/reports/{report_id}/status",
        json={"status": "in_progress", "resolution_notes": "Assigned to maintenance squad"}
    )
    assert update_res.status_code == 200
    assert update_res.json()["status"] == "in_progress"
    assert update_res.json()["resolution_notes"] == "Assigned to maintenance squad"

    # 4. Update status to RESOLVED
    resolve_res = client.patch(
        f"/api/v1/reports/{report_id}/status",
        json={"status": "resolved", "resolution_notes": "Item collected and sent to e-waste recycler"}
    )
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "resolved"


def test_get_nonexistent_report_returns_404():
    response = client.get("/api/v1/reports/WTA-999999")
    assert response.status_code == 404
