"""
Automated Tests for Phase 9 (Amazon Polly TTS) & Phase 11 (Notifications & Idempotency)
"""

from datetime import datetime, timezone
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from src.main import app
from src.schemas import WasteReportResponse, WasteCategory, ReportPriority, ReportStatus
from src.services.notification_service import NotificationService

client = TestClient(app)


def test_polly_voice_synthesis_endpoint():
    # Create a report first
    create_res = client.post(
        "/api/v1/reports",
        data={
            "user_id": "citizen_voice_test",
            "description": "Plastic bottles piled near cafeteria",
            "location_name": "Cafeteria Courtyard",
            "waste_category": "plastic"
        }
    )
    assert create_res.status_code == 201
    report_id = create_res.json()["report_id"]

    voice_res = client.get(f"/api/v1/reports/{report_id}/voice")
    assert voice_res.status_code == 200
    voice_data = voice_res.json()
    assert voice_data["report_id"] == report_id
    assert report_id in voice_data["spoken_text"]
    assert voice_data["audio_url"].startswith("/uploads/audio/") or voice_data["audio_url"].startswith("https://")


def test_polly_voice_404_for_missing_report():
    res = client.get("/api/v1/reports/WTA-MISSING-999/voice")
    assert res.status_code == 404


def test_notification_idempotency_prevents_duplicates():
    service = NotificationService()
    now = datetime.now(timezone.utc)
    report = WasteReportResponse(
        report_id="WTA-IDEMP-1",
        user_id="user_1",
        description="Broken glass near walkway",
        location_name="Library Path",
        waste_category=WasteCategory.HAZARDOUS,
        priority=ReportPriority.CRITICAL,
        status=ReportStatus.REPORTED,
        created_at=now,
        updated_at=now
    )

    first = service.notify("report_created", report)
    assert first["status"] == "dispatched"

    # Second identical notification for same report + status must be suppressed
    second = service.notify("report_created", report)
    assert second["status"] == "skipped_duplicate"

    # Changing status allows a new notification
    updated_report = report.model_copy(update={"status": ReportStatus.IN_PROGRESS})
    third = service.notify("report_status_updated", updated_report)
    assert third["status"] == "dispatched"


def test_make_webhook_retry_logic(monkeypatch):
    monkeypatch.setenv("MAKE_WEBHOOK_URL", "https://hook.make.test/waste-alert")
    service = NotificationService(max_retries=1)
    now = datetime.now(timezone.utc)
    report = WasteReportResponse(
        report_id="WTA-RETRY-1",
        user_id="user_2",
        description="Metal scrap near gate",
        location_name="East Gate",
        waste_category=WasteCategory.METAL,
        priority=ReportPriority.HIGH,
        status=ReportStatus.REPORTED,
        created_at=now,
        updated_at=now
    )

    fail_resp = MagicMock(status_code=503)
    ok_resp = MagicMock(status_code=200)

    with patch("src.services.notification_service.requests.post", side_effect=[fail_resp, ok_resp]) as mock_post:
        result = service.notify("report_created", report)
        assert mock_post.call_count == 2
        assert "make_webhook" in result["channels"]
