"""
Amazon DynamoDB Storage Repository
----------------------------------
Manages persistence of waste reports using Amazon DynamoDB (NoSQL key-value database).

Data Model:
- Table Name: WasteReports (configurable via DYNAMODB_TABLE_NAME)
- Primary Key (Partition Key): report_id (String, e.g. 'WTA-1001')
- Attributes: user_id, description, location_name, waste_category, priority, status,
              image_url, s3_key, latitude, longitude, ai_analysis, resolution_notes,
              created_at, updated_at

DynamoDB Engineering Highlights:
1. Float-to-Decimal conversion: DynamoDB rejects native Python floats; converted via Decimal.
2. Status Progression: Updates status while maintaining audit timestamps.
3. Resilient Fallback: If AWS credentials/table are not yet configured, seamlessly delegates
   to our local memory repository so local development and testing never stall.
"""

import os
import json
import uuid
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

from src.schemas import (
    WasteReportResponse,
    WasteCategory,
    ReportPriority,
    ReportStatus,
    AIAnalysisResult
)
from src.services.storage_service import LocalReportRepository
from src.services.aws_utils import (
    create_boto3_resource,
    has_aws_credentials,
    is_running_in_lambda,
)

logger = logging.getLogger("waste_awareness_api.dynamodb")


def _convert_floats_to_decimals(obj: Any) -> Any:
    """Recursively converts Python floats to Decimals for DynamoDB serialization."""
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: _convert_floats_to_decimals(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, list):
        return [_convert_floats_to_decimals(i) for i in obj]
    return obj


def _convert_decimals_to_floats(obj: Any) -> Any:
    """Recursively converts DynamoDB Decimals back to standard Python floats/ints."""
    if isinstance(obj, Decimal):
        return float(obj) if "." in str(obj) else int(obj)
    if isinstance(obj, dict):
        return {k: _convert_decimals_to_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_convert_decimals_to_floats(i) for i in obj]
    return obj


class DynamoDBReportRepository:
    def __init__(self):
        self.table_name = os.getenv("DYNAMODB_TABLE_NAME", "WasteReports")
        self.region = os.getenv("AWS_REGION", "us-east-1")
        self.access_key = os.getenv("AWS_ACCESS_KEY_ID")
        self.secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        self._dynamodb_resource = None
        self._table = None
        self._local_fallback = LocalReportRepository()

    def is_configured(self) -> bool:
        """Checks if running via Lambda IAM Role or valid AWS keys are configured."""
        return has_aws_credentials(self.access_key, self.secret_key)

    def get_table(self):
        """Initializes or returns cached DynamoDB Table resource."""
        if self._table is None and self.is_configured():
            self._dynamodb_resource = create_boto3_resource(
                "dynamodb",
                region=self.region,
                access_key=self.access_key,
                secret_key=self.secret_key
            )
            self._table = self._dynamodb_resource.Table(self.table_name)
        return self._table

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
        now = datetime.now(timezone.utc)
        if self.is_configured() or is_running_in_lambda():
            report_id = f"WTA-{uuid.uuid4().hex[:6].upper()}"
        else:
            counter = self._local_fallback.count() + 1001
            report_id = f"WTA-{counter}"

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

        table = self.get_table()
        if table:
            try:
                # Convert report model to clean DynamoDB item dictionary
                raw_dict = report.model_dump(mode="json")
                dynamo_item = _convert_floats_to_decimals(raw_dict)
                table.put_item(Item=dynamo_item)
                logger.info(f"Report '{report_id}' saved to DynamoDB table '{self.table_name}'")
                # Also cache in local fallback for rapid querying
                self._local_fallback._reports[report_id] = report
                return report
            except Exception as exc:
                logger.error(f"Failed to put item in DynamoDB: {str(exc)}. Falling back to local store.")

        # Local fallback execution
        return self._local_fallback.create(
            user_id=user_id,
            description=description,
            location_name=location_name,
            waste_category=waste_category,
            priority=priority,
            image_url=image_url,
            s3_key=s3_key,
            latitude=latitude,
            longitude=longitude,
            ai_analysis=ai_analysis
        )

    @staticmethod
    def _with_fresh_image_url(report: WasteReportResponse) -> WasteReportResponse:
        """Refreshes time-limited S3 pre-signed URLs when reading stored reports."""
        if report.s3_key and report.s3_key.startswith("reports/"):
            from src.services.s3_service import s3_service
            fresh_url = s3_service.generate_presigned_url(report.s3_key)
            if fresh_url:
                return report.model_copy(update={"image_url": fresh_url})
        return report

    def get_by_id(self, report_id: str) -> Optional[WasteReportResponse]:
        table = self.get_table()
        if table:
            try:
                response = table.get_item(Key={"report_id": report_id})
                item = response.get("Item")
                if item:
                    cleaned_item = _convert_decimals_to_floats(item)
                    return self._with_fresh_image_url(WasteReportResponse(**cleaned_item))
            except Exception as exc:
                logger.error(f"Failed to get item from DynamoDB: {str(exc)}. Falling back to local store.")

        return self._local_fallback.get_by_id(report_id)

    def list_all(
        self,
        status: Optional[ReportStatus] = None,
        priority: Optional[ReportPriority] = None,
        category: Optional[WasteCategory] = None
    ) -> List[WasteReportResponse]:
        table = self.get_table()
        if table:
            try:
                response = table.scan()
                items = response.get("Items", [])
                reports = [
                    self._with_fresh_image_url(WasteReportResponse(**_convert_decimals_to_floats(i)))
                    for i in items
                ]

                if status:
                    reports = [r for r in reports if r.status == status]
                if priority:
                    reports = [r for r in reports if r.priority == priority]
                if category:
                    reports = [r for r in reports if r.waste_category == category]

                reports.sort(key=lambda r: r.created_at, reverse=True)
                return reports
            except Exception as exc:
                logger.error(f"Failed to scan DynamoDB table: {str(exc)}. Falling back to local store.")

        return self._local_fallback.list_all(status=status, priority=priority, category=category)

    def update_status(
        self,
        report_id: str,
        new_status: ReportStatus,
        notes: Optional[str] = None
    ) -> Optional[WasteReportResponse]:
        now_iso = datetime.now(timezone.utc).isoformat()
        table = self.get_table()

        if table:
            try:
                update_expr = "SET #st = :s, updated_at = :u"
                expr_names = {"#st": "status"}
                expr_values = {":s": new_status.value, ":u": now_iso}

                if notes is not None:
                    update_expr += ", resolution_notes = :n"
                    expr_values[":n"] = notes

                response = table.update_item(
                    Key={"report_id": report_id},
                    UpdateExpression=update_expr,
                    ConditionExpression="attribute_exists(report_id)",
                    ExpressionAttributeNames=expr_names,
                    ExpressionAttributeValues=expr_values,
                    ReturnValues="ALL_NEW"
                )
                attributes = response.get("Attributes")
                if attributes:
                    cleaned = _convert_decimals_to_floats(attributes)
                    updated_report = self._with_fresh_image_url(WasteReportResponse(**cleaned))
                    self._local_fallback._reports[report_id] = updated_report
                    return updated_report
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                    return None
                logger.error(f"Failed to update item in DynamoDB: {str(exc)}. Falling back to local store.")
            except Exception as exc:
                logger.error(f"Failed to update item in DynamoDB: {str(exc)}. Falling back to local store.")

        return self._local_fallback.update_status(report_id, new_status, notes)

    def count(self) -> int:
        return self._local_fallback.count()


# Singleton repository used by main.py
dynamo_repository = DynamoDBReportRepository()
