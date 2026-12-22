# Predylics — Agentic WhatsApp Platform

A modular Python/FastAPI and PostgreSQL 17 backend delivering two isolated WhatsApp Business workflows behind a shared transactional inbox/outbox engine:

1. **PIOLET Construction Material Ordering Assistant** — French text & voice WhatsApp ordering with optional AI product extraction, deterministic pricing/area arithmetic, quote versioning/replacement, and atomic stock reservation after explicit confirmation.
2. **Secure Medical Document Automation** — Zero-AI, strictly deterministic lab-report ingestion, verified WhatsApp sender identity binding, doctor-authenticated prescription authorization/revocation/replacement, private opaque-key PDF storage, pre-dispatch revalidation, and `UNKNOWN`-state reconciliation.

---

## 1. Problem Statement & Technical Assignment Mapping

This repository implements the technical assessment in [TEST TECHINIQUE.md](TEST%20TECHINIQUE.md) and follows [AGENTS.md](AGENTS.md):

| Deliverable | Location | Status |
| --- | --- | --- |
| Exercise 1 — PIOLET Ordering | [src/predylics/orders/](src/predylics/orders/), [src/predylics/ai/](src/predylics/ai/) | **Implemented and tested** (offline & PostgreSQL 17) |
| Exercise 2 — Medical Automation | [src/predylics/prescriptions/](src/predylics/prescriptions/), [src/predylics/storage/](src/predylics/storage/), [src/predylics/api/medical.py](src/predylics/api/medical.py) | **Implemented and tested** (offline & PostgreSQL 17) |
| WhatsApp Cloud API Adapter | [src/predylics/whatsapp/](src/predylics/whatsapp/), [src/predylics/api/webhook.py](src/predylics/api/webhook.py) | **Implemented & live-rehearsed** (Meta sandbox + mocked Graph API tests) |
| Production Docker Hardening | [Dockerfile](Dockerfile), [.dockerignore](.dockerignore), [compose.yaml](compose.yaml) | **Implemented and tested** (`docker build` verified) |
| GCP Terraform Foundation | [infra/main.tf](infra/main.tf), [infra/variables.tf](infra/variables.tf), [infra/outputs.tf](infra/outputs.tf), [infra/versions.tf](infra/versions.tf) | **Implemented and validated** (`terraform apply` NOT RUN) |
| GitHub Actions CI/CD | [.github/workflows/ci.yml](.github/workflows/ci.yml), [.github/workflows/deploy.yml](.github/workflows/deploy.yml) | **Implemented** (manual deploy NOT RUN) |
| Synthetic Medical Fixtures | `bilan-P01.pdf`, `ordonnance-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P02.pdf` | Preserved at root per `AGENTS.md`; excluded from Docker image |

---

## 2. Architecture Overview

```mermaid
flowchart TB
    Meta["Meta WhatsApp Cloud API\n(Text / Audio / PDF / Statuses)"] -->|"HTTPS + HMAC-SHA256"| Webhook["FastAPI Webhook\nPOST /webhooks/whatsapp"]
    Doctor["Authenticated Doctor"] -->|"Bearer Token"| MedAPI["FastAPI Doctor API\n/api/medical/*"]

    Webhook -->|"Unique (business_id, provider_id)"| Inbox[("PostgreSQL 17\ninbox / status_receipts")]
    MedAPI -->|"Explicit Grants & Audit"| MedDB[("PostgreSQL 17\npatients / registrations /\nprescriptions / authorizations")]
    MedAPI -->|"SHA-256 + Opaque UUID"| Storage[("Private Storage\nLocal / GCS Abstraction")]

    Inbox --> Worker["Durable Worker\n(Leases + Fencing)"]
    Worker -->|"orders (text/audio)"| PIOLET["PIOLET Deterministic Engine\n(Quotes + Atomic Inventory)"]
    PIOLET -.->|"Optional & Bounded\n(Orders Only)"| AI["Speech (faster-whisper)\n& LLM (NVIDIA / TokenRouter)"]
    Worker -->|"prescriptions (PDF)\nZERO AI"| MedFlow["Deterministic Medical Handler\n(Sender -> PDF -> Patient -> Grant)"]

    PIOLET --> Outbox[("PostgreSQL 17\noutbox / deliveries")]
    MedFlow --> Outbox
    MedFlow --> Storage
    Outbox -->|"Pre-Dispatch Revalidation\n& UNKNOWN Safety"| Dispatcher["Order & Medical Dispatchers"]
    Dispatcher -->|"Recording Sim (Default)\nor Opt-In Cloud API"| Meta
```

