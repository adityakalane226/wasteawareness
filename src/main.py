"""
FastAPI Application Entry Point
-------------------------------
Core REST API for Waste to Awareness:
- Health check
- Create waste reports (with optional image uploads)
- List reports with 
- Get individual report by ID
- Update report status (Reported -> In Progress -> Resolved)
"""

import logging
from datetime import datetime, timezone
from typing import Optional
from pathlib import Path

from fastapi import (
    FastAPI,
    Request,
    Response,
    UploadFile,
    File,
    Form,
    HTTPException,
    Query,
    status
)
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.config import settings
from src.schemas import (
    HealthCheckResponse,
    WasteReportCreate,
    WasteCategory,
    ReportPriority,
    ReportStatus,
    ReportStatusUpdate,
    WasteReportResponse,
    WasteReportListResponse,
    DashboardStatsResponse,
    VoiceSynthesisResponse,
    WhatsAppWebhookResponse,
    AIAnalysisResult
)
from src.services.priority_service import calculate_priority
from src.services.image_service import validate_and_save_image, ensure_upload_directory_exists
from src.services.dynamodb_service import dynamo_repository as report_repository
from src.services.report_workflow import process_and_create_report
from src.services.polly_service import polly_service
from src.services.notification_service import notification_service
from src.services.whatsapp_service import (
    verify_webhook_challenge,
    verify_meta_signature,
    process_whatsapp_webhook,
    send_whatsapp_reply
)
from src.services.security_middleware import (
    SecurityHeadersMiddleware,
    RateLimitMiddleware
)

# -----------------------------------------------------------------------------
# 1. Logging Setup
# -----------------------------------------------------------------------------
logging.basicConfig( 
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("waste_awareness_api")

# -----------------------------------------------------------------------------
# 2. FastAPI Application Instance
# -----------------------------------------------------------------------------
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Backend REST API for Waste to Awareness: "
        "AI-Powered Waste Detection & Community Reporting System."
    ),
    docs_url="/docs",
    redoc_url="/redoc"
)

# Enable CORS for frontend/dashboard
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)

# Serve uploaded images statically for local inspection
upload_directory = ensure_upload_directory_exists()
app.mount("/uploads", StaticFiles(directory=str(upload_directory)), name="uploads")


# -----------------------------------------------------------------------------
# 3. Global Exception Handler
# -----------------------------------------------------------------------------
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error on {request.method} {request.url.path}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "InternalServerError",
            "message": "An unexpected server error occurred. Please try again later."
        }
    )


# -----------------------------------------------------------------------------
# 4. Monitoring Endpoints
# -----------------------------------------------------------------------------
@app.get("/", summary="Root Status", tags=["General"])
def root():
    return {
        "project": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "operational",
        "documentation": "/docs"
    }


@app.get("/health", response_model=HealthCheckResponse, summary="System Health Check", tags=["Monitoring"])
def health_check():
    return HealthCheckResponse(
        status="healthy",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        timestamp=datetime.now(timezone.utc)
    )


@app.post(
    "/api/v1/reports/validate",
    response_model=WasteReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Validate Waste Report Payload",
    tags=["Reports"]
)
def validate_report(report_data: WasteReportCreate):
    """
    Validates incoming report data without saving it to storage.
    Useful for client-side pre-flight checks.
    """
    priority = calculate_priority(
        category=report_data.waste_category or WasteCategory.GENERAL,
        description=report_data.description,
        location_name=report_data.location_name
    )
    now = datetime.now(timezone.utc)
    return WasteReportResponse(
        report_id="WTA-PREVIEW",
        user_id=report_data.user_id,
        description=report_data.description,
        location_name=report_data.location_name,
        waste_category=report_data.waste_category or WasteCategory.GENERAL,
        priority=priority,
        status=ReportStatus.REPORTED,
        image_url=None,
        latitude=report_data.latitude,
        longitude=report_data.longitude,
        resolution_notes=None,
        created_at=now,
        updated_at=now
    )


# -----------------------------------------------------------------------------
# 5. Waste Reporting Endpoints
# -----------------------------------------------------------------------------
@app.post(
    "/api/v1/reports",
    response_model=WasteReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit New Waste Report",
    tags=["Reports"]
)
async def create_waste_report(
    user_id: str = Form(..., min_length=3, max_length=50, description="Citizen phone or ID"),
    description: str = Form(..., min_length=5, max_length=500, description="Details of the waste"),
    location_name: str = Form(..., min_length=3, max_length=150, description="Human location (e.g. 'College Gate')"),
    waste_category: Optional[WasteCategory] = Form(default=WasteCategory.GENERAL, description="Category of waste"),
    latitude: Optional[float] = Form(default=None, ge=-90.0, le=90.0),
    longitude: Optional[float] = Form(default=None, ge=-180.0, le=180.0),
    image: Optional[UploadFile] = File(default=None, description="Photo of the waste (JPEG/PNG/WEBP, max 5MB)")
):
    """
    Submits a new waste report:
    1. Validates and saves image locally (staged for S3 in Phase 5).
    2. Calculates priority using deterministic business rules.
    3. Persists report into storage repository.
    """
    logger.info(f"Incoming report from '{user_id}' at '{location_name}'")

    # Step 1: Validate and stage image (returns s3_key, url, and raw bytes)
    s3_key, image_url, image_bytes = await validate_and_save_image(image)

    # Step 2: Run shared AI + priority + storage + notification workflow
    return process_and_create_report(
        user_id=user_id,
        description=description,
        location_name=location_name,
        waste_category=waste_category or WasteCategory.GENERAL,
        latitude=latitude,
        longitude=longitude,
        image_bytes=image_bytes,
        image_mime_type=(image.content_type if image else None) or "image/jpeg",
        image_filename=(image.filename if image else None) or "upload.jpg",
        precomputed_s3_key=s3_key,
        precomputed_image_url=image_url
    )


