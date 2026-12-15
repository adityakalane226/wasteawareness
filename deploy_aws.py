"""
Automated AWS Free-Tier Deployment Script for Waste to Awareness
----------------------------------------------------------------
Deploys and verifies the live serverless cloud stack in us-east-2:
1. Amazon SNS topic (waste-awareness-alerts)
2. Amazon CloudWatch Log Group (/aws/lambda/waste-awareness-api, 7-day retention)
3. AWS IAM Execution Role (waste-awareness-lambda-role, least privilege)
4. AWS Lambda function (waste-awareness-api, Python 3.13 + Mangum)
5. Amazon API Gateway HTTP API v2 (CORS + ANY /{proxy+})
6. Amazon S3 Static Website for React Dashboard (waste-to-awareness-ui-aditya-2026)
"""

import io
import json
import mimetypes
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

import boto3
import requests
from botocore.exceptions import ClientError
from dotenv import load_dotenv
from PIL import Image, ImageDraw

load_dotenv()

REGION = os.getenv("AWS_REGION", "us-east-2")
PHOTO_BUCKET = os.getenv("S3_BUCKET_NAME", "waste-to-awareness-aditya-2026")
UI_BUCKET = f"waste-to-awareness-ui-{os.getenv('AWS_ACCOUNT_SUFFIX', 'aditya-2026')}"
TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "WasteReports")
SNS_TOPIC_NAME = "waste-awareness-alerts"
ROLE_NAME = "waste-awareness-lambda-role"
FUNCTION_NAME = "waste-awareness-api"
API_NAME = "waste-awareness-http-api"
LOG_GROUP_NAME = f"/aws/lambda/{FUNCTION_NAME}"

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / ".lambda_build"
ZIP_PATH = ROOT / "waste_lambda.zip"
FRONTEND_DIR = ROOT / "frontend"


def ensure_sns_topic(sns_client) -> str:
    resp = sns_client.create_topic(Name=SNS_TOPIC_NAME)
    topic_arn = resp["TopicArn"]
    print(f"[OK] SNS Topic: {topic_arn}")

    env_path = ROOT / ".env"
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()
        found = False
        new_lines = []
        for line in lines:
            if line.startswith("SNS_TOPIC_ARN="):
                new_lines.append(f"SNS_TOPIC_ARN={topic_arn}")
                found = True
            else:
                new_lines.append(line)
        if not found:
            new_lines.append(f"SNS_TOPIC_ARN={topic_arn}")
        env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return topic_arn


def ensure_lambda_role(iam_client, account_id: str, topic_arn: str) -> str:
    trust_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"},
                "Action": "sts:AssumeRole"
            }
        ]
    }
    try:
        role_arn = iam_client.get_role(RoleName=ROLE_NAME)["Role"]["Arn"]
        print(f"[OK] Existing IAM Role: {role_arn}")
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchEntity":
            raise
        role_arn = iam_client.create_role(
            RoleName=ROLE_NAME,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description="Least-privilege execution role for Waste to Awareness Lambda"
        )["Role"]["Arn"]
        print(f"[OK] Created IAM Role: {role_arn}")

    iam_client.attach_role_policy(
        RoleName=ROLE_NAME,
        PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
    )

    inline_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
                "Resource": f"arn:aws:s3:::{PHOTO_BUCKET}/*"
            },
            {
                "Effect": "Allow",
                "Action": [
                    "dynamodb:PutItem",
                    "dynamodb:GetItem",
                    "dynamodb:Scan",
                    "dynamodb:UpdateItem"
                ],
                "Resource": f"arn:aws:dynamodb:{REGION}:{account_id}:table/{TABLE_NAME}"
            },
            {
                "Effect": "Allow",
                "Action": ["rekognition:DetectLabels", "polly:SynthesizeSpeech"],
                "Resource": "*"
            },
            {
                "Effect": "Allow",
                "Action": ["sns:Publish"],
                "Resource": topic_arn
            }
        ]
    }
    iam_client.put_role_policy(
        RoleName=ROLE_NAME,
        PolicyName="WasteAwarenessLeastPrivilegePolicy",
        PolicyDocument=json.dumps(inline_policy)
    )
    print("[OK] Attached least-privilege IAM policies to Lambda role")
    return role_arn


