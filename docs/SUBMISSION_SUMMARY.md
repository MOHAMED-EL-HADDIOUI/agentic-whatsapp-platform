# Technical Evaluation Submission Summary

- **Project Title:** Predylics — Agentic WhatsApp Platform
- **GitHub Repository:** https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform
- **Default Branch:** `main`

## 1. Architecture Overview

Predylics is a modular Python 3.12 / FastAPI / PostgreSQL 17 platform consisting of:
- **HTTP API (`src/main.py`, `src/predylics/api/`)**: Meta WhatsApp webhook ingress (`GET`/`POST /webhooks/whatsapp`), liveness/readiness probes (`/health`, `/ready`), authenticated doctor management API (`/api/medical/*`), and zero-dependency built-in **Espace Médecin** web console (`/doctor`) with encrypted `HttpOnly` sessions and CSRF protection.
- **Transactional Messaging Core (`src/predylics/messaging/`)**: Durable PostgreSQL inbox/outbox with unique provider deduplication, per-conversation ordering, bounded leases with fencing tokens, Fernet-encrypted transient payloads, and delivery status reconciliation (`accepted`, `sent`, `delivered`, `read`, `failed`, `unknown`).
- **Background Worker (`src/predylics/worker.py`)**: Processes queued messages outside database transactions, commits domain transitions atomically, and dispatches replies via pluggable transports (offline recording simulator by default; opt-in Meta Cloud API via `--transport whatsapp`).

## 2. Two Implemented Use Cases

1. **PIOLET Construction Material Ordering (`src/predylics/orders/`, `src/predylics/ai/`)**:
   - Handles French text and voice WhatsApp requests in one conversation thread.
   - Deterministic `Decimal` area rounding (`ceil(area / coverage)`) and integer-cent pricing across `STD` (3 m², €9.20, stock 40), `HYD` (3 m², €14.80, stock 12), and `MINI` (1.5 m², €8.90, stock 20).
   - Verified calculations: `7 m² STD = 3 panels = €27.60`; `5 m² HYD = 2 panels = €29.60`; `5 HYD panels = €74.00`.
   - Edits immediately mark prior quotes `superseded`. Stock is decremented atomically inside PostgreSQL row locks only after explicit confirmation (`"Je valide le devis <N>"`).
   - Optional AI (`NVIDIA` / `TokenRouter`) and speech (`faster-whisper`) adapters are isolated strictly to `orders` and cannot mutate prices, stock, or confirmations.

2. **Secure Medical Document Automation (`src/predylics/prescriptions/`, `src/predylics/storage/`)**:
   - **Zero-AI / Zero-LLM design**: Never imports or calls any AI, LLM, or speech module.
   - Verified WhatsApp sender ID resolution against registered patients with normalized E.164 numbers and separate clinical IDs (`patient_key`), checked before retrieving media.
   - Deterministic PDF validation (`%PDF-1.x`/`2.x`, `%%EOF`, size/page bounds, non-encryption, active JS/action blocking, filename traversal blocking, SHA-256 fingerprinting, deterministic clinical patient ID extraction).
   - Doctor-authenticated API (`/api/medical/*`) and CLI (`predylics.prescriptions.manage`) for patient registration, number rotation, prescription upload (always starting `pending`), explicit authorization, revocation with reason, version replacement (`superseded`), business number rotation, and audit/delivery inspection.
   - Private opaque-key storage (`LocalPrivateStorage` implemented & tested; `CloudObjectStorage` adapter tested with fake client), pre-dispatch revalidation of all 7 invariants under lock, duplicate suppression, and `UNKNOWN`-state safety with manual doctor reconciliation.

## 3. Technology Stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, `httpx`, `pypdf`, `cryptography`
- **Database:** PostgreSQL 17, SQLAlchemy 2.0 (async + `asyncpg`), Alembic (`0001`–`0005`)
- **Quality & Testing:** pytest, pytest-asyncio, Ruff
- **Container & Infra:** Multi-stage non-root Docker (UID `10001`), Docker Compose, Terraform (`hashicorp/google ~> 6.0`), GitHub Actions

## 4. Key Security Decisions

- Constant-time HMAC-SHA256 webhook verification (`X-Hub-Signature-256`) and constant-time challenge validation; unverified `contacts[].profile.name` ignored.
- Strict separation between order AI/speech and zero-AI medical processing (enforced by AST and runtime tests).
- PostgreSQL immutability triggers on `audit_events`, `prescriptions`, `reports`, `quotes`, `registrations`, and `authorizations`.
- Media download SSRF defense (`https://` only, redirects disabled, Meta host allowlist) and zero secrets/PDFs in logs or production Docker image layers.
- Never auto-retry ambiguous outbound sends (`TimeoutError` / 5xx -> `UNKNOWN`).