---

## 3. Technology Stack

- **Runtime:** Python 3.12, FastAPI, Uvicorn, Pydantic v2 (`pydantic-settings`), `httpx`
- **Persistence:** PostgreSQL 17, SQLAlchemy 2.0 (async + `asyncpg`), Alembic (`0001`–`0004`)
- **Security & Crypto:** `cryptography` (Fernet transient payload encryption), HMAC-SHA256 webhooks, SHA-256 token & document fingerprinting
- **PDF & Audio:** `pypdf` (deterministic structural validation & text extraction), optional `faster-whisper` + FFmpeg (orders speech only)
- **Quality & Infra:** Ruff, pytest, pytest-asyncio, multi-stage Docker, Terraform (`hashicorp/google ~> 6.0`), GitHub Actions

---

## 4. Repository Structure

```text
.
├── AGENTS.md, TEST TECHINIQUE.md, bilan-P0{1,2}.pdf, ordonnance-P0{1,2}.pdf
├── Dockerfile, .dockerignore, compose.yaml, pyproject.toml, alembic.ini, .env.example
├── .github/workflows/
│   ├── ci.yml                 # Automated PR & main verification (offline + PG 17 + Terraform + Docker)
│   └── deploy.yml             # Manual approval-gated GCP deployment via Workload Identity Federation
├── infra/
│   ├── versions.tf, variables.tf, main.tf, outputs.tf, README.md, .gitignore
├── migrations/
│   ├── env.py
│   └── versions/              # 0001_initial_persistence .. 0004_medical_workflow
├── src/
│   ├── main.py                # FastAPI app factory
│   └── predylics/
│       ├── config.py, logging.py, worker.py
│       ├── api/               # status.py, webhook.py, medical.py, errors.py
│       ├── whatsapp/          # events.py, client.py, audio.py, status.py, smoke.py
│       ├── messaging/         # models.py, envelopes.py, ingress.py, processing.py, dispatch.py
│       ├── orders/            # models.py, language.py, interpretation.py, service.py, persistence.py, handler.py, seed.py
│       ├── prescriptions/     # models.py, identity.py, auth.py, service.py, persistence.py, handler.py, dispatch.py, manage.py, seed.py
│       ├── storage/           # pdf.py, store.py
│       ├── ai/                # provider.py, config.py, chat.py, nvidia.py, tokenrouter.py, speech.py, check.py
│       ├── audit/             # models.py
│       └── db/                # base.py, record.py, session.py, health.py
├── tests/
│   ├── orders/, prescriptions/, whatsapp/, ai/, integration/
└── docs/
    ├── architecture.md, requirements-analysis.md, data-mapping.md, implementation-plan.md
    ├── PRODUCTION_READINESS.md, DEPLOYMENT_GUIDE.md, SECURITY_REVIEW.md, CI_CD.md
```

---

