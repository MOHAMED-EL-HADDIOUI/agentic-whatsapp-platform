<div align="center">

![Predylics — Agentic WhatsApp Platform](docs/assets/hero-banner.svg)

<br/>

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-336791?style=for-the-badge&logo=postgresql&logoColor=white)
![WhatsApp Cloud API](https://img.shields.io/badge/WhatsApp-Cloud_API_v22-25D366?style=for-the-badge&logo=whatsapp&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Non--Root_UID_10001-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-GCP_Validated-7B42BC?style=for-the-badge&logo=terraform&logoColor=white)

![Local Suite: 235 Passed · 1 Skipped](https://img.shields.io/badge/Local_PostgreSQL_17_Suite-235_Passed_%C2%B7_1_Skipped-10B981?style=flat-square)
![Meta Sandbox: Text & PDF Rehearsed](https://img.shields.io/badge/Meta_Sandbox_Rehearsal-Text_%26_PDF_Verified-0EA5E9?style=flat-square)
![French STT: faster-whisper Verified](https://img.shields.io/badge/French_STT-faster--whisper_Verified_Locally-6366F1?style=flat-square)
![Medical Core: Zero-AI](https://img.shields.io/badge/Medical_Workflow-Zero--AI_Deterministic-F43F5E?style=flat-square)

<p>
  <a href="#architecture-in-motion">Architecture</a> &nbsp;·&nbsp;
  <a href="#exercise-1--piolet-ordering">PIOLET Ordering</a> &nbsp;·&nbsp;
  <a href="#exercise-2--medical-document-vault">Medical Vault</a> &nbsp;·&nbsp;
  <a href="#quickstart-windows-powershell">Quickstart</a> &nbsp;·&nbsp;
  <a href="#verification-status--honest-classification">Verification</a> &nbsp;·&nbsp;
  <a href="#documentation-hub">Docs</a>
</p>

</div>

![Divider](docs/assets/pulse-divider.svg)

## Why Predylics?

**Predylics** is a modular **Python 3.12 / FastAPI / PostgreSQL 17** backend implementing the two WhatsApp workflows specified in [TEST TECHINIQUE.md](TEST%20TECHINIQUE.md) (following [AGENTS.md](AGENTS.md)) behind one durable, transactional inbox/outbox engine — with an **AST- and runtime-enforced security wall** between AI-assisted ordering and deterministic medical automation.

<table>
<tr>
<td width="50%" valign="top">

### 1. PIOLET Construction Ordering
*French text & voice WhatsApp ordering in a single thread*

- **Deterministic math:** Exact `Decimal` area rounding (`ceil(area / coverage)`) and integer-cent pricing (`STD`, `HYD`, `MINI`).
- **Quote lifecycle:** Versioned immutable quotes (`Devis 1`, `Devis 2`); edits immediately mark prior quotes `superseded`.
- **Safe confirmation:** Stock decrements atomically inside PostgreSQL row locks **only** on explicit `"Je valide le devis <N>"`.
- **Bounded optional AI & speech:** Local `faster-whisper` French STT + optional sanitized-fragment LLM (`NVIDIA` / `TokenRouter`) that can never alter prices, stock, or confirmations.

</td>
<td width="50%" valign="top">

### 2. Secure Medical Document Vault
*Zero-AI, strictly deterministic prescription delivery*

- **Zero-AI guarantee:** Never imports or invokes any LLM, embeddings, or speech provider (verified by AST & runtime tests).
- **Verified identity:** Resolves verified WhatsApp sender ID -> normalized E.164 registration -> separate clinical `patient_key` **before** fetching media.
- **Doctor-controlled grants & `/doctor` console:** Built-in zero-dependency FastAPI **Espace Médecin** (`/doctor`) + `/api/medical/*` API & CLI with encrypted `HttpOnly; SameSite=Strict` sessions, CSRF protection (no `localStorage`), and 5 sections (*Patients*, *Ordonnances*, *Autorisations*, *Configuration*, *Historique & traçabilité*).
- **Private vault & safety:** `%PDF` signature + SHA-256 checks, opaque UUID storage, 7-point pre-dispatch revalidation, and `UNKNOWN`-state reconciliation (no blind retries on timeout).

</td>
</tr>
</table>

### Assessment Deliverable Map

| Deliverable | Repository Location | Observed Status |
| --- | --- | --- |
| Exercise 1 — PIOLET Ordering | [src/predylics/orders/](src/predylics/orders/), [src/predylics/ai/](src/predylics/ai/) | **Implemented & tested** (unit + PG 17 + local `faster-whisper` + Meta sandbox text) |
| Exercise 2 — Medical Automation | [src/predylics/prescriptions/](src/predylics/prescriptions/), [src/predylics/storage/](src/predylics/storage/), [src/predylics/api/medical.py](src/predylics/api/medical.py), [src/predylics/api/doctor_console.py](src/predylics/api/doctor_console.py) | **Implemented & tested** (unit + PG 17 + `/doctor` UI + Meta sandbox P01/P02) |
| WhatsApp Cloud API Adapter | [src/predylics/whatsapp/](src/predylics/whatsapp/), [src/predylics/api/webhook.py](src/predylics/api/webhook.py) | **Implemented & live-rehearsed** (Meta sandbox + mocked Graph API tests) |
| Production Docker Hardening | [Dockerfile](Dockerfile), [.dockerignore](.dockerignore), [compose.yaml](compose.yaml) | **Implemented & tested** (multi-stage non-root UID `10001`) |
| GCP Terraform Foundation | [infra/main.tf](infra/main.tf), [infra/variables.tf](infra/variables.tf), [infra/outputs.tf](infra/outputs.tf), [infra/versions.tf](infra/versions.tf) | **Implemented & validated** (`fmt`, `init -backend=false`, `validate`; `apply` NOT RUN) |
| GitHub Actions CI/CD | [.github/workflows/ci.yml](.github/workflows/ci.yml), [.github/workflows/deploy.yml](.github/workflows/deploy.yml) | **Implemented** (verified locally; GitHub-hosted run blocked by account billing) |
| Synthetic Medical Fixtures | `bilan-P01.pdf`, `ordonnance-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P02.pdf` | Preserved at root per [AGENTS.md](AGENTS.md); excluded from Docker image |

![Divider](docs/assets/pulse-divider.svg)

## Architecture in Motion

![Predylics Dual-Lane Transactional Runtime](docs/assets/dual-workflow-flow.svg)

<details>
<summary><strong>View full Mermaid system diagram &amp; repository tree</strong></summary>

<br/>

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

```text
.
├── AGENTS.md, TEST TECHINIQUE.md, bilan-P0{1,2}.pdf, ordonnance-P0{1,2}.pdf
├── Dockerfile, .dockerignore, compose.yaml, pyproject.toml, alembic.ini, .env.example
├── .github/workflows/
│   ├── ci.yml                 # Automated PR & main verification (offline + PG 17 + Terraform + Docker)
│   └── deploy.yml             # Manual approval-gated GCP deployment via Workload Identity Federation
├── infra/
│   └── versions.tf, variables.tf, main.tf, outputs.tf, README.md, .gitignore
├── migrations/
│   ├── env.py
│   └── versions/              # 0001_initial_persistence .. 0005_doctor_contact_number
├── src/
│   ├── main.py                # FastAPI app factory
│   └── predylics/
│       ├── config.py, logging.py, worker.py
│       ├── api/               # status.py, webhook.py, medical.py, doctor_session.py, doctor_console.py, console/, errors.py
│       ├── whatsapp/          # events.py, client.py, audio.py, status.py, smoke.py
│       ├── messaging/         # models.py, envelopes.py, ingress.py, processing.py, dispatch.py
│       ├── orders/            # models.py, language.py, interpretation.py, service.py, persistence.py, handler.py, seed.py
│       ├── prescriptions/     # models.py, identity.py, auth.py, service.py, persistence.py, handler.py, dispatch.py, manage.py, seed.py
│       ├── storage/           # pdf.py, store.py, gcs.py
│       ├── ai/                # provider.py, config.py, chat.py, nvidia.py, tokenrouter.py, speech.py, check.py
│       ├── audit/             # models.py
│       └── db/                # base.py, record.py, session.py, health.py
├── tests/
│   └── orders/, prescriptions/, whatsapp/, ai/, integration/
└── docs/
    ├── assets/                # Animated SVG diagrams for README
    ├── architecture.md, requirements-analysis.md, data-mapping.md, implementation-plan.md
    ├── DEMO_GUIDE.md, REQUIREMENTS_TRACEABILITY.md, SUBMISSION_SUMMARY.md
    └── PRODUCTION_READINESS.md, DEPLOYMENT_GUIDE.md, SECURITY_REVIEW.md, CI_CD.md
```

</details>

### Technology Stack

- **Runtime:** Python 3.12, FastAPI, Uvicorn, Pydantic v2 (`pydantic-settings`), `httpx`
- **Persistence:** PostgreSQL 17, SQLAlchemy 2.0 (async + `asyncpg`), Alembic (`0001`–`0005`), immutability triggers
- **Security & Crypto:** `cryptography` (Fernet transient payload encryption), constant-time HMAC-SHA256 webhooks, SHA-256 tokens & document digests
- **PDF & Audio:** `pypdf` (deterministic structure validation & clinical ID extraction), optional `faster-whisper` + FFmpeg (orders speech only)
- **Quality & Cloud:** Ruff, pytest, pytest-asyncio, multi-stage Docker, Terraform (`hashicorp/google ~> 6.0`), GitHub Actions

![Divider](docs/assets/pulse-divider.svg)

## Exercise 1 — PIOLET Ordering

Initial seeded catalogue (`python -m predylics.orders.seed`):

| SKU | Product | Coverage / Panel | Unit Price | Initial Stock |
| :---: | --- | :---: | :---: | :---: |
| `STD` | Standard | 3 m² | €9.20 | 40 |
| `HYD` | Hydrofuge grand format | 3 m² | €14.80 | 12 |
| `MINI` | Hydrofuge compacte | 1.5 m² | €8.90 | 20 |

Verified reference scenarios ([test_piolet.py](tests/integration/test_piolet.py), [test_whatsapp_cloud.py](tests/integration/test_whatsapp_cloud.py)):

| User Request | Deterministic Calculation | Result |
| --- | --- | --- |
| `"Il me faut sept mètres carrés de plaques standard"` | `ceil(7 / 3) = 3` panels × `€9.20` | **Devis 1 · €27.60** (`27,60 €`) — no stock reserved |
| `"5 m² HYD"` | `ceil(5 / 3) = 2` panels × `€14.80` | **€29.60** (`29,60 €`) — no stock reserved |
| `"Non, finalement cinq plaques hydrofuges grand format"` | `5` panels × `€14.80` | **Devis 2 · €74.00** (`74,00 €`) — Devis 1 immediately `superseded` |
| `"Je valide le devis 2"` | Active version match under PG row lock | `"Votre commande est confirmée !"` (`HYD: 12 -> 7`) |
| `"Oui"` / stale `"Je valide le devis 1"` / negation | Rejected by strict whole-message grammar | **0 stock reserved** |

> **Voice & AI safety:** Audio is fetched via Graph API (`WhatsAppAudioTranscriber`), validated (`Ogg/Opus`, `MP3`, `MP4/M4A`, `AAC`, `AMR`), decoded via FFmpeg to 16 kHz mono WAV, transcribed with local `faster-whisper` preserving `source`/`confidence`, and optionally passed as a minimal sanitized fragment to NVIDIA or TokenRouter. Pricing, panel math, and stock locking stay 100% deterministic.

## Exercise 2 — Medical Document Vault

Zero-AI workflow managed without editing Python, SQL, or environment variables:

1. **Bootstrap a doctor:** `python -m predylics.prescriptions.manage create-doctor --username dr.alice --display-name "Dr Alice"`
2. **Use the built-in FastAPI console at `http://127.0.0.1:8000/doctor`** (*Predylics — Espace Médecin*, zero Node.js/React, `HttpOnly; SameSite=Strict` encrypted session cookie + CSRF header, never stores credentials in `localStorage`) — or call `/api/medical/*` directly (`Authorization: Bearer <token>`):
   - **Patients** (`POST /api/medical/patients`, `PUT /api/medical/patients/{id}/whatsapp`, `POST .../registration/revoke`) — manages patient clinical ID (`patient_key`) and patient E.164 WhatsApp number separately.
   - **Ordonnances** (`POST /api/medical/patients/{id}/prescriptions`, `GET /api/medical/prescriptions`) — validates `%PDF`, `%%EOF`, page/size limits, non-encryption, active JS blocking, path traversal, SHA-256, and clinical patient ID; stores privately under opaque UUID key; starts **`pending`**.
   - **Autorisations** (`POST /api/medical/authorizations/{id}/authorize` & `/revoke`) — explicit doctor approval, immediate revocation (blocking even queued deliveries), and version replacement.
   - **Configuration** (`PUT /api/medical/config/contact-number` & `PUT /api/medical/config/business-number`) — strictly separates the **doctor's contact number (E.164)**, the **Meta WhatsApp Business Phone Number ID**, and **patient WhatsApp numbers**; never exposes provider access tokens.
   - **Historique & traçabilité** (`GET /api/medical/deliveries`, `POST /api/medical/deliveries/{id}/reconcile`, `GET /api/medical/audit`) — delivery states, duplicate suppression, immutable audit trail, and manual `UNKNOWN` reconciliation.
3. **Supplied synthetic fixtures:** Verified `bilan-P01.pdf` -> `ordonnance-P01.pdf` and `bilan-P02.pdf` -> `ordonnance-P02.pdf`; cross-patient swaps (`P01` <-> `P02`), unregistered senders, pending/revoked/superseded grants, duplicate webhooks, and tampered storage bytes produce **zero deliveries**.

![Divider](docs/assets/pulse-divider.svg)

## Quickstart (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }

# Generate Fernet key for MESSAGE_ENCRYPTION_KEY in .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

<details>
<summary><strong>Environment variables, PostgreSQL 17, Docker &amp; worker commands</strong></summary>

<br/>

#### Environment Variables (placeholders in [.env.example](.env.example); never commit `.env`)

| Group | Variables |
| --- | --- |
| Database | `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` |
| WhatsApp Webhooks & Cloud API | `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_API_VERSION`, `WHATSAPP_WEBHOOK_BASE_URL`, `MESSAGE_ENCRYPTION_KEY` |
| Optional Split Numbers | `ORDERS_PHONE_ID`, `MEDICAL_PHONE_ID` (overrides single `WHATSAPP_PHONE_NUMBER_ID`) |
| Medical Storage & Doctor Auth | `MEDICAL_STORAGE_BACKEND` (`local`/`gcs`), `MEDICAL_STORAGE_DIR`, `MEDICAL_PDF_MAX_BYTES`, `MEDICAL_PDF_MAX_PAGES`, `DOCTOR_BOOTSTRAP_TOKEN` |
| Optional Order-Only AI | `NVIDIA_API_KEY`, `NVIDIA_BASE_URL`, `MODEL_NVIDIA`, `TOKENROUTER_API_KEY`, `TOKENROUTER_MODEL` |
| Opt-In Live Smoke Test | `WHATSAPP_LIVE_TESTS` (default `false`), `WHATSAPP_TEST_RECIPIENT` |

#### Host PostgreSQL 17 Startup

```powershell
alembic upgrade head
alembic check
python -m predylics.orders.seed
uvicorn main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

#### Hardened Multi-Stage Docker Build & Compose

```powershell
# Verified locally: builds Python 3.12 non-root image (UID 10001)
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

#### Worker Modes, Speech & Opt-In Live Smoke Test

```powershell
# Default offline simulator (zero external network calls)
python -m predylics.worker --once

# Opt-in live WhatsApp Cloud API + local French speech + optional order-only AI
python -m predylics.worker --transport whatsapp --speech-model speech-models/fr --llm-provider nvidia

# Offline provider & smoke dry-run checks (no secrets printed, no network requests)
python -m predylics.ai.check --provider nvidia
python -m predylics.whatsapp.smoke

# Opt-in live synthetic text smoke test (never runs automatically; no PDFs/orders)
$env:WHATSAPP_LIVE_TESTS = "true"
try { python -m predylics.whatsapp.smoke --send } finally { Remove-Item Env:WHATSAPP_LIVE_TESTS }
```

</details>

### Automated Test & Quality Commands

```powershell
# Database-independent unit tests (opt-in live smoke test skips automatically)
pytest -q --ignore=tests/integration

# Full suite with a disposable PostgreSQL 17 database
$env:PREDYLICS_TEST_URL = "postgresql+asyncpg://predylics:<password>@127.0.0.1:5432/predylics_test"
try { pytest -q } finally { Remove-Item Env:PREDYLICS_TEST_URL }

# Lint, formatting, and dependency integrity
ruff check .
ruff format --check .
pip check
```

![Divider](docs/assets/pulse-divider.svg)

## Verification Status & Honest Classification

| Category | Verified Evidence / Honest Scope |
| --- | --- |
| **Implemented & Tested (Offline + PG 17)** | `pytest -q` on disposable PostgreSQL 17: **235 passed, 1 skipped** (190 unit + 45 PG integration; 1 opt-in live smoke skipped). `ruff check .`, `ruff format --check .`, `pip check`, `alembic upgrade head` / `check` / `downgrade 0003` / re-upgrade (`0001`–`0005`), `docker compose config --quiet`, `docker build` (UID `10001`, includes `google-cloud-storage`, zero `.pdf`/`.env`), and `terraform -chdir=infra fmt -check -recursive` / `init -backend=false` / `validate`: all **PASS**. |
| **Local French Speech-to-Text (`faster-whisper`)** | Installed `faster-whisper==1.2.1` (`pip install -e ".[dev,speech]"`) with local `Systran/faster-whisper-base` (int8 CPU) in gitignored `speech-models/fr/`. Verified end-to-end `WhatsAppAudioTranscriber` -> Ogg/Opus -> FFmpeg 16 kHz WAV -> `LocalSpeech.from_model` -> `interpret()` -> deterministic PIOLET calculation (`"Il me faut 7 mètres carrés de plaques standard."` -> `STD`, `3 panels`, `27,60 €`). |
| **Live Meta WhatsApp Sandbox Rehearsal** *(redacted, synthetic fixtures only)* | Live HTTPS webhook challenge (`GET /webhooks/whatsapp` -> `200 OK`) & `messages` subscription via Meta Cloud API + Cloudflare Tunnel. **Exercise 1 (PIOLET):** `7 m² STD` -> **Devis 1** (`3 pièces STD`, `27,60 €`) -> `5 pièces HYD` -> invalidated Devis 1, rejected stale `Je valide le devis 1`, issued **Devis 2** (`74,00 €`) -> `Je valide le devis 2` -> `"Votre commande est confirmée !"` (`HYD: 12 -> 7`, all 7 replies confirmed `delivered` via 21 Meta status webhooks). **Exercise 2 (Medical P01/P02):** Registered synthetic `P01` and authorized `ordonnance-P01.pdf` via `/api/medical/*`; `bilan-P02.pdf` rejected (`patient_identifier_mismatch`, 0 deliveries); `bilan-P01.pdf` dispatched `prescription.pdf` (`ordonnance-P01.pdf`) in the same thread (`Delivery.status=SENT`, `Outbox.state=delivered`). |
| **Implemented, Not Live-Verified** | Live NVIDIA / TokenRouter HTTP inference, live handset voice notes over Meta Cloud API transport (local `faster-whisper` Ogg/Opus voice-to-quote pipeline verified offline), and live GCP bucket writes for `GoogleCloudStorageClient` (`src/predylics/storage/gcs.py` implemented via optional `pip install -e ".[gcs]"` extra and unit-tested with mocked GCS SDK). |
| **Documented / Proposed** | Cloud Run worker provisioning, Cloud SQL PostgreSQL 17 deployment, Cloud Run migration job, Cloud Monitoring/Alerting setup, Secret Manager initial version bootstrap, `terraform apply`, and manual `deploy.yml` execution. |
| **Not Implemented** | Formal healthcare regulatory compliance (HDS / GDPR DPIA / HIPAA BAA), OIDC/MFA doctor identity federation, multi-region HA. |
| **GitHub-Hosted CI Note** | All CI checks passed locally. GitHub Actions run `50868965118` on `main` triggered cleanly but did not start jobs due to a GitHub account billing/spending-limit restriction on private repositories. |

<details>
<summary><strong>View Redacted Live WhatsApp Sandbox Proof Screenshots (Exercise 1 &amp; Exercise 2)</strong></summary>

<br/>

| Exercise 1 — PIOLET Ordering | Exercise 2 — Medical PDF Vault (Synthetic P01/P02) |
| --- | --- |
| ![PIOLET WhatsApp Demo](docs/assets/demo-piolet-whatsapp.png) | ![Medical WhatsApp Demo](docs/assets/demo-medical-whatsapp.png) |

</details>

![Divider](docs/assets/pulse-divider.svg)

## Documentation Hub

| Document | Focus |
| --- | --- |
| [Final Acceptance Audit](docs/FINAL_ACCEPTANCE_AUDIT.md) | Independent evidence-based acceptance report and full requirements traceability matrix |
| [Submission Summary](docs/SUBMISSION_SUMMARY.md) | Concise executive & technical overview for evaluation |
| [Requirements Traceability](docs/REQUIREMENTS_TRACEABILITY.md) | Requirement-by-requirement mapping from [TEST TECHINIQUE.md](TEST%20TECHINIQUE.md) to code & tests |
| [Demo Guide](docs/DEMO_GUIDE.md) | Reproducible local demonstrations for PIOLET, medical vault, duplicates, `UNKNOWN`, and webhook security |
| [Architecture](docs/architecture.md) | System boundaries, state machines, and concurrency invariants |
| [Security Review](docs/SECURITY_REVIEW.md) | Threat model, cryptographic controls, zero-AI isolation, and remaining risks |
| [Production Readiness](docs/PRODUCTION_READINESS.md) | Maturity matrix, observability alerts, and incident runbooks |
| [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) & [Terraform](infra/README.md) | GCP Cloud Run, private GCS, Secret Manager, and local deployment |
| [CI/CD Guide](docs/CI_CD.md) | GitHub Actions `ci.yml` & manual WIF `deploy.yml` pipelines |
| [Fixture Mapping](docs/data-mapping.md) & [Implementation Plan](docs/implementation-plan.md) | Synthetic P01/P02 fixture associations and phased roadmap |
