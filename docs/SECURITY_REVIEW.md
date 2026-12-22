# Security Review & Threat Summary

**Project:** Predylics — Agentic WhatsApp Platform

> **Disclaimer:** This is an engineering security review of the codebase and infrastructure templates. It does **not** constitute a third-party security audit, penetration test, or healthcare regulatory compliance certification (e.g., HDS, GDPR DPIA, HIPAA).

## 1. Security Controls Implemented

| Control Area | Implementation | Verification |
| --- | --- | --- |
| **Webhook authentication** | Constant-time HMAC-SHA256 (`X-Hub-Signature-256`) over raw request bytes (`src/predylics/api/webhook.py`); constant-time `hub.verify_token` challenge check; 1 MiB body limit (`413`). | Unit & integration tests (`test_webhook.py`, `test_pipeline.py`). |
| **Sender identity isolation** | WhatsApp identity resolved solely from verified `from` digits hashed via HMAC-SHA256 (`sender_key`) + normalized E.164 (`registrations`). `contacts[].profile.name` and PDF text never establish sender identity. | Unit & PostgreSQL integration tests (`test_medical_workflow.py`, `test_whatsapp_cloud.py`). |
| **Zero-AI medical boundary** | `predylics.prescriptions.*`, `predylics.storage.*`, `predylics.api.medical`, `predylics.api.doctor_session`, and `predylics.api.doctor_console` have zero imports of `predylics.ai`, NVIDIA, TokenRouter, or speech modules; `build_handlers` never passes LLM/speech providers to `prescriptions`. | AST import check & runtime spy tests (`test_isolation.py`, `test_medical_workflow.py`, `test_whatsapp_cloud.py`). |
| **Doctor authentication, `/doctor` sessions & CSRF** | `/api/medical/*` accepts SHA-256 hashed Bearer tokens OR encrypted `HttpOnly; SameSite=Strict` session cookies (`/api/medical/session/{login,me,logout}`) validated on every request against unrevoked `doctors` rows (`token_fingerprint` + `revoked_at IS NULL`). Cookie-authenticated mutations require constant-time `X-CSRF-Token` + same-origin verification (`403 csrf_validation_failed`). `/doctor` enforces strict CSP (`script-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'`), `Cache-Control: no-store`, zero `localStorage`, and never exposes provider access tokens or public PDF links. | Unit & PostgreSQL integration tests (`test_doctor_console.py`, `test_doctor_console_flow.py`). |
| **PDF & upload hardening** | Validates `%PDF-1.x`/`2.x` magic bytes, `%%EOF`, max size, max pages, non-encryption, blocks `/JavaScript`, `/JS`, `/OpenAction`, `/Launch`, `/AA`, `/EmbeddedFile`, `/RichMedia`, `/XFA`, rejects path traversal filenames, computes SHA-256. | Unit & integration tests (`test_pdf_and_storage.py`). |
| **Private medical storage** | `LocalPrivateStorage` uses opaque UUID keys (`O_EXCL` atomic create, path-containment verification, symlink rejection, SHA-256 read verification). `infra/main.tf` enforces GCS `uniform_bucket_level_access = true` and `public_access_prevention = "enforced"`. | Unit & integration tests + Terraform validate. |
| **SSRF & token leakage defense** | `WhatsAppCloudClient` enforces `https://`, disables HTTP redirects (`follow_redirects=False`), and restricts media downloads to `lookaside.fbsbx.com` / `graph.facebook.com` before attaching the Bearer header. | Unit tests (`test_cloud_client.py`). |
| **Database immutability & idempotency** | PostgreSQL triggers prevent editing audit rows, prescriptions, reports, quote terms, and revoked grants/registrations. Unique constraints prevent duplicate message ingestion, double stock reservation, and duplicate prescription dispatch. | PostgreSQL 17 integration tests (`test_prescriptions.py`, `test_orders.py`, `test_medical_workflow.py`). |
| **No blind retries on uncertainty** | Ambiguous provider timeouts / 5xx transition `Outbox` and `Delivery` to `UNKNOWN` with no automatic retry; doctors reconcile manually. | Unit & PostgreSQL integration tests. |
| **Container hardening** | Multi-stage `python:3.12-slim` Dockerfile, non-root UID `10001`, no dev/speech deps, `.dockerignore` default-deny excluding `.env`, `.git`, tests, and all `*.pdf` files. | Verified via `docker build` + container inspection. |
| **GCP IAM least privilege** | Dedicated `google_service_account.runtime` explicitly bound to Cloud Run; per-secret `secretAccessor` and single-bucket `storage.objectUser` only; no project Editor/Owner roles; WIF in `deploy.yml` (no JSON keys). | Verified via `terraform validate` and HCL review. |
| **Sensitive data & logging hygiene** | JSON logs emit event names and error types only; `SecretStr` masks secrets; `hide_parameters=True` on SQLAlchemy engines; `audit_events` stores internal UUIDs and reason codes only (never PDF text, phone numbers, or tokens). | Verified in unit and API tests. |

## 2. Git Repository Exclusions & Fixtures

- `.gitignore` excludes `.env`, `.env.*` (except `.env.example`), `.venv/`, caches, `storage/`, `data/`, local databases, audio files, logs, private keys, GCP credential JSONs, and Terraform state/tfvars.
- The four supplied root PDFs (`bilan-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P01.pdf`, `ordonnance-P02.pdf`) were independently inspected and confirmed to be synthetic fictional documents containing zero real patient data (`SIMULATION • SANS VALEUR MÉDICALE`). They are preserved at root per `AGENTS.md` for automated tests and strictly excluded from Docker production images via `.dockerignore`.

## 3. Remaining Risks & Pre-Production Requirements

1. **Real patient data:** Do not process real clinical documents or PHI without formal legal review (WhatsApp Business Policy, GDPR/HDS/HIPAA), signed BAAs/DPAs, patient consent workflows, and retention/deletion automation.
2. **Doctor identity management:** Replace bearer-token auth with OIDC/MFA (e.g., Identity Platform / Keycloak) and short-lived JWTs with token rotation before production use.
3. **GCS live bucket & CMEK:** Enable Cloud KMS CMEK and run live integration verification of `GoogleCloudStorageClient` (`pip install -e ".[gcs]"`) against the Terraform-provisioned private GCS bucket before production rollout.
4. **Dependency vulnerability scanning:** Run `pip-audit` / Dependabot continuously on the GitHub repository and pin transitive hashes via a lockfile for production builds.
5. **Network perimeter:** Place Cloud Armor / WAF and rate limiting in front of Cloud Run if exposing `/webhooks/whatsapp` directly to the internet, and restrict `/api/medical/*` to private VPN / IAP ingress.