def build_lambda_zip() -> bytes:
    if not BUILD_DIR.exists():
        raise RuntimeError(".lambda_build directory not found. Run pip cross-platform install first.")

    target_src = BUILD_DIR / "src"
    if target_src.exists():
        shutil.rmtree(target_src)
    shutil.copytree(
        ROOT / "src",
        target_src,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    )

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()

    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in BUILD_DIR.rglob("*"):
            if file_path.is_file() and "__pycache__" not in file_path.parts:
                arcname = file_path.relative_to(BUILD_DIR)
                zf.write(file_path, arcname)

    zip_bytes = ZIP_PATH.read_bytes()
    print(f"[OK] Built {ZIP_PATH.name} ({len(zip_bytes) / (1024 * 1024):.2f} MB)")
    return zip_bytes


def ensure_lambda_function(lambda_client, s3_client, role_arn: str, topic_arn: str, zip_bytes: bytes) -> str:
    env_vars = {
        "APP_ENV": "production",
        "DEBUG": "False",
        "S3_BUCKET_NAME": PHOTO_BUCKET,
        "DYNAMODB_TABLE_NAME": TABLE_NAME,
        "SNS_TOPIC_ARN": topic_arn,
        "POLLY_VOICE_ID": "Joanna",
    }
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    if gemini_key and not gemini_key.startswith("your_"):
        env_vars["GEMINI_API_KEY"] = gemini_key

    # Upload zip to S3 temporarily for reliable >10MB Lambda deployment
    deploy_key = "_deploy/waste_lambda.zip"
    s3_client.put_object(Bucket=PHOTO_BUCKET, Key=deploy_key, Body=zip_bytes)

    try:
        existing = lambda_client.get_function(FunctionName=FUNCTION_NAME)
        fn_arn = existing["Configuration"]["FunctionArn"]
        lambda_client.update_function_code(
            FunctionName=FUNCTION_NAME,
            S3Bucket=PHOTO_BUCKET,
            S3Key=deploy_key
        )
        waiter = lambda_client.get_waiter("function_updated_v2")
        waiter.wait(FunctionName=FUNCTION_NAME)
        lambda_client.update_function_configuration(
            FunctionName=FUNCTION_NAME,
            Role=role_arn,
            Handler="src.lambda_handler.handler",
            Runtime="python3.13",
            Timeout=30,
            MemorySize=512,
            Environment={"Variables": env_vars}
        )
        waiter.wait(FunctionName=FUNCTION_NAME)
        print(f"[OK] Updated Lambda function: {fn_arn}")
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        # Wait briefly if IAM role was just created so AWS propagates it
        for attempt in range(5):
            try:
                created = lambda_client.create_function(
                    FunctionName=FUNCTION_NAME,
                    Runtime="python3.13",
                    Role=role_arn,
                    Handler="src.lambda_handler.handler",
                    Code={"S3Bucket": PHOTO_BUCKET, "S3Key": deploy_key},
                    Description="Waste to Awareness Serverless FastAPI Backend",
                    Timeout=30,
                    MemorySize=512,
                    Architectures=["x86_64"],
                    Environment={"Variables": env_vars}
                )
                fn_arn = created["FunctionArn"]
                waiter = lambda_client.get_waiter("function_active_v2")
                waiter.wait(FunctionName=FUNCTION_NAME)
                print(f"[OK] Created Lambda function: {fn_arn}")
                break
            except ClientError as role_exc:
                if "cannot be assumed by Lambda" in str(role_exc) and attempt < 4:
                    time.sleep(4)
                    continue
                raise

    # Clean up temporary deployment zip object from S3
    s3_client.delete_object(Bucket=PHOTO_BUCKET, Key=deploy_key)
    return fn_arn


