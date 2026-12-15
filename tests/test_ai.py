"""
Automated Tests for Phase 4: AI-Powered Image Analysis
"""

import io
from PIL import Image
from fastapi.testclient import TestClient

from src.main import app
from src.services.ai_service import analyze_waste_image, AIAnalysisResult
from src.schemas import WasteCategory

client = TestClient(app)


def create_sample_image_bytes(format="JPEG") -> bytes:
    img = Image.new("RGB", (120, 120), color=(100, 150, 200))
    buf = io.BytesIO()
    img.save(buf, format=format)
    buf.seek(0)
    return buf.getvalue()


def test_ai_fallback_classifier_directly():
    image_bytes = create_sample_image_bytes("JPEG")
    result = analyze_waste_image(image_bytes, mime_type="image/jpeg", filename="plastic_bottles.jpg")

    assert isinstance(result, AIAnalysisResult)
    assert result.waste_category == WasteCategory.PLASTIC
    assert result.confidence > 0.0
    assert len(result.detected_labels) > 0
    assert "plastic" in result.ai_summary.lower()


def test_create_report_endpoint_populates_ai_analysis():
    image_bytes = create_sample_image_bytes("JPEG")
    files = {
        "image": ("plastic_pile.jpg", image_bytes, "image/jpeg")
    }
    data = {
        "user_id": "+919876543210",
        "description": "Scattered beverage trash along footpath",
        "location_name": "University Quad",
        "waste_category": "general"  # User submits general; AI refines it
    }

    response = client.post("/api/v1/reports", data=data, files=files)
    assert response.status_code == 201
    res_json = response.json()

    # Verify AI analysis is present
    assert res_json["ai_analysis"] is not None
    ai_data = res_json["ai_analysis"]
    assert "waste_category" in ai_data
    assert "confidence" in ai_data
    assert "detected_labels" in ai_data
    assert "ai_summary" in ai_data
    assert "provider_used" in ai_data

    # Verify category was refined to plastic by filename heuristic fallback
    assert res_json["waste_category"] == "plastic"