## 5. Local Installation & Environment Configuration (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
```

Generate a local Fernet encryption key for `.env` (`MESSAGE_ENCRYPTION_KEY`):

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Key environment variables (placeholders in [.env.example](.env.example); never commit `.env` or secrets):

| Group | Variables |
| --- | --- |
| Database | `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` |
| WhatsApp Webhooks & Cloud API | `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_API_VERSION`, `WHATSAPP_WEBHOOK_BASE_URL`, `MESSAGE_ENCRYPTION_KEY` |
| Optional Split Numbers | `ORDERS_PHONE_ID`, `MEDICAL_PHONE_ID` (distinct numeric IDs; overrides single `WHATSAPP_PHONE_NUMBER_ID`) |
| Medical Storage & Doctor Bootstrap | `MEDICAL_STORAGE_BACKEND` (`local`/`gcs`), `MEDICAL_STORAGE_DIR`, `MEDICAL_PDF_MAX_BYTES`, `MEDICAL_PDF_MAX_PAGES`, `DOCTOR_BOOTSTRAP_TOKEN` |
| Optional Order-Only AI | `NVIDIA_API_KEY`, `NVIDIA_BASE_URL`, `MODEL_NVIDIA`, `TOKENROUTER_API_KEY`, `TOKENROUTER_MODEL` |
| Opt-In Live Smoke Test | `WHATSAPP_LIVE_TESTS` (default `false`), `WHATSAPP_TEST_RECIPIENT` |

---

## 6. PostgreSQL Setup & Docker Instructions

### Host PostgreSQL 17 setup

```powershell
alembic upgrade head
alembic check
python -m predylics.orders.seed
uvicorn main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

### Production-hardened Docker build & Compose

```powershell
# Verified locally: builds multi-stage Python 3.12 non-root image (UID 10001)
docker build -t predylics:local .
docker compose config --quiet

# Proposed local Compose startup (requires POSTGRES_PASSWORD in .env)
docker compose up --build -d
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m predylics.orders.seed
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
docker compose down
```

---

## 7. Unit & PostgreSQL Integration Tests

```powershell
# Database-independent unit tests (opt-in live smoke test skips automatically)
pytest -q --ignore=tests/integration

# Full suite with a disposable PostgreSQL 17 database
$env:PREDYLICS_TEST_URL = "postgresql+asyncpg://predylics:<password>@127.0.0.1:5432/predylics_test"
try { pytest -q } finally { Remove-Item Env:PREDYLICS_TEST_URL }

# Lint, format, and dependency checks
ruff check .
ruff format --check .
pip check
```

---

## 8. PIOLET Ordering Demonstration (Deterministic Rules + Optional AI/Speech)

Initial catalogue (`python -m predylics.orders.seed`):

| SKU | Product | Coverage / Panel | Unit Price | Initial Stock |
| --- | --- | ---: | ---: | ---: |
| `STD` | Standard | 3 m² | €9.20 | 40 |
| `HYD` | Hydrofuge grand format | 3 m² | €14.80 | 12 |
| `MINI` | Hydrofuge compacte | 1.5 m² | €8.90 | 20 |

Verified offline scenarios ([test_piolet.py](tests/integration/test_piolet.py), [test_whatsapp_cloud.py](tests/integration/test_whatsapp_cloud.py)):
- **7 m² STD** -> `ceil(7 / 3) = 3 panels` -> **€27.60** (`27,60 €`).
- **5 m² HYD** -> `ceil(5 / 3) = 2 panels` -> **€29.60** (`29,60 €`).
- **5 HYD panels** -> **€74.00** (`74,00 €`), replacing Quote 1 (Quote 1 becomes `superseded` and cannot be confirmed).
- **Explicit confirmation only** (`Je valide le devis <N>`) -> atomic stock decrement and `"Votre commande est confirmée !"`. Bare `"Oui"`, negations, wrong threads, and stale quote versions never reserve stock.
- **Voice + LLM interpretation:** Audio is downloaded via Graph API (`WhatsAppAudioTranscriber`), validated, decoded via FFmpeg, transcribed preserving `source` and `confidence` metadata, and optionally interpreted by NVIDIA or TokenRouter on a minimal sanitized fragment; pricing, panel rounding, and stock reservations remain 100% deterministic.

---

## 9. Medical Document Automation Demonstration (Zero-AI)

1. **Bootstrap a doctor** (no SQL/code edits):
   `python -m predylics.prescriptions.manage create-doctor --username dr.alice --display-name "Dr Alice"`
