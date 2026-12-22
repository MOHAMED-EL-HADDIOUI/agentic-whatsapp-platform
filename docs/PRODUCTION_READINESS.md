# Production Readiness & Observability Guide

**Project:** Predylics — Agentic WhatsApp Platform

This document defines operational readiness, monitoring metrics, alerting thresholds, and honest maturity classifications. No production certification or healthcare regulatory compliance is claimed.

## 1. Component Readiness Matrix

| Component | Classification | Notes |
| --- | --- | --- |
| FastAPI API & `/doctor` console (`/health`, `/ready`, `/webhooks/whatsapp`, `/api/medical/*`, `/doctor`) | **IMPLEMENTED AND TESTED** | Verified via unit and PostgreSQL 17 integration tests (encrypted `HttpOnly` sessions, CSRF, CSP, zero `localStorage`). |
| PostgreSQL schema & Alembic migrations (`0001`–`0005`) | **IMPLEMENTED AND TESTED** | Verified `upgrade head`, `alembic check`, downgrade `0003`, re-upgrade. |
| Transactional inbox/outbox, leases, fencing, status reconciliation | **IMPLEMENTED AND TESTED** | Verified concurrent workers, expired leases, replay protection. |
| PIOLET deterministic quoting, replacement, cancellation, atomic stock | **IMPLEMENTED AND TESTED** | Verified `7 m² STD` (3 panels, €27.60), `5 m² HYD` (2 panels, €29.60), `5 HYD panels` (€74.00), concurrency. |
| Deterministic medical workflow (identity, PDF validation, private storage, doctor auth, revocation-before-dispatch, `UNKNOWN` reconciliation) | **IMPLEMENTED AND TESTED** | Verified offline with all 4 supplied synthetic fixtures and zero AI/LLM calls. |
| WhatsApp Cloud API client (`src/predylics/whatsapp/client.py`, `audio.py`, `smoke.py`) | **IMPLEMENTED & LIVE-REHEARSED (SANDBOX TEXT & PDF)** | Verified with mocked Graph API HTTP transports AND live Meta Cloud API sandbox rehearsal (text ordering, status webhooks, PDF download, and PDF prescription dispatch); local `faster-whisper` Ogg/Opus voice-to-quote pipeline verified offline. |
| Optional AI & speech adapters (`NVIDIA`, `TokenRouter`, local `faster-whisper`) | **IMPLEMENTED (SPEECH VERIFIED LOCALLY; LLM MOCKED)** | `faster-whisper==1.2.1` + `Systran/faster-whisper-base` verified end-to-end on real French Ogg/Opus audio; `NVIDIA` and `TokenRouter` verified via mocked HTTP and offline config checks. |
| Private GCS storage client (`CloudObjectStorage` + `GoogleCloudStorageClient`) | **IMPLEMENTED & UNIT-TESTED (NOT LIVE-VERIFIED)** | Concrete `google-cloud-storage` adapter (`src/predylics/storage/gcs.py`, optional `[gcs]` extra) enforces `if_generation_match=0`, generation pinning, SHA-256 verification, and zero public ACLs/URLs; wired into `build_storage()` and verified with mocked SDK tests (`test_gcs_storage.py`). Live GCP bucket run NOT RUN. |
| Hardened multi-stage Docker image | **IMPLEMENTED AND TESTED** | Verified local `docker build`, non-root UID `10001`, zero PDFs/secrets/dev packages in image. |
| GCP Terraform foundation (`infra/`) | **IMPLEMENTED AND VALIDATED (NOT APPLIED)** | HCL defines Cloud Run v2 API, dedicated runtime service account, private GCS bucket, and Secret Manager secret containers (without initial secret versions). Passed `terraform fmt -check`, `init -backend=false`, `validate`; `terraform apply` NOT RUN. |
| GitHub Actions CI/CD (`.github/workflows/ci.yml`, `deploy.yml`) | **IMPLEMENTED (REMOTE RUN BLOCKED BY ACCOUNT BILLING)** | All CI steps passed locally; GitHub-hosted run `50868965118` did not start due to GitHub account billing/spending-limit restriction on private repos. Manual `deploy.yml` NOT RUN. |
| Cloud Run worker deployment, Cloud SQL provisioning, KMS CMEK, SIEM/SOC | **DOCUMENTED / PROPOSED** | Out of scope for technical assessment. |
| Healthcare regulatory compliance (HDS / GDPR DPIA / HIPAA BAA) | **NOT IMPLEMENTED** | Requires legal/security assessment before any real patient use. |

