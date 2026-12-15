"""
Automated Tests for Phase 8: WhatsApp Cloud API Webhook Integration
"""

import hashlib
import hmac
import json
from fastapi.testclient import TestClient

from src.main import app

client = TestClient(app)


def test_whatsapp_webhook_verification_success_and_failure(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "my_secret_verify_token")

    ok_res = client.get(
        "/api/v1/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "my_secret_verify_token",
            "hub.challenge": "CHALLENGE_9988"
        }
    )
    assert ok_res.status_code == 200
    assert ok_res.text == "CHALLENGE_9988"

    bad_res = client.get(
        "/api/v1/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong_token",
            "hub.challenge": "CHALLENGE_9988"
        }
    )
    assert bad_res.status_code == 403


def test_whatsapp_text_and_location_report_creation():
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "+919876543210",
                                    "type": "text",
                                    "text": {"body": "Overflowing plastic bin near college gate"}
                                },
                                {
                                    "from": "+919876543211",
                                    "type": "location",
                                    "location": {
                                        "latitude": 19.076,
                                        "longitude": 72.877,
                                        "name": "North Campus Gate"
                                    }
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }

    res = client.post("/api/v1/webhooks/whatsapp", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["processed_messages"] == 2
    assert len(data["created_report_ids"]) == 2

    # Verify the pinned location report saved coordinates
    loc_report = client.get(f"/api/v1/reports/{data['created_report_ids'][1]}").json()
    assert loc_report["latitude"] == 19.076
    assert loc_report["longitude"] == 72.877
    assert loc_report["location_name"] == "North Campus Gate"


def test_whatsapp_hmac_signature_validation(monkeypatch):
    secret = "super_app_secret"
    monkeypatch.setenv("WHATSAPP_APP_SECRET", secret)

    payload = {"entry": []}
    raw_bytes = json.dumps(payload).encode("utf-8")

    # Invalid signature must be rejected
    bad_res = client.post(
        "/api/v1/webhooks/whatsapp",
        content=raw_bytes,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": "sha256=deadbeef"
        }
    )
    assert bad_res.status_code == 403

    # Valid HMAC-SHA256 signature must be accepted
    valid_sig = "sha256=" + hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()
    ok_res = client.post(
        "/api/v1/webhooks/whatsapp",
        content=raw_bytes,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": valid_sig
        }
    )
    assert ok_res.status_code == 200