def ensure_http_api(apigw_client, lambda_client, account_id: str, fn_arn: str) -> str:
    apis = apigw_client.get_apis().get("Items", [])
    matched = [a for a in apis if a.get("Name") == API_NAME]

    cors_config = {
        "AllowOrigins": ["*"],
        "AllowMethods": ["GET", "POST", "PATCH", "OPTIONS"],
        "AllowHeaders": ["*"],
        "MaxAge": 3600
    }

    if matched:
        api = matched[0]
        api_id = api["ApiId"]
        apigw_client.update_api(ApiId=api_id, CorsConfiguration=cors_config)
        print(f"[OK] Existing HTTP API: {api_id}")
    else:
        api = apigw_client.create_api(
            Name=API_NAME,
            ProtocolType="HTTP",
            CorsConfiguration=cors_config
        )
        api_id = api["ApiId"]
        print(f"[OK] Created HTTP API: {api_id}")

    # Ensure integration exists
    integrations = apigw_client.get_integrations(ApiId=api_id).get("Items", [])
    if integrations:
        integration_id = integrations[0]["IntegrationId"]
    else:
        integration = apigw_client.create_integration(
            ApiId=api_id,
            IntegrationType="AWS_PROXY",
            IntegrationUri=fn_arn,
            PayloadFormatVersion="2.0"
        )
        integration_id = integration["IntegrationId"]

    # Ensure routes ANY / and ANY /{proxy+}
    existing_routes = {r["RouteKey"] for r in apigw_client.get_routes(ApiId=api_id).get("Items", [])}
    for route_key in ["ANY /", "ANY /{proxy+}"]:
        if route_key not in existing_routes:
            apigw_client.create_route(
                ApiId=api_id,
                RouteKey=route_key,
                Target=f"integrations/{integration_id}"
            )

    # Ensure $default stage with AutoDeploy=True
    stages = {s["StageName"] for s in apigw_client.get_stages(ApiId=api_id).get("Items", [])}
    if "$default" not in stages:
        apigw_client.create_stage(
            ApiId=api_id,
            StageName="$default",
            AutoDeploy=True
        )

    # Ensure API Gateway has permission to invoke Lambda
    statement_id = f"apigw-invoke-{api_id}"
    try:
        lambda_client.add_permission(
            FunctionName=FUNCTION_NAME,
            StatementId=statement_id,
            Action="lambda:InvokeFunction",
            Principal="apigateway.amazonaws.com",
            SourceArn=f"arn:aws:execute-api:{REGION}:{account_id}:{api_id}/*/*"
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceConflictException":
            raise

    api_url = f"https://{api_id}.execute-api.{REGION}.amazonaws.com"
    print(f"[OK] Live API Gateway URL: {api_url}")
    return api_url


def deploy_frontend_to_s3(s3_client, api_url: str) -> str:
    # 1. Create UI bucket if missing
    try:
        s3_client.head_bucket(Bucket=UI_BUCKET)
    except ClientError:
        create_kwargs = {"Bucket": UI_BUCKET}
        if REGION != "us-east-1":
            create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": REGION}
        s3_client.create_bucket(**create_kwargs)
        print(f"[OK] Created UI S3 Bucket: {UI_BUCKET}")

    # Allow public bucket policy ONLY for static website UI bucket
    s3_client.put_public_access_block(
        Bucket=UI_BUCKET,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": False,
            "RestrictPublicBuckets": False
        }
    )

    website_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "PublicReadStaticWebsite",
                "Effect": "Allow",
                "Principal": "*",
                "Action": "s3:GetObject",
                "Resource": f"arn:aws:s3:::{UI_BUCKET}/*"
            }
        ]
    }
    s3_client.put_bucket_policy(Bucket=UI_BUCKET, Policy=json.dumps(website_policy))
    s3_client.put_bucket_website(
        Bucket=UI_BUCKET,
        WebsiteConfiguration={
            "IndexDocument": {"Suffix": "index.html"},
            "ErrorDocument": {"Key": "index.html"}
        }
    )

    # 2. Build React bundle pointing to live API Gateway URL
    build_env = os.environ.copy()
    build_env["VITE_API_BASE_URL"] = api_url
    subprocess.run(
        ["npm.cmd", "run", "build"],
        cwd=str(FRONTEND_DIR),
        env=build_env,
        check=True
    )

    # 3. Upload dist files with proper MIME types
    dist_dir = FRONTEND_DIR / "dist"
    for file_path in dist_dir.rglob("*"):
        if file_path.is_file():
            key = file_path.relative_to(dist_dir).as_posix()
            ctype, _ = mimetypes.guess_type(file_path.name)
            if file_path.suffix == ".js":
                ctype = "application/javascript"
            elif file_path.suffix == ".css":
                ctype = "text/css"
            elif file_path.suffix == ".html":
                ctype = "text/html; charset=utf-8"
            s3_client.put_object(
                Bucket=UI_BUCKET,
                Key=key,
                Body=file_path.read_bytes(),
                ContentType=ctype or "application/octet-stream"
            )

    website_url = f"http://{UI_BUCKET}.s3-website.{REGION}.amazonaws.com"
    print(f"[OK] Live Frontend S3 Website URL: {website_url}")
    return website_url