## 2. Production Monitoring & Observability Requirements

Structured JSON logs are emitted by `predylics.logging` with `timestamp`, `level`, `logger`, `event`, and optional safe `error_type`. Logs **never** include access tokens, passwords, raw WhatsApp payloads, phone numbers, transcripts, or PDF contents.

| Area | Metric / Signal | Source | Recommended Alert |
| --- | --- | --- | --- |
| Application health | `GET /health` HTTP 200 | Cloud Run probes / uptime check | Alert on 3 consecutive non-200 responses. |
| Database connectivity | `GET /ready` HTTP 200 (`SELECT 1` bounded by `READINESS_TIMEOUT`) | Cloud Monitoring uptime check | Page immediately on HTTP 503. |
| Worker health | Worker heartbeat / `storage_failure` log event | Worker logs & container restarts | Alert if no polling cycle or repeated `storage_failure`. |
| Webhook processing latency | P95 latency on `POST /webhooks/whatsapp` | Cloud Run request metrics | Alert if P95 > 2 s (Meta retries slow webhooks). |
| Inbox backlog | Count & age of `inbox` rows in `state = 'pending'` | SQL monitoring query | Alert if oldest pending message > 60 s. |
| Outbox backlog | Count & age of `outbox` rows in `state = 'pending'` | SQL monitoring query | Alert if oldest pending outbox > 60 s. |
| WhatsApp delivery states | Breakdown of `outbox.state` + `status_receipts.status` (`accepted`, `sent`, `delivered`, `read`, `failed`, `unknown`) | Database / audit events | Alert on rising `failed` rate (> 5% in 15 min). |
| `UNKNOWN` delivery reconciliation | Count of `deliveries` where `status = 'UNKNOWN'` or `outbox.state = 'unknown'` | Database / `GET /api/medical/deliveries?status=UNKNOWN` | **Immediate operator alert**; never auto-retry. |
| Failed medical document processing | `audit_events` where `action IN ('report_validate', 'identity_match', 'dispatch_eligibility', 'medical_dispatch')` and `outcome IN ('rejected', 'blocked', 'failed')` | `audit_events` table | Alert on unexpected spike or any `digest_mismatch`. |
| Authentication failures | HTTP `401` / `403` on `/api/medical/*` and `/webhooks/whatsapp` | Reverse proxy / Cloud Run metrics | Alert on brute-force or signature-tampering spikes. |
| Authorization failures | `audit_events` with `reason_code IN ('authorization_revoked', 'authorization_superseded', 'patient_identifier_mismatch')` | `audit_events` table | Track per-day anomaly count for doctor review. |

## 3. Operational Runbooks

- **Reconciling an `UNKNOWN` medical delivery:** Inspect the provider dashboard / `status_receipts` for the correlation window, verify whether the patient received the PDF, then invoke `POST /api/medical/deliveries/{delivery_id}/reconcile` with `confirmed_sent` or `confirmed_not_sent` and an audit note.
- **Rotating the doctor's WhatsApp Business number:** Call `PUT /api/medical/config/business-number` as an authenticated doctor. Stale `registrations` are revoked atomically; patients must be re-bound on the new number before automatic dispatch resumes.
- **Emergency stop on a prescription:** Call `POST /api/medical/authorizations/{authorization_id}/revoke` with a reason. Even deliveries already queued in `PENDING` state will fail pre-dispatch revalidation and will not be sent.
