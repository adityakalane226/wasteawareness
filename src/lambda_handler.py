"""
AWS Lambda Entry Point (Serverless Handler)
-------------------------------------------
Adapts our FastAPI ASGI application to run inside AWS Lambda behind Amazon API Gateway
using the Mangum adapter.

How it works:
1. API Gateway receives an HTTP request (GET /health, POST /api/v1/reports, etc.).
2. API Gateway converts the HTTP request into a JSON event and invokes Lambda `handler(event, context)`.
3. Mangum translates the API Gateway JSON event into an ASGI HTTP call for FastAPI.
4. FastAPI runs the matching route and returns a response, which Mangum converts back
   into API Gateway's expected JSON format (statusCode, headers, body).
5. All `logger.info` / `logger.error` output goes automatically to Amazon CloudWatch Logs.
"""

import logging
from mangum import Mangum
from src.main import app

logger = logging.getLogger("waste_awareness_api.lambda")

# lifespan="off" prevents Mangum from running ASGI startup/shutdown hooks on every cold start
# when API Gateway HTTP API invokes the handler.
_mangum_handler = Mangum(app, lifespan="off")


def handler(event: dict, context=None) -> dict:
    """
    AWS Lambda entry point configured in template.yaml as: src.lambda_handler.handler
    """
    aws_request_id = getattr(context, "aws_request_id", "local-invocation")
    raw_path = event.get("rawPath") or event.get("path", "/")
    logger.info(f"[CloudWatch] aws_request_id={aws_request_id} path={raw_path}")

    return _mangum_handler(event, context)
