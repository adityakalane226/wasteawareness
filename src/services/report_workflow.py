"""
Shared Report Creation Workflow
-------------------------------
Single source of truth for creating a waste report from any input channel
(Web UI, REST API, or WhatsApp Cloud API webhook).
"""

import logging
from typing import Optional

from src.schemas import WasteCategory, WasteReportResponse, AIAnalysisResult
from src.services.ai_service import analyze_waste_image
from src.services.priority_service import calculate_priority
from src.services.s3_service import s3_service
from src.services.dynamodb_service import dynamo_repository
from src.services.notification_service import notification_service

logger = logging.getLogger("waste_awareness_api.workflow")


def process_and_create_report(
    user_id: str,
    description: str,
    location_name: str,
    waste_category: WasteCategory = WasteCategory.GENERAL,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    image_bytes: Optional[bytes] = None,
    image_mime_type: str = "image/jpeg",
    image_filename: str = "upload.jpg",
    precomputed_s3_key: Optional[str] = None,
    precomputed_image_url: Optional[str] = None,
) -> WasteReportResponse:
    """
    Executes the full report pipeline:
    1. Store image in S3 (or local fallback) if bytes provided and not already staged.
    2. Run AI image analysis (Gemini -> Rekognition -> Offline fallback).
    3. Merge AI labels with deterministic priority rules.
    4. Persist report record in DynamoDB (or local fallback).
    5. Dispatch idempotent downstream notifications.
    """
    s3_key = precomputed_s3_key
    image_url = precomputed_image_url

    if image_bytes and not image_url:
        s3_key, image_url = s3_service.upload_image(
            file_bytes=image_bytes,
            filename=image_filename,
            content_type=image_mime_type
        )

    ai_result: Optional[AIAnalysisResult] = None
    final_category = waste_category or WasteCategory.GENERAL

    if image_bytes:
        ai_result = analyze_waste_image(
            image_bytes=image_bytes,
            mime_type=image_mime_type,
            filename=image_filename
        )
        logger.info(
            f"AI Analysis completed using '{ai_result.provider_used}' "
            f"(Identified: {ai_result.waste_category.value})"
        )
        if final_category == WasteCategory.GENERAL:
            final_category = ai_result.waste_category

    ai_tags = " ".join(ai_result.detected_labels) if ai_result else ""
    priority = calculate_priority(
        category=final_category,
        description=f"{description} {ai_tags}",
        location_name=location_name
    )

    report = dynamo_repository.create(
        user_id=user_id,
        description=description,
        location_name=location_name,
        waste_category=final_category,
        priority=priority,
        image_url=image_url,
        s3_key=s3_key,
        latitude=latitude,
        longitude=longitude,
        ai_analysis=ai_result
    )

    notification_service.notify("report_created", report)
    logger.info(f"Report '{report.report_id}' created with Priority '{report.priority.value}'")
    return report
