"""
WhatsApp Cloud API Integration Service
--------------------------------------
Handles official Meta WhatsApp Business Cloud API webhooks:
1. Webhook Verification (GET hub.challenge verification).
2. HMAC-SHA256 Payload Signature Validation (X-Hub-Signature-256).
3. Parsing incoming citizen messages:
   - Text reports & status lookup commands ('STATUS WTA-1001')
   - Image reports (with secure media download via Graph API)
   - Location messages (GPS coordinates + venue name)
   - Voice messages (speech-to-text via Gemini multimodal audio or safe fallback)
4. Sending confirmations and status updates back to citizens.
"""

import hashlib
import hmac
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

from src.schemas import WasteCategory, WhatsAppWebhookResponse, WasteReportResponse
from src.services.dynamodb_service import dynamo_repository
from src.services.report_workflow import process_and_create_report

logger = logging.getLogger("waste_awareness_api.whatsapp")

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"
STATUS_QUERY_REGEX = re.compile(r"\bstatus\s+(WTA-[A-Za-z0-9]+)\b", re.IGNORECASE)


def verify_webhook_challenge(
    mode: Optional[str],
    token: Optional[str],
    challenge: Optional[str]
) -> Optional[str]:
    """Validates Meta's GET webhook verification challenge."""
    expected_token = os.getenv("WHATSAPP_VERIFY_TOKEN", "waste_awareness_verify_token")
    if mode == "subscribe" and token and hmac.compare_digest(token, expected_token):
        return challenge or ""
    return None


def verify_meta_signature(raw_body: bytes, signature_header: Optional[str]) -> bool:
    """
    Verifies X-Hub-Signature-256 header when WHATSAPP_APP_SECRET is configured.
    If WHATSAPP_APP_SECRET is not configured (local/dev mode), allows testing payloads.
    """
    app_secret = os.getenv("WHATSAPP_APP_SECRET", "").strip()
    if not app_secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected_sig = "sha256=" + hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected_sig, signature_header)


def download_whatsapp_media(media_id: str) -> Tuple[Optional[bytes], str]:
    """
    Retrieves media URL and downloads binary bytes securely using WHATSAPP_ACCESS_TOKEN.
    Returns (bytes, mime_type) or (None, 'image/jpeg') if offline/unconfigured.
    """
    access_token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    if not access_token or not media_id:
        return None, "image/jpeg"

    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        meta_resp = requests.get(f"{GRAPH_API_BASE}/{media_id}", headers=headers, timeout=10)
        meta_resp.raise_for_status()
        meta_json = meta_resp.json()
        media_url = meta_json.get("url")
        mime_type = meta_json.get("mime_type", "image/jpeg")
        if not media_url:
            return None, mime_type

        bin_resp = requests.get(media_url, headers=headers, timeout=15)
        bin_resp.raise_for_status()
        return bin_resp.content, mime_type
    except Exception as exc:
        logger.warning(f"Failed to download WhatsApp media '{media_id}': {str(exc)}")
        return None, "image/jpeg"