2. **Register patients & upload/authorize prescriptions** via authenticated `/api/medical/*` endpoints (`Authorization: Bearer <token>`):
   - `POST /api/medical/patients` (separate `patient_key` + normalized E.164 `whatsapp_number`, active phone uniqueness enforced in PostgreSQL)
   - `POST /api/medical/patients/{id}/prescriptions` (validates PDF signature/structure/encryption/JS/SHA-256/patient ID match; stores privately under opaque UUID key; starts **`pending`**)
   - `POST /api/medical/authorizations/{id}/authorize` (explicit doctor authorization)
   - `POST /api/medical/authorizations/{id}/revoke` (revokes immediately, blocking even queued deliveries)
   - `PUT /api/medical/config/business-number` (rotates doctor WhatsApp number without code/env changes)
   - `POST /api/medical/deliveries/{id}/reconcile` (manual reconciliation for `UNKNOWN` timeout outcomes)
3. **Optional development fixture seeder:** `python -m predylics.prescriptions.seed --fixtures-dir . [--authorize]`
4. **Offline worker simulation:** `python -m predylics.worker --once --medical-media-dir <dir>`

Exact supplied fixture validation verified in automated tests: `bilan-P01.pdf` -> `ordonnance-P01.pdf`, `bilan-P02.pdf` -> `ordonnance-P02.pdf`; cross-patient swaps (`P01` <-> `P02`), unregistered senders, pending/revoked/superseded grants, duplicate messages, and tampered storage bytes produce zero deliveries.

---

## 10. WhatsApp Cloud API, AI Providers & Speech-to-Text

- **Worker modes:**
  - Default offline simulator (zero external calls): `python -m predylics.worker --once`
  - Opt-in live WhatsApp Cloud API: `python -m predylics.worker --transport whatsapp --once`
  - Opt-in order-only AI: `--llm-provider nvidia` or `--llm-provider tokenrouter`
  - Local French speech (requires `pip install -e ".[dev,speech]"`, FFmpeg, and local `faster-whisper` weights): `--speech-model speech-models/fr`
- **Opt-in live WhatsApp smoke test (never runs automatically; synthetic text only, no PDFs/orders):**

```powershell
# Dry-run configuration check (no network request, no secrets printed)
python -m predylics.whatsapp.smoke

# Opt-in live send to WHATSAPP_TEST_RECIPIENT
$env:WHATSAPP_LIVE_TESTS = "true"
try { python -m predylics.whatsapp.smoke --send } finally { Remove-Item Env:WHATSAPP_LIVE_TESTS }
```

- **Standalone NVIDIA config check (offline):** `python -m predylics.ai.check --provider nvidia`

---

## 11. Security Architecture, GCP Terraform & CI/CD

- **Security review:** [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md)
- **Production readiness & observability:** [docs/PRODUCTION_READINESS.md](docs/PRODUCTION_READINESS.md)
- **GCP & local deployment guide:** [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md)
- **Terraform foundation (`infra/`):** [infra/README.md](infra/README.md) — Cloud Run v2 API explicitly bound to dedicated least-privilege `google_service_account.runtime`, private versioned GCS bucket (`uniform_bucket_level_access`, `public_access_prevention = "enforced"`), and per-secret Secret Manager IAM bindings.
- **CI/CD pipeline:** [docs/CI_CD.md](docs/CI_CD.md) — automated `.github/workflows/ci.yml` (offline unit + PG 17 migrations/integration + Terraform validate + Docker hardening check) and manual approval-gated `.github/workflows/deploy.yml` using GCP Workload Identity Federation.

---

## 12. Verification Status & Honest Classification

### Verified in Phase 2.8–2.9 + Live Meta WhatsApp Sandbox Rehearsal

- **Implemented and tested (offline + PostgreSQL 17):**
  - `pytest -q` (disposable PostgreSQL 17): **228 passed, 1 skipped** (184 unit + 44 PostgreSQL integration tests; 1 opt-in live smoke test skipped).
  - `ruff check .`, `ruff format --check .`, `pip check`: **PASS**.
  - `alembic upgrade head`, `alembic check`, `alembic downgrade 0003`, `alembic upgrade head`: **PASS**.
  - `docker compose config --quiet`, `docker build`: **PASS** (verified non-root UID `10001` and zero `.pdf`/`.env` files in image).
  - `terraform -chdir=infra fmt -check -recursive`, `init -backend=false`, `validate`: **PASS**.
