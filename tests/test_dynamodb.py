"""
Automated Tests for Phase 6: Amazon DynamoDB Repository
"""

from decimal import Decimal
from unittest.mock import MagicMock
from src.services.dynamodb_service import (
    DynamoDBReportRepository,
    _convert_floats_to_decimals,
    _convert_decimals_to_floats
)
from src.schemas import WasteCategory, ReportPriority, ReportStatus


def test_float_to_decimal_and_back_conversion():
    data = {
        "report_id": "WTA-1001",
        "latitude": 19.0760,
        "longitude": 72.8777,
        "confidence": 0.94,
        "tags": ["plastic", "bottle"]
    }

    # Float to Decimal (for DynamoDB)
    dynamo_ready = _convert_floats_to_decimals(data)
    assert isinstance(dynamo_ready["latitude"], Decimal)
    assert isinstance(dynamo_ready["confidence"], Decimal)

    # Decimal to Float (for Python/Pydantic)
    python_ready = _convert_decimals_to_floats(dynamo_ready)
    assert isinstance(python_ready["latitude"], float)
    assert isinstance(python_ready["confidence"], float)
    assert python_ready["latitude"] == 19.0760


def test_dynamodb_repository_create_and_lifecycle():
    repo = DynamoDBReportRepository()

    # 1. Create Report
    report = repo.create(
        user_id="+919876543210",
        description="Discarded cans in garden area",
        location_name="Campus North Garden",
        waste_category=WasteCategory.METAL,
        priority=ReportPriority.MEDIUM,
        latitude=19.1234,
        longitude=72.5678
    )

    assert report.report_id.startswith("WTA-")
    assert report.status == ReportStatus.REPORTED

    # 2. Retrieve by ID
    fetched = repo.get_by_id(report.report_id)
    assert fetched is not None
    assert fetched.report_id == report.report_id
    assert fetched.waste_category == WasteCategory.METAL

    # 3. Update Status to IN_PROGRESS
    updated = repo.update_status(report.report_id, ReportStatus.IN_PROGRESS, "Sanitation team on the way")
    assert updated is not None
    assert updated.status == ReportStatus.IN_PROGRESS
    assert updated.resolution_notes == "Sanitation team on the way"

    # 4. List reports
    all_reports = repo.list_all(status=ReportStatus.IN_PROGRESS)
    assert any(r.report_id == report.report_id for r in all_reports)


def test_dynamodb_mock_put_item():
    repo = DynamoDBReportRepository()
    mock_table = MagicMock()
    repo._table = mock_table
    repo.access_key = "MOCK_KEY"
    repo.secret_key = "MOCK_SECRET"

    report = repo.create(
        user_id="user_test",
        description="Plastic wrapper",
        location_name="Library",
        waste_category=WasteCategory.PLASTIC,
        priority=ReportPriority.LOW
    )

    # Ensure table.put_item was invoked with a dictionary containing report_id
    assert mock_table.put_item.called
    call_kwargs = mock_table.put_item.call_args[1]
    assert "Item" in call_kwargs
    assert call_kwargs["Item"]["report_id"] == report.report_id