def transcribe_voice_message(audio_bytes: Optional[bytes], mime_type: str = "audio/ogg") -> str:
    """
    Transcribes citizen voice reports using Google Gemini multimodal audio when configured,
    with a safe deterministic fallback when running offline.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if audio_bytes and api_key and not api_key.startswith("your_"):
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                    "Transcribe this citizen waste report voice message cleanly in plain text."
                ]
            )
            transcript = (response.text or "").strip()
            if transcript:
                return transcript
        except Exception as exc:
            logger.warning(f"Voice transcription failed: {str(exc)}")

    return "Citizen submitted an audio waste report via WhatsApp."


def send_whatsapp_reply(recipient_phone: str, message_text: str) -> bool:
    """Sends a text reply via WhatsApp Cloud API (logs locally when token is unset)."""
    access_token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()

    if not access_token or not phone_number_id:
        logger.info(f"[WhatsApp Dry-Run Reply] to={recipient_phone}: {message_text}")
        return False

    url = f"{GRAPH_API_BASE}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient_phone,
        "type": "text",
        "text": {"body": message_text}
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=10)
        resp.raise_for_status()
        return True
    except Exception as exc:
        logger.warning(f"WhatsApp reply failed: {str(exc)}")
        return False


def format_report_confirmation(report: WasteReportResponse) -> str:
    return (
        f"Report {report.report_id} created!\n"
        f"- Waste Type: {report.waste_category.value.title()}\n"
        f"- Location: {report.location_name}\n"
        f"- Priority: {report.priority.value.upper()}\n"
        f"- Status: {report.status.value.replace('_', ' ').title()}\n"
        f"Reply 'STATUS {report.report_id}' anytime to check updates."
    )


def process_whatsapp_webhook(payload: Dict[str, Any]) -> WhatsAppWebhookResponse:
    """Processes incoming WhatsApp Cloud API webhook events."""
    processed_count = 0
    created_ids: List[str] = []
    replies_sent = 0

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            messages = value.get("messages", [])
            for msg in messages:
                processed_count += 1
                sender = msg.get("from", "whatsapp_user")
                msg_type = msg.get("type", "text")

                if msg_type == "text":
                    body = msg.get("text", {}).get("body", "").strip()
                    status_match = STATUS_QUERY_REGEX.search(body)
                    if status_match:
                        target_id = status_match.group(1).upper()
                        existing = dynamo_repository.get_by_id(target_id)
                        if existing:
                            reply = (
                                f"Report {existing.report_id} is currently "
                                f"{existing.status.value.replace('_', ' ').title()} "
                                f"(Priority: {existing.priority.value.upper()})."
                            )
                        else:
                            reply = f"Sorry, report {target_id} was not found."
                        if send_whatsapp_reply(sender, reply):
                            replies_sent += 1
                        continue

                    description = body if len(body) >= 5 else f"WhatsApp report: {body or 'Garbage reported'}"
                    report = process_and_create_report(
                        user_id=sender,
                        description=description,
                        location_name="WhatsApp Reported Location",
                        waste_category=WasteCategory.GENERAL
                    )
                    created_ids.append(report.report_id)
                    if send_whatsapp_reply(sender, format_report_confirmation(report)):
                        replies_sent += 1

                elif msg_type == "image":
                    image_info = msg.get("image", {})
                    caption = image_info.get("caption") or "Garbage photo submitted via WhatsApp"
                    media_id = image_info.get("id", "")
                    image_bytes, mime_type = download_whatsapp_media(media_id)

                    report = process_and_create_report(
                        user_id=sender,
                        description=caption if len(caption) >= 5 else f"Photo report: {caption}",
                        location_name="WhatsApp Photo Location",
                        waste_category=WasteCategory.GENERAL,
                        image_bytes=image_bytes,
                        image_mime_type=mime_type,
                        image_filename=f"whatsapp_{media_id or 'photo'}.jpg"
                    )
                    created_ids.append(report.report_id)
                    if send_whatsapp_reply(sender, format_report_confirmation(report)):
                        replies_sent += 1

                elif msg_type == "location":
                    loc = msg.get("location", {})
                    lat = loc.get("latitude")
                    lng = loc.get("longitude")
                    loc_name = loc.get("name") or loc.get("address") or "Pinned GPS Location"
                    report = process_and_create_report(
                        user_id=sender,
                        description=f"Waste location pinned via WhatsApp at {loc_name}",
                        location_name=loc_name[:150],
                        waste_category=WasteCategory.GENERAL,
                        latitude=lat,
                        longitude=lng
                    )
                    created_ids.append(report.report_id)
                    if send_whatsapp_reply(sender, format_report_confirmation(report)):
                        replies_sent += 1

                elif msg_type == "audio":
                    audio_info = msg.get("audio", {})
                    media_id = audio_info.get("id", "")
                    audio_bytes, mime_type = download_whatsapp_media(media_id)
                    transcript = transcribe_voice_message(audio_bytes, mime_type)

                    report = process_and_create_report(
                        user_id=sender,
                        description=transcript[:500],
                        location_name="WhatsApp Voice Report",
                        waste_category=WasteCategory.GENERAL
                    )
                    created_ids.append(report.report_id)
                    if send_whatsapp_reply(sender, format_report_confirmation(report)):
                        replies_sent += 1

    return WhatsAppWebhookResponse(
        status="processed",
        processed_messages=processed_count,
        created_report_ids=created_ids,
        replies_sent=replies_sent
    )