@app.get(
    "/api/v1/reports",
    response_model=WasteReportListResponse,
    summary="List Waste Reports",
    tags=["Reports"]
)
def list_reports(
    status: Optional[ReportStatus] = Query(default=None, description="Filter by status"),
    priority: Optional[ReportPriority] = Query(default=None, description="Filter by priority"),
    category: Optional[WasteCategory] = Query(default=None, description="Filter by waste category")
):
    """
    Lists all submitted waste reports with optional filtering by status, priority, or category.
    """
    reports = report_repository.list_all(status=status, priority=priority, category=category)
    return WasteReportListResponse(
        total=len(reports),
        reports=reports
    )


@app.get(
    "/api/v1/reports/{report_id}",
    response_model=WasteReportResponse,
    summary="Get Report Details by ID",
    tags=["Reports"]
)
def get_report(report_id: str):
    """
    Retrieves full details for a specific waste report.
    """
    report = report_repository.get_by_id(report_id)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report with ID '{report_id}' not found."
        )
    return report


@app.patch(
    "/api/v1/reports/{report_id}/status",
    response_model=WasteReportResponse,
    summary="Update Report Status",
    tags=["Reports"]
)
def update_report_status(report_id: str, payload: ReportStatusUpdate):
    """
    Used by municipal or maintenance teams to progress a report:
    reported -> in_progress -> resolved
    """
    updated_report = report_repository.update_status(
        report_id=report_id,
        new_status=payload.status,
        notes=payload.resolution_notes
    )
    if not updated_report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report with ID '{report_id}' not found."
        )

    logger.info(f"Report '{report_id}' status updated to '{payload.status.value}'")
    notification_service.notify("report_status_updated", updated_report)

    if updated_report.user_id.startswith("+"):
        msg = (
            f"Update on your Waste to Awareness report {updated_report.report_id}: "
            f"Status is now {updated_report.status.value.replace('_', ' ').title()}."
        )
        if updated_report.resolution_notes:
            msg += f" Note: {updated_report.resolution_notes}"
        send_whatsapp_reply(updated_report.user_id, msg)

    return updated_report


# -----------------------------------------------------------------------------
# 6. Dashboard Analytics, Voice (Polly), and WhatsApp Webhook Endpoints
# -----------------------------------------------------------------------------
@app.get(
    "/api/v1/stats",
    response_model=DashboardStatsResponse,
    summary="Get Dashboard Statistics",
    tags=["Analytics"]
)
def get_dashboard_stats():
    """Returns aggregated report counts by status, priority, and waste category."""
    reports = report_repository.list_all()
    total = len(reports)

    by_status = {s.value: 0 for s in ReportStatus}
    by_priority = {p.value: 0 for p in ReportPriority}
    by_category = {c.value: 0 for c in WasteCategory}

    for r in reports:
        by_status[r.status.value] = by_status.get(r.status.value, 0) + 1
        by_priority[r.priority.value] = by_priority.get(r.priority.value, 0) + 1
        by_category[r.waste_category.value] = by_category.get(r.waste_category.value, 0) + 1

    resolved = by_status.get(ReportStatus.RESOLVED.value, 0)
    resolution_rate = round((resolved / total) * 100.0, 1) if total > 0 else 0.0

    return DashboardStatsResponse(
        total_reports=total,
        resolution_rate_percent=resolution_rate,
        by_status=by_status,
        by_priority=by_priority,
        by_category=by_category
    )


@app.get(
    "/api/v1/reports/{report_id}/voice",
    response_model=VoiceSynthesisResponse,
    summary="Generate Voice Confirmation (Amazon Polly)",
    tags=["Voice"]
)
def generate_report_voice(report_id: str):
    """Synthesizes spoken status confirmation for a report using Amazon Polly."""
    report = report_repository.get_by_id(report_id)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report with ID '{report_id}' not found."
        )
    return polly_service.synthesize_report_audio(report)


@app.get(
    "/api/v1/webhooks/whatsapp",
    summary="Verify WhatsApp Cloud API Webhook",
    tags=["WhatsApp"]
)
def verify_whatsapp_webhook(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge")
):
    """Responds to Meta WhatsApp Cloud API verification challenge."""
    challenge = verify_webhook_challenge(hub_mode, hub_verify_token, hub_challenge)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid WhatsApp webhook verification token."
        )
    return PlainTextResponse(content=challenge, status_code=status.HTTP_200_OK)


@app.post(
    "/api/v1/webhooks/whatsapp",
    response_model=WhatsAppWebhookResponse,
    summary="Receive WhatsApp Cloud API Messages",
    tags=["WhatsApp"]
)
async def receive_whatsapp_webhook(request: Request):
    """Receives incoming WhatsApp text, image, location, and voice messages."""
    raw_body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")
    if not verify_meta_signature(raw_body, signature):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid WhatsApp webhook signature."
        )

    payload = await request.json()
    return process_whatsapp_webhook(payload)
