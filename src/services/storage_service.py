"""
Report Storage Repository (Local / In-Memory)
---------------------------------------------
Provides an abstracted data repository for CRUD operations.
Using the Repository Pattern here means our API endpoints remain identical
when we swap this local dictionary with Amazon DynamoDB in Phase 6!
"""

from typing import Dict, List, Optional
from datetime import datetime, timezone
from src.schemas import (
    WasteReportResponse,
    WasteCategory,
    ReportPriority,
    ReportStatus,
    AIAnalysisResult
)


class LocalReportRepository:
    def __init__(self):
        # In-memory dictionary: report_id -> WasteReportResponse
        self._reports: Dict[str, WasteReportResponse] = {}
        self._counter: int = 1000

    def create(
        self,
        user_id: str,
        description: str,
        location_name: str,
        waste_category: WasteCategory,
        priority: ReportPriority,
        image_url: Optional[str] = None,
        s3_key: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        ai_analysis: Optional[AIAnalysisResult] = None,
    ) -> WasteReportResponse:
        self._counter += 1
        report_id = f"WTA-{self._counter}"
        now = datetime.now(timezone.utc)

        report = WasteReportResponse(
            report_id=report_id,
            user_id=user_id,
            description=description,
            location_name=location_name,
            waste_category=waste_category,
            priority=priority,
            status=ReportStatus.REPORTED,
            image_url=image_url,
            s3_key=s3_key,
            latitude=latitude,
            longitude=longitude,
            ai_analysis=ai_analysis,
            resolution_notes=None,
            created_at=now,
            updated_at=now
        )
        self._reports[report_id] = report
        return report

    def get_by_id(self, report_id: str) -> Optional[WasteReportResponse]:
        return self._reports.get(report_id)

    def list_all(
        self,
        status: Optional[ReportStatus] = None,
        priority: Optional[ReportPriority] = None,
        category: Optional[WasteCategory] = None
    ) -> List[WasteReportResponse]:
        results = list(self._reports.values())

        if status:
            results = [r for r in results if r.status == status]
        if priority:
            results = [r for r in results if r.priority == priority]
        if category:
            results = [r for r in results if r.waste_category == category]

        # Sort newest first
        results.sort(key=lambda r: r.created_at, reverse=True)
        return results

    def update_status(
        self,
        report_id: str,
        new_status: ReportStatus,
        notes: Optional[str] = None
    ) -> Optional[WasteReportResponse]:
        report = self._reports.get(report_id)
        if not report:
            return None

        # Pydantic models are immutable-friendly; create updated copy
        updated_report = report.model_copy(update={
            "status": new_status,
            "resolution_notes": notes if notes is not None else report.resolution_notes,
            "updated_at": datetime.now(timezone.utc)
        })
        self._reports[report_id] = updated_report
        return updated_report

    def count(self) -> int:
        return len(self._reports)


# Singleton repository instance
report_repository = LocalReportRepository()