- **Local French Speech-to-Text (`faster-whisper`) Verification:**
  - Installed `faster-whisper==1.2.1` (`pip install -e ".[dev,speech]"`) with local `Systran/faster-whisper-base` (int8 CPU) weights in gitignored `speech-models/fr/`.
  - Verified end-to-end `WhatsAppAudioTranscriber` -> Ogg/Opus validation -> FFmpeg 16 kHz mono WAV -> direct PCM-to-`float32` `numpy` decoding -> `LocalSpeech.from_model` -> `interpret()` -> deterministic PIOLET calculation (`"Il me faut 7 mètres carrés de plaques standard."` -> `STD`, `3 panels`, `27,60 €`).
- **Live Meta WhatsApp Cloud API Sandbox Rehearsal (Redacted, Synthetic Fixtures Only):**
  - Verified live HTTPS webhook challenge (`GET /webhooks/whatsapp` -> `200 OK`) and `whatsapp_business_account` `messages` subscription via Meta Cloud API + Cloudflare Tunnel.
  - **PIOLET (Exercise 1):** Texted `Il me faut 7 m² de plaques standard` -> received **Devis 1** (`3 pièces STD`, `27,60 €`); changed to `5 pièces HYD` -> invalidated Devis 1, rejected stale `Je valide le devis 1` and user-injected price text, issued **Devis 2** (`5 pièces HYD`, `74,00 €`); confirmed `Je valide le devis 2` -> received `Votre commande est confirmée !` (`HYD: 12 -> 7`, `STD: 40`, 1 order/reservation, all 7 outbound replies confirmed `delivered` via 21 live Meta status webhook receipts).
  - **Medical PDF Automation (Exercise 2 — synthetic P01/P02 only):** Registered synthetic patient `P01`, uploaded (`pending`) and explicitly authorized `ordonnance-P01.pdf` through `/api/medical/*`. Sent `bilan-P02.pdf` over WhatsApp -> downloaded from Meta Graph API, rejected deterministically (`identity_match=rejected`, `reason=patient_identifier_mismatch`, 0 deliveries). Sent `bilan-P01.pdf` -> matched `P01`, uploaded & sent `prescription.pdf` (`ordonnance-P01.pdf`) back in the same WhatsApp thread (`Delivery.status=SENT`, `Outbox.state=delivered`, 1 receipt, 1 delivery).
- **Implemented but not live-verified:** Live NVIDIA/TokenRouter inference, live Meta WhatsApp voice-note transport (local `faster-whisper` Ogg/Opus voice-to-quote pipeline verified offline), and a concrete `google-cloud-storage` SDK implementation of `CloudObjectClient` (only the `CloudObjectStorage` adapter + protocol is implemented and tested with an in-memory fake).
- **Documented / proposed:** Cloud Run worker provisioning, Cloud SQL PostgreSQL 17 deployment, Cloud Run migration job, Cloud Monitoring/Alerting setup, Secret Manager version bootstrap, and manual `deploy.yml` execution.
- **Not implemented:** Formal healthcare regulatory compliance (HDS/GDPR/HIPAA), OIDC/MFA doctor identity federation, multi-region HA.
- **GitHub-hosted CI note:** All CI checks passed locally. GitHub Actions run `50868965118` on `main` triggered cleanly but did not start jobs due to a GitHub account billing/spending-limit restriction on private repositories.

---

## 13. Design & Reference Documentation

[Submission Summary](docs/SUBMISSION_SUMMARY.md) · [Requirements Traceability](docs/REQUIREMENTS_TRACEABILITY.md) · [Demo Guide](docs/DEMO_GUIDE.md) · [Architecture](docs/architecture.md) · [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) · [Security Review](docs/SECURITY_REVIEW.md) · [Production Readiness](docs/PRODUCTION_READINESS.md) · [CI/CD](docs/CI_CD.md) · [Terraform](infra/README.md) · [Fixture Mapping](docs/data-mapping.md) · [Implementation Plan](docs/implementation-plan.md)