## 5. Automated Test, Validation & Live Rehearsal Results

- **Unit tests (`pytest -q --ignore=tests/integration`)**: **188 passed, 1 skipped** (opt-in live smoke test).
- **PostgreSQL 17 integration tests**: **45 passed** (full suite: **233 passed, 1 skipped, 0 failed**).
- **Static & dependency checks**: `ruff check .`, `ruff format --check .`, `pip check` — **PASS**.
- **Migrations**: `alembic upgrade head`, `alembic check` (zero drift), `alembic downgrade 0003`, `alembic upgrade head` — **PASS**.
- **Docker**: `docker compose config --quiet`, `docker compose --profile simulation config --quiet`, `docker build -t predylics:final-audit .` (UID `10001`, zero `.pdf`/`.env`/dev packages) — **PASS**.
- **Terraform (`infra/`)**: `terraform fmt -check -recursive`, `init -backend=false`, `validate` — **PASS**.
- **Local French Speech-to-Text (`faster-whisper`):** Verified `faster-whisper==1.2.1` + `Systran/faster-whisper-base` (int8 CPU) end-to-end on real French Ogg/Opus voice audio through `WhatsAppAudioTranscriber` -> FFmpeg -> `LocalSpeech.from_model` -> `interpret()` -> deterministic `STD` quote (`7 m²` -> `3 panels`, `27,60 €`).
- **Live Meta WhatsApp Cloud API Sandbox Rehearsal (Redacted, Synthetic Fixtures Only):**
  - **Exercise 1 (PIOLET):** Live webhook -> `7 m² STD` (`Devis 1`, 3 panels, `27,60 €`) -> replacement `5 HYD` (`Devis 1` invalidated, stale confirmation rejected, `Devis 2`, 5 panels, `74,00 €`) -> `Je valide le devis 2` -> `Votre commande est confirmée !` (`HYD: 12 -> 7`, `STD: 40`, all 7 replies confirmed `delivered` via 21 Meta status webhooks).
  - **Exercise 2 (Medical PDF):** Authenticated doctor registered synthetic `P01`, uploaded & authorized `ordonnance-P01.pdf` via `/api/medical/*`. Live `bilan-P02.pdf` rejected (`patient_identifier_mismatch`, 0 deliveries); live `bilan-P01.pdf` triggered `prescription.pdf` (`ordonnance-P01.pdf`) in the same thread (`Delivery.status=SENT`, `Outbox.state=delivered`).

## 6. Local Demonstration & Infrastructure Preparation

- Reproducible local walkthroughs (PIOLET, quote invalidation, medical P01/P02 automation, duplicate/`UNKNOWN` handling, webhook security): [DEMO_GUIDE.md](DEMO_GUIDE.md).
- Requirements-to-code/test mapping: [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md).
- GCP Terraform foundation (`infra/main.tf`) provisions Cloud Run v2 API bound to least-privilege `google_service_account.runtime`, private versioned GCS bucket, and Secret Manager containers (with companion worker, Cloud SQL 17, migration job, and monitoring documented in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)).
- GitHub Actions CI/CD workflows (`.github/workflows/ci.yml`, `deploy.yml`): [CI_CD.md](CI_CD.md).

## 7. Known Limitations & Live Integration Status

- **Live WhatsApp Cloud API:** **LIVE-REHEARSED (Meta Sandbox — Text & PDF)** — Verified end-to-end for PIOLET text ordering and synthetic P01/P02 PDF dispatch via real Meta Graph API webhooks & outbound calls; automated pytest suite remains offline-mocked (live handset voice note not recorded over Meta transport, though local `faster-whisper` Ogg/Opus voice-to-quote pipeline is verified).
- **Live NVIDIA / TokenRouter AI:** **NOT RUN** in live rehearsal or automated tests (verified via mocked HTTP and offline config check `predylics.ai.check`).
- **Concrete GCS SDK client (`GoogleCloudStorageClient`):** Implemented in `src/predylics/storage/gcs.py` (optional `[gcs]` extra) and wired into `build_storage()` with mocked SDK unit tests; live GCP bucket access NOT RUN.
- **GCP Deployment (`terraform apply`):** **NOT RUN** (local validation only; Secret Manager initial versions must be added out-of-band before Cloud Run applies `version = "latest"`).
- **GitHub-hosted CI execution (`run 50868965118`):** Blocked by the GitHub account's private-repository billing/spending limit (jobs did not start); all equivalent CI commands passed locally.
- **Regulatory compliance:** No GDPR, HDS, or HIPAA compliance is claimed; synthetic fictional PDFs only.
