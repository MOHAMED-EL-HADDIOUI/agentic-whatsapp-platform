# Deployment Guide (Local Docker & Google Cloud Platform)

**Project:** Predylics — Agentic WhatsApp Platform

> **Important:** Commands marked **Verified locally** were executed during Phase 2.8. Commands marked **Proposed (not executed)** require your own Google Cloud project, Meta Business account, and explicit authorization.

## 1. Local Docker Deployment (Verified)

### Build and verify the hardened image (PowerShell)

```powershell
docker build -t predylics:local .
docker run --rm --entrypoint id predylics:local -u
# Expected output: 10001 (non-root)
```

### Run via Docker Compose (Proposed local stack)

1. Copy `.env.example` to `.env` and populate `POSTGRES_PASSWORD` (and messaging keys if enabling webhooks):

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
```

2. Validate Compose configuration and bring up services:

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m predylics.orders.seed
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
```

3. Optional offline simulation worker:

```powershell
docker compose --profile simulation up -d --build api worker
docker compose --profile simulation down
```

## 2. Google Cloud Platform Architecture (Proposed — Not Provisioned)

```mermaid
flowchart LR
    Meta["Meta WhatsApp Cloud API"] -->|"HTTPS POST (HMAC-SHA256)"| CR_API["Cloud Run API\n(predylics-api)"]
    Doctor["Doctor Client"] -->|"HTTPS Bearer Auth"| CR_API
    CR_API -->|"Private VPC"| SQL[("Cloud SQL\nPostgreSQL 17")]
    CR_API -->|"Scoped IAM"| GCS[("Private GCS Bucket\n(Medical PDFs)")]
    CR_API -->|"Scoped Secret Accessor"| SM["Secret Manager"]
    Worker["Cloud Run Worker\n(min=1, internal)"] -->|"Private VPC"| SQL
    Worker -->|"Scoped IAM"| GCS
    Worker -->|"HTTPS Graph API"| Meta
    Worker -.->|"Orders Only (Optional)"| AI["NVIDIA / TokenRouter"]
```

### Required GCP Prerequisites

1. Enable APIs: `run.googleapis.com`, `secretmanager.googleapis.com`, `storage.googleapis.com`, `artifactregistry.googleapis.com`, `sqladmin.googleapis.com`, `iam.googleapis.com`.
2. Create an Artifact Registry Docker repository and push an immutable image digest.
3. Configure Terraform remote state (GCS bucket with versioning + uniform access).
4. Provision a private Cloud SQL PostgreSQL 17 instance and run `alembic upgrade head` via a dedicated Cloud Run Job before serving traffic.
5. Bootstrap Secret Manager containers first (`terraform apply -target=google_secret_manager_secret.app`) and populate initial secret versions out-of-band via `gcloud secrets versions add` (never via `.tfvars` in Git) so Cloud Run's `version = "latest"` references resolve on first revision:
   - `WHATSAPP_ACCESS_TOKEN`
   - `WHATSAPP_VERIFY_TOKEN`
   - `WHATSAPP_APP_SECRET`
   - `MESSAGE_ENCRYPTION_KEY`
   - `POSTGRES_PASSWORD`
   - Optional (only when `enable_nvidia_ai=true` or `enable_tokenrouter_ai=true`): `NVIDIA_API_KEY`, `TOKENROUTER_API_KEY`
6. `MEDICAL_STORAGE_BACKEND=gcs` is wired to `GoogleCloudStorageClient` (`src/predylics/storage/gcs.py`), which is installed in the production `Dockerfile` via `".[gcs]"` and uses Application Default Credentials (Cloud Run runtime service account). Run a live staging verification against the provisioned private bucket before production traffic (live GCP bucket access has NOT been executed).

### Terraform Workflow (`infra/`)

**Local validation (Verified):**

```powershell
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

**Cloud plan & apply (Proposed — NOT RUN):**

```powershell
terraform -chdir=infra init
terraform -chdir=infra plan `
  -var="project_id=<your-gcp-project>" `
  -var="region=europe-west1" `
  -var="environment=staging" `
  -var="container_image=europe-west1-docker.pkg.dev/<project>/<repo>/predylics@sha256:<digest>"
# Review plan carefully before applying:
# terraform -chdir=infra apply
```

## 3. Meta Webhook Cutover (Proposed)

1. Point the Meta App Dashboard webhook callback URL to `https://<cloud-run-or-custom-domain>/webhooks/whatsapp`.
2. Set `WHATSAPP_VERIFY_TOKEN` and subscribe to the `messages` field.
3. Confirm `GET /webhooks/whatsapp` challenge succeeds without logging query parameters.
4. Run `python -m predylics.whatsapp.smoke` (dry run first, then opt-in `--send` with `WHATSAPP_LIVE_TESTS=true` to a synthetic test recipient).
