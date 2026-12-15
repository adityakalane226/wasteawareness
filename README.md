# Waste to Awareness — AI-Powered Waste Detection & Community Reporting System

A full-stack, serverless-ready civic reporting platform built with **Python (FastAPI)**, **React (Vite)**, **Google Gemini**, **Amazon Rekognition**, **Amazon S3**, **Amazon DynamoDB**, **Amazon Polly**, **Amazon SNS**, **WhatsApp Cloud API**, and **AWS SAM (Lambda + API Gateway)**.

Citizens can report overflowing bins, plastic litter, or hazardous waste via the Web Dashboard or WhatsApp using photos, text, voice notes, and optional GPS coordinates. AI classifies the waste, deterministic business rules assign urgency priority, maintenance teams track and resolve issues on a live dashboard, and voice confirmations are generated on demand.

---

## Architecture Diagram

```mermaid
flowchart LR
    U[Citizen / Web UI / WhatsApp] -->|HTTPS / Webhook| APIGW[Amazon API Gateway]
    APIGW -->|ASGI Event| LAMBDA[AWS Lambda + FastAPI / Mangum]
    LAMBDA -->|Store Photos| S3[(Amazon S3 Private Bucket)]
    LAMBDA -->|Multimodal AI| GEMINI[Google Gemini 2.5 Flash]
    LAMBDA -->|Vision Labels| REK[Amazon Rekognition]
    LAMBDA -->|Persist Reports| DDB[(Amazon DynamoDB)]
    LAMBDA -->|Voice Confirmation| POLLY[Amazon Polly]
    LAMBDA -->|Idempotent Alerts| NOTIFY[Amazon SNS / Make.com / WhatsApp]
    LAMBDA -->|Logs| CW[Amazon CloudWatch]
    REACT[React Dashboard] -->|REST API| APIGW
```

---

## Project Structure

```text
waste_awareness_project/
├── .env.example                 # Environment variables template
├── .gitignore
├── requirements.txt             # Python backend dependencies
├── template.yaml                # AWS SAM Infrastructure as Code (Lambda, API Gateway, S3, DynamoDB, SNS)
├── README.md
├── src/
│   ├── __init__.py
│   ├── config.py                # Centralized environment settings
│   ├── schemas.py               # Pydantic models and Enums
│   ├── main.py                  # FastAPI REST API + webhooks + security middleware
│   ├── lambda_handler.py        # Mangum ASGI adapter for AWS Lambda
│   ├── verify_environment.py    # Local environment verification script
│   └── services/
│       ├── ai_service.py        # Google Gemini + Amazon Rekognition + offline fallback
│       ├── aws_utils.py         # IAM Execution Role detection & Lambda /tmp path helper
│       ├── dynamodb_service.py  # DynamoDB CRUD repository + Float/Decimal serialization
│       ├── image_service.py     # MIME, size (5MB), and Pillow image integrity validation
│       ├── notification_service.py # Make.com + Amazon SNS + idempotency & retries
│       ├── polly_service.py     # Amazon Polly TTS confirmation generator
│       ├── priority_service.py  # Deterministic rule-based urgency engine
│       ├── report_workflow.py   # Shared report submission pipeline
│       ├── s3_service.py        # Private S3 uploads + AES256 + Pre-signed URLs
│       ├── security_middleware.py # Rate limiting & defensive HTTP security headers
│       ├── storage_service.py   # Local in-memory repository fallback
│       └── whatsapp_service.py  # WhatsApp Cloud API verification, HMAC, media & replies
├── frontend/                    # React + Vite Dashboard
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── App.jsx
│       ├── api.js
│       ├── index.css
│       └── components/
│           ├── ReportCard.jsx
│           ├── StatsAndCharts.jsx
│           └── SubmitReportModal.jsx
└── tests/                       # Pytest unit & integration test suite
```

---

## AWS & AI Service Selection Rationale

| Service | Purpose | Why Selected | MVP / Optional |
| :--- | :--- | :--- | :--- |
| **FastAPI + Mangum** | REST API & ASGI Lambda adapter | Typed validation, Swagger UI, runs both locally (Uvicorn) and serverless (Lambda) | Essential |
| **AWS Lambda + API Gateway** | Serverless compute & HTTPS routing | Zero idle server cost, automatic scaling, free tier friendly | Essential (Cloud) |
| **Amazon S3** | Private object storage for photos | Databases cannot efficiently store MBs of binary photos; accessed via time-limited Pre-signed URLs | Essential |
| **Amazon DynamoDB** | NoSQL report metadata store | Serverless pay-per-request, single-digit ms reads, 25 GB permanent Free Tier | Essential |
| **Google Gemini** | Multimodal waste classification & summary | Contextual waste categorization and clean descriptions | Essential |
| **Amazon Rekognition** | Computer vision label detection | Complementary AWS-native object labeling | Essential |
| **Amazon Polly** | Text-to-speech confirmations | Generates accessible MP3 voice confirmations for reports | Optional |
| **Amazon SNS / Make.com** | Maintenance alerts & workflow automation | Idempotent notifications on report creation and status changes | Optional |
| **WhatsApp Cloud API** | Citizen reporting via WhatsApp | Text, image, GPS location, and voice reporting webhook | Optional |

---

## Local Development Setup (Windows PowerShell)

