"""
Automation & Notification Service
---------------------------------
Dispatches reliable, idempotent notifications when waste reports are created
or when maintenance teams update their resolution status:
1. Make.com Webhook automation (if MAKE_WEBHOOK_URL is configured)
2. Amazon SNS Topic alerts (if SNS_TOPIC_ARN and AWS credentials are configured)
3. Duplicate prevention via idempotency keys + bounded retries
"""

import os
import json
import logging
from typing import Dict, Set, Any
from datetime import datetime, timezone

import requests

from src.schemas import WasteReportResponse
from src.services.aws_utils import create_boto3_client, has_aws_credentials

logger = logging.getLogger("waste_awareness_api.notifications")


class NotificationService:
    def __init__(self, max_retries: int = 2, timeout_seconds: int = 5):
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        self._sent_idempotency_keys: Set[str] = set()
        self._sns_client = None

    def _get_sns_client(self):
        if self._sns_client is None and has_aws_credentials():
            self._sns_client = create_boto3_client("sns", region=os.getenv("AWS_REGION", "us-east-1"))
        return self._sns_client

    def _post_with_retry(self, url: str, payload: Dict[str, Any]) -> bool:
        for attempt in range(1, self.max_retries + 2):
            try:
                resp = requests.post(url, json=payload, timeout=self.timeout_seconds)
                if 200 <= resp.status_code < 300:
                    return True
                logger.warning(f"Webhook attempt {attempt} returned HTTP {resp.status_code}")
            except requests.RequestException as exc:
                logger.warning(f"Webhook attempt {attempt} failed: {str(exc)}")
        return False

    def notify(self, event_type: str, report: WasteReportResponse) -> Dict[str, Any]:
        """
        Triggers downstream notifications with strict idempotency protection.
        Returns a summary dictionary of channels notified.
        """
        idempotency_key = f"{event_type}:{report.report_id}:{report.status.value}"
        if idempotency_key in self._sent_idempotency_keys:
            logger.info(f"Duplicate notification suppressed for key '{idempotency_key}'")
            return {"status": "skipped_duplicate", "idempotency_key": idempotency_key, "channels": []}

        payload = {
            "event_type": event_type,
            "idempotency_key": idempotency_key,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "report": {
                "report_id": report.report_id,
                "user_id": report.user_id,
                "location_name": report.location_name,
                "waste_category": report.waste_category.value,
                "priority": report.priority.value,
                "status": report.status.value,
                "description": report.description,
                "resolution_notes": report.resolution_notes,
            }
        }

        notified_channels = []

        # 1. Make.com Workflow Webhook
        make_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
        if make_url:
            if self._post_with_retry(make_url, payload):
                notified_channels.append("make_webhook")

        # 2. Amazon SNS Topic (AWS-native maintenance team alerts)
        sns_topic_arn = os.getenv("SNS_TOPIC_ARN", "").strip()
        if sns_topic_arn and has_aws_credentials():
            client = self._get_sns_client()
            if client:
                try:
                    subject = f"[{report.priority.value.upper()}] Waste Report {report.report_id} - {report.status.value}"
                    client.publish(
                        TopicArn=sns_topic_arn,
                        Subject=subject[:100],
                        Message=json.dumps(payload, indent=2)
                    )
                    notified_channels.append("aws_sns")
                except Exception as exc:
                    logger.error(f"Amazon SNS publish failed: {str(exc)}")

        # 3. Local audit log fallback (always records event cleanly)
        if not notified_channels:
            notified_channels.append("audit_log")
            logger.info(
                f"[Notification] event={event_type} report_id={report.report_id} "
                f"priority={report.priority.value} status={report.status.value}"
            )

        self._sent_idempotency_keys.add(idempotency_key)
        return {
            "status": "dispatched",
            "idempotency_key": idempotency_key,
            "channels": notified_channels
        }


notification_service = NotificationService()
