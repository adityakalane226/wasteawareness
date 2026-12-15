"""
Pydantic Schemas and Enums for Waste to Awareness
"""

from enum import Enum
from typing import Optional, List, Dict
from datetime import datetime
from pydantic import BaseModel, Field


class WasteCategory(str, Enum):
    PLASTIC = "plastic"
    ORGANIC = "organic"
    METAL = "metal"
    PAPER = "paper"
    ELECTRONIC = "electronic"
    HAZARDOUS = "hazardous"
    GENERAL = "general"


class ReportPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ReportStatus(str, Enum):
    REPORTED = "reported"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class HealthCheckResponse(BaseModel):
    status: str = Field(default="healthy", description="Current operational state of API")
    app_name: str = Field(description="Name of the service")
    version: str = Field(description="Application semantic version")
    timestamp: datetime = Field(description="Current server timestamp")


class WasteReportCreate(BaseModel):
    """Used for JSON-based report validation."""
    user_id: str = Field(..., min_length=3, max_length=50, description="Citizen phone or ID")
    description: str = Field(..., min_length=5, max_length=500, description="Details of the waste")
    location_name: str = Field(..., min_length=3, max_length=150, description="Location description")
    waste_category: Optional[WasteCategory] = Field(
        default=WasteCategory.GENERAL,
        description="Category of waste"
    )
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)


class ReportStatusUpdate(BaseModel):
    """Schema for updating report status by maintenance teams."""
    status: ReportStatus
    resolution_notes: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional notes on actions taken (e.g., 'Cleaned by Team A')"
    )


class AIAnalysisResult(BaseModel):
    """Structured output returned by the AI analysis engine."""
    waste_category: WasteCategory = Field(description="Identified primary category of waste")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score between 0.0 and 1.0")
    detected_labels: List[str] = Field(default_factory=list, description="Objects and materials detected in the image")
    ai_summary: str = Field(description="Natural language summary of visible debris")
    provider_used: str = Field(description="AI provider that processed the image")


class WasteReportResponse(BaseModel):
    """Full waste report representation returned by the API."""
    report_id: str
    user_id: str
    description: str
    location_name: str
    waste_category: WasteCategory
    priority: ReportPriority
    status: ReportStatus
    image_url: Optional[str] = None
    s3_key: Optional[str] = Field(default=None, description="Amazon S3 object key or storage identifier")
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    ai_analysis: Optional[AIAnalysisResult] = None
    resolution_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class WasteReportListResponse(BaseModel):
    """Wrapper response for listing reports with total count."""
    total: int
    reports: List[WasteReportResponse]


class DashboardStatsResponse(BaseModel):
    """Aggregated statistics for the maintenance and community dashboard."""
    total_reports: int
    resolution_rate_percent: float
    by_status: Dict[str, int]
    by_priority: Dict[str, int]
    by_category: Dict[str, int]


class VoiceSynthesisResponse(BaseModel):
    """Metadata returned when generating a voice confirmation via Amazon Polly."""
    report_id: str
    spoken_text: str
    audio_url: str
    voice_id: str
    provider_used: str


class WhatsAppWebhookResponse(BaseModel):
    """Summary returned after processing a WhatsApp Cloud API webhook payload."""
    status: str
    processed_messages: int
    created_report_ids: List[str] = Field(default_factory=list)
    replies_sent: int = 0