### 1. Backend Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python src/verify_environment.py
```

Run the backend locally:
```powershell
uvicorn src.main:app --reload --port 8000
```
- API Root: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`

### 2. Frontend Dashboard Setup
```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```
- Dashboard UI: `http://localhost:5173`

### 3. Run Automated Tests
From the project root:
```powershell
.\.venv\Scripts\python -m pytest -v
```

---

## Key REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | System health check |
| `POST` | `/api/v1/reports` | Submit report (`multipart/form-data` with optional image & GPS) |
| `GET` | `/api/v1/reports` | List reports with optional `status`, `priority`, `category` filters |
| `GET` | `/api/v1/reports/{report_id}` | Retrieve single report details |
| `PATCH` | `/api/v1/reports/{report_id}/status` | Update status (`reported` -> `in_progress` -> `resolved`) |
| `GET` | `/api/v1/stats` | Aggregated counts and resolution rate for dashboard charts |
| `GET` | `/api/v1/reports/{report_id}/voice` | Generate spoken confirmation audio (Amazon Polly) |
| `GET` | `/api/v1/webhooks/whatsapp` | Meta WhatsApp webhook verification |
| `POST` | `/api/v1/webhooks/whatsapp` | Receive WhatsApp text, image, location, and audio messages |

---

## Serverless Cloud Deployment (AWS SAM)

Prerequisites: AWS CLI (`aws configure`) and AWS SAM CLI (`sam --version`).

```powershell
sam build
sam deploy --guided
```
`template.yaml` provisions:
- `WasteAwarenessHttpApi` (API Gateway HTTP API with CORS)
- `WasteAwarenessApiFunction` (Lambda running `src.lambda_handler.handler`)
- `WasteReportsBucket` (Private AES256-encrypted S3 bucket)
- `WasteReportsTable` (On-demand DynamoDB table)
- `WasteAlertsTopic` (SNS topic)
- Least-privilege IAM execution role policies (zero hardcoded AWS credentials in Lambda).

To monitor live Lambda logs in Amazon CloudWatch:
```powershell
sam logs --stack-name waste-to-awareness --tail
```

---

## Monthly AWS Cost Estimate (Hackathon / Small Campus Scale)

Assuming **5,000 reports/month**, ~2 MB average image size (~10 GB stored):
- **AWS Lambda (512 MB, ~500 ms avg):** Covered by Free Tier (1M requests/month free) -> **$0.00**
- **Amazon API Gateway (HTTP API):** 5,000 calls (1M free/month for 12 months, otherwise ~$0.005) -> **$0.00–$0.01**
- **Amazon S3:** First 5 GB free in 12-month Free Tier; ~5 GB overage at ~$0.023/GB -> **$0.00–$0.12**
- **Amazon DynamoDB:** Covered by permanent Free Tier (25 GB + 25 WCU/RCU free) -> **$0.00**
- **Amazon Rekognition:** First 1,000 images/month free (12 months), then $0.001/image -> **$0.00–$4.00**
- **Amazon Polly & SNS:** Covered under Free Tier limits for low volumes -> **$0.00**

Estimated total at hackathon/pilot scale: **~$0.00 to $4.15/month**.

---

## Hackathon Demo Script & Viva Preparation

### Live Demo Flow
1. Open the React Dashboard (`http://localhost:5173`) and show live KPIs and category charts.
2. Click **+ Report Waste**, upload a photo of plastic/overflowing trash near `College Main Gate`, leave category as `GENERAL`, and submit.
3. Show the generated report ID (`WTA-...`), automatic AI classification, `CRITICAL`/`HIGH` rule-based priority, and stored image preview.
4. Click **Polly Voice Summary** to play the spoken confirmation.
5. Update status from `Reported` -> `In Progress` -> `Resolved` with resolution notes and watch the dashboard resolution rate update in real time.

### Common Interview / Viva Questions
1. **Why store images in S3 instead of DynamoDB?** DynamoDB items have a 400 KB limit, whereas photos are several megabytes. S3 is cheap, durable object storage, and DynamoDB stores only the `s3_key` reference.
2. **How are S3 images kept private while displayed on the dashboard?** Public bucket access is completely blocked; the backend signs temporary time-limited **Pre-Signed URLs** using IAM permissions.
3. **Why combine AI with deterministic Python rules?** AI handles visual classification, while deterministic rules guarantee safety-critical keywords (like *hospital*, *sewage*, *overflowing*) are never downgraded by probabilistic AI variance.
4. **How does FastAPI run on AWS Lambda without Uvicorn?** **Mangum** adapts AWS API Gateway JSON events into ASGI calls understood by FastAPI, and `/tmp` is used instead of local disk because Lambda's `/var/task` directory is read-only.
5. **How do you prevent duplicate notifications?** Every notification generates an idempotency key (`event_type:report_id:status`) and suppresses repeated dispatches for the same state transition.

### Current Limitations & Future Enhancements
- In-memory rate limiting and notification idempotency cache reset across Lambda cold starts (production upgrade: store in DynamoDB TTL table or Amazon ElastiCache).
- Add authentication (Amazon Cognito / JWT) for maintenance team status updates.
- Add geospatial clustering map (Leaflet / Mapbox) for municipal route optimization.
#   w a s t e a w a r e n e s s  
 