def run_live_e2e_verification(api_url: str, website_url: str, logs_client):
    print("\n--- Running Live Cloud End-to-End Verification ---")
    health = requests.get(f"{api_url}/health", timeout=20)
    assert health.status_code == 200, f"Health failed: {health.text}"
    print(f"[PASS] GET /health -> {health.json()['status']}")

    # Generate realistic sample image for Rekognition + S3 test
    img = Image.new("RGB", (320, 240), (220, 230, 225))
    draw = ImageDraw.Draw(img)
    draw.rectangle([80, 50, 240, 200], fill=(40, 120, 200), outline=(20, 40, 80))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)

    create_resp = requests.post(
        f"{api_url}/api/v1/reports",
        data={
            "user_id": "+919876543210",
            "description": "Overflowing plastic bottles near College Main Gate",
            "location_name": "College Main Gate",
            "waste_category": "general",
            "latitude": "18.4488",
            "longitude": "73.8242"
        },
        files={"image": ("campus_waste.jpg", buf.getvalue(), "image/jpeg")},
        timeout=30
    )
    assert create_resp.status_code == 201, f"Create report failed: {create_resp.status_code} {create_resp.text}"
    report = create_resp.json()
    report_id = report["report_id"]
    print(f"[PASS] POST /api/v1/reports -> {report_id} | Priority: {report['priority']} | S3 Key: {report['s3_key']}")
    if report.get("ai_analysis"):
        print(f"       AI Provider: {report['ai_analysis']['provider_used']} | Summary: {report['ai_analysis']['ai_summary']}")

    # Verify Pre-signed S3 image URL returns HTTP 200
    img_resp = requests.get(report["image_url"], timeout=15)
    assert img_resp.status_code == 200, f"Pre-signed image fetch failed: {img_resp.status_code}"
    print(f"[PASS] Pre-signed S3 Image GET -> HTTP 200 ({len(img_resp.content)} bytes)")

    # Verify Polly voice synthesis
    voice_resp = requests.get(f"{api_url}/api/v1/reports/{report_id}/voice", timeout=20)
    assert voice_resp.status_code == 200, f"Polly voice failed: {voice_resp.text}"
    voice_data = voice_resp.json()
    print(f"[PASS] GET /voice -> {voice_data['provider_used']}")

    # Verify DynamoDB status update
    patch_resp = requests.patch(
        f"{api_url}/api/v1/reports/{report_id}/status",
        json={"status": "in_progress", "resolution_notes": "Assigned to Campus Sanitation Squad"},
        timeout=15
    )
    assert patch_resp.status_code == 200, f"Status patch failed: {patch_resp.text}"
    print(f"[PASS] PATCH /status -> {patch_resp.json()['status']}")

    # Verify stats endpoint
    stats_resp = requests.get(f"{api_url}/api/v1/stats", timeout=15)
    assert stats_resp.status_code == 200
    print(f"[PASS] GET /stats -> total_reports={stats_resp.json()['total_reports']}")

    # Verify Frontend S3 Static Website loads
    web_resp = requests.get(website_url, timeout=15)
    assert web_resp.status_code == 200 and "Waste to Awareness" in web_resp.text
    print(f"[PASS] Frontend S3 Website GET -> HTTP 200")

    # Set CloudWatch log retention to 7 days
    try:
        logs_client.put_retention_policy(logGroupName=LOG_GROUP_NAME, retentionInDays=7)
        print(f"[OK] CloudWatch Log retention set to 7 days on {LOG_GROUP_NAME}")
    except Exception as exc:
        print(f"[INFO] CloudWatch retention skipped: {exc}")


def main():
    sts = boto3.client("sts", region_name=REGION)
    account_id = sts.get_caller_identity()["Account"]
    print(f"Deploying Waste to Awareness to AWS Account {account_id} ({REGION})...")

    sns = boto3.client("sns", region_name=REGION)
    iam = boto3.client("iam", region_name=REGION)
    s3 = boto3.client("s3", region_name=REGION)
    lam = boto3.client("lambda", region_name=REGION)
    apigw = boto3.client("apigatewayv2", region_name=REGION)
    logs = boto3.client("logs", region_name=REGION)

    topic_arn = ensure_sns_topic(sns)
    role_arn = ensure_lambda_role(iam, account_id, topic_arn)
    zip_bytes = build_lambda_zip()
    fn_arn = ensure_lambda_function(lam, s3, role_arn, topic_arn, zip_bytes)
    api_url = ensure_http_api(apigw, lam, account_id, fn_arn)
    website_url = deploy_frontend_to_s3(s3, api_url)
    run_live_e2e_verification(api_url, website_url, logs)

    print("\n========================================================")
    print("DEPLOYMENT COMPLETE!")
    print(f"Live Dashboard (S3 Static Website): {website_url}")
    print(f"Live Cloud API (API Gateway):       {api_url}")
    print(f"Live Swagger Docs:                  {api_url}/docs")
    print("========================================================")


if __name__ == "__main__":
    main()
