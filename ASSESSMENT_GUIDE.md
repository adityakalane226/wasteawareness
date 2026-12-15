# Waste to Awareness — Hackathon & AWS Assessment Guide
**Symbiosis AWS Module Training & Hackathon Assessment — ZEAL Institutes, Pune**

---

## 1. Live Deployed Cloud URLs

| Component | Live URL / Identifier |
| :--- | :--- |
| **Live React Dashboard (Amazon S3 Static Website)** | http://waste-to-awareness-ui-aditya-2026.s3-website.us-east-2.amazonaws.com |
| **Live Cloud Backend (Amazon API Gateway HTTP API)** | https://wx7f233iof.execute-api.us-east-2.amazonaws.com |
| **Live Interactive Swagger API Docs** | https://wx7f233iof.execute-api.us-east-2.amazonaws.com/docs |
| **AWS Region & Account** | `us-east-2` (US East Ohio) — Account `767397880811` |
| **AWS Lambda Function** | `waste-awareness-api` (Python 3.13, 512 MB, 30s timeout) |
| **Private Photo & Audio Bucket (Amazon S3)** | `waste-to-awareness-aditya-2026` (All Public Access Blocked) |
| **NoSQL Database Table (Amazon DynamoDB)** | `WasteReports` (`report_id` Partition Key, `PAY_PER_REQUEST`) |
| **Notification Topic (Amazon SNS)** | `arn:aws:sns:us-east-2:767397880811:waste-awareness-alerts` |
| **CloudWatch Log Group** | `/aws/lambda/waste-awareness-api` |

---

## 2. Cloud Architecture Diagram

```mermaid
flowchart TB
    CITIZEN["Citizen / Evaluator Browser"] -->|HTTP Static Site| S3UI["Amazon S3 Static Website<br/>(waste-to-awareness-ui-aditya-2026)"]
    S3UI -->|HTTPS REST Calls| APIGW["Amazon API Gateway (HTTP API v2)<br/>wx7f233iof"]
    APIGW -->|AWS_PROXY Event| LAMBDA["AWS Lambda<br/>waste-awareness-api (FastAPI + Mangum)"]
    LAMBDA -->|IAM Role Execution| CW["Amazon CloudWatch Logs"]
    LAMBDA -->|Private Encrypted Photos & MP3s| S3DATA["Amazon S3 Private Bucket<br/>(waste-to-awareness-aditya-2026)"]
    S3DATA -->|Time-Limited Pre-Signed URL| CITIZEN
    LAMBDA -->|DetectLabels| REK["Amazon Rekognition"]
    LAMBDA -->|CRUD + Float/Decimal| DDB["Amazon DynamoDB<br/>(WasteReports)"]
    LAMBDA -->|SynthesizeSpeech MP3| POLLY["Amazon Polly (Joanna)"]
    LAMBDA -->|Idempotent Alerts| SNS["Amazon SNS<br/>(waste-awareness-alerts)"]
```

---

## 3. Implemented Live Features vs. Proposed Future Enhancements

### Implemented & Tested Live on AWS
1. **Serverless REST API:** FastAPI wrapped with `Mangum` running on **AWS Lambda** behind **Amazon API Gateway (HTTP API v2)** with CORS and security headers.
2. **Private Image Storage:** Uploaded waste photos validated (JPEG/PNG/WEBP, max 5 MB, Pillow verification) and stored with AES-256 encryption in **private Amazon S3**; viewed safely via **1-hour Pre-Signed URLs** refreshed on read.
3. **Cloud Computer Vision:** Live **Amazon Rekognition** (`detect_labels`) analyzes uploaded photos and classifies waste (`plastic`, `organic`, `metal`, `paper`, `electronic`, `hazardous`, `general`), combined with deterministic rule-based urgency scoring (`low`, `medium`, `high`, `critical`).
4. **NoSQL Persistence:** **Amazon DynamoDB** (`WasteReports`) stores reports, status transitions (`reported` -> `in_progress` -> `resolved`), GPS coordinates, AI insights, and resolution notes using automatic Python `float` <-> `Decimal` serialization.
5. **Voice Confirmations:** **Amazon Polly** (`Joanna`) synthesizes spoken MP3 status summaries stored in S3 and playable directly from the React dashboard.
6. **Event Notifications & Observability:** **Amazon SNS** topic alerts with idempotency protection and live execution metrics/logs in **Amazon CloudWatch**.
7. **Live Web Dashboard:** React + Vite dashboard hosted on **Amazon S3 Static Website** displaying KPIs, category/priority charts, search, filters, photo upload, AI insights, voice playback, and status updates.

### Implemented Locally / Ready for External Tokens (Future Cloud Activation)
* **Google Gemini Multimodal Classification:** Code implemented (`src/services/ai_service.py`) — activates automatically when `GEMINI_API_KEY` is added.
* **WhatsApp Cloud API Webhook:** Implemented and unit-tested (`src/services/whatsapp_service.py` with Meta HMAC-SHA256 verification) — requires Meta Business App webhook registration & phone number token.
* **Make.com Workflow Automation:** Implemented and unit-tested (`src/services/notification_service.py`) — activates when `MAKE_WEBHOOK_URL` is configured.
* **Future Enhancements:** Amazon Cognito role-based authentication for municipal staff, geospatial hotspot clustering map, and DynamoDB TTL / ElastiCache distributed rate limiting.

---

## 4. Live Demonstration Script (3–4 Minutes)

1. **Open the Live S3 Dashboard:** Open `http://waste-to-awareness-ui-aditya-2026.s3-website.us-east-2.amazonaws.com` and show the existing live report (`WTA-842C5A`) loaded from DynamoDB + S3.
2. **Submit a New Live Report:** Click **`+ Report Waste`**, enter `College Main Gate`, description `Overflowing plastic bottles near entrance`, attach a `.jpg` photo, and click **`Submit Report`**.
3. **Show Real-Time AI & Storage:** Point out the generated Report ID, `CRITICAL` priority badge, **Amazon Rekognition** detected labels, and image rendered via an **S3 Pre-Signed URL**.
4. **Demonstrate Amazon Polly:** Click **`Polly Voice Summary`** on the card and play the generated MP3 audio.
5. **Update Status:** Change the status dropdown to **`In Progress`** or **`Resolved`**, enter a resolution note, and click **`Update`** to show KPIs and resolution percentage update.
6. **Show AWS Console Proof:** Briefly show:
   * **S3** (`waste-to-awareness-aditya-2026/reports/...`) with private access blocked
   * **DynamoDB** (`WasteReports` -> Explore table items)
   * **CloudWatch Logs** (`/aws/lambda/waste-awareness-api`) showing live Lambda invocation logs.

---

## 5. Expected Viva Questions & Answers

1. **Why did you use AWS Lambda + API Gateway instead of Amazon EC2?**
   * *Answer:* Lambda is serverless and event-driven—it scales automatically and costs $0.00 when idle, whereas an EC2 instance runs 24/7 and incurs hourly charges. `Mangum` lets our FastAPI application run cleanly inside Lambda without rewriting routes.
2. **Why store images in Amazon S3 instead of Amazon DynamoDB?**
   * *Answer:* DynamoDB has a strict 400 KB item size limit and is designed for structured key-value metadata. Smartphone photos are several megabytes, so we store images in S3 and save only the `s3_key` reference in DynamoDB.
3. **How do you keep uploaded citizen photos private if the React website displays them?**
   * *Answer:* The photo bucket (`waste-to-awareness-aditya-2026`) has all four `Block Public Access` settings enabled. The backend uses its IAM Execution Role to generate temporary **Pre-Signed URLs** (`generate_presigned_url`) that expire after 1 hour.
4. **How does AWS Lambda authenticate with S3, DynamoDB, Rekognition, Polly, and SNS without hardcoded keys?**
   * *Answer:* Through an **IAM Execution Role** (`waste-awareness-lambda-role`) attached directly to the Lambda function with least-privilege permissions. Boto3 automatically obtains temporary rotating credentials via AWS STS.
5. **What challenge did you solve when saving GPS coordinates and AI confidence scores to DynamoDB?**
   * *Answer:* DynamoDB rejects native Python `float` types to prevent floating-point precision loss. We implemented recursive `_convert_floats_to_decimals` and `_convert_decimals_to_floats` helpers in `dynamodb_service.py`.
6. **Why did you separate the UI bucket from the citizen photo bucket?**
   * *Answer:* Static website hosting requires public `s3:GetObject` access for `index.html` and JS/CSS assets, whereas citizen photo uploads must remain strictly private. Separating them enforces least privilege and prevents data exposure.

---

## 6. AWS Billing Protection & Post-Assessment Cleanup

* **Current Idle Cost:** **$0.00/hour** (No EC2, no RDS, no NAT Gateway). All services are within AWS Free Tier limits.
* **Automatic Cleanup Script:** After your assessment finishes, run:
  ```powershell
  .\.venv\Scripts\python cleanup_aws.py
  ```
  This deletes the API Gateway HTTP API, Lambda function, IAM role, SNS topic, public UI S3 bucket, and empties the photo S3 bucket.
* **Optional Console Cleanup:** In AWS Console ➔ DynamoDB ➔ Tables ➔ select `WasteReports` ➔ **Delete** (if you also want the empty table removed), and check **Billing & Cost Management** ➔ **Bills** to confirm `$0.00` charges.
