# Deterministic Local Demonstration Guide

**Project:** Predylics — Agentic WhatsApp Platform

All commands below use verified test suites, real PostgreSQL 17 transactions, signed WhatsApp webhooks, and mocked/recording external providers. No real WhatsApp messages or external AI requests are sent.

## Prerequisites (Windows PowerShell)

1. Activate the virtual environment with dev dependencies installed:

```powershell
.\.venv\Scripts\Activate.ps1
```

2. Point `PREDYLICS_TEST_URL` to a disposable PostgreSQL 17 database (each test creates, migrates, and drops an isolated schema automatically):

```powershell
$env:PREDYLICS_TEST_URL = "postgresql+asyncpg://predylics:<password>@127.0.0.1:5432/predylics_test"
```

---

## Demonstration A — PIOLET Ordering (7 m² STD = 3 panels = €27.60 & Atomic Confirmation)

Exercises the complete signed webhook -> inbox -> worker -> deterministic pricing -> outbox -> mocked Graph API flow, including:
- Requesting **7 m² STD** -> `3 panels`, **€27.60** (`27,60 €`) with zero stock reserved prior to confirmation.
- Requesting **5 m² HYD** via voice + LLM extraction -> `2 panels`, **€29.60** (`29,60 €`), invalidating Quote 1.
- Confirming `"Je valide le devis 2"` -> atomic stock decrement (`HYD: 12 -> 10`, `STD` unchanged at `40`), `"Votre commande est confirmée !"`, and delivery status progression (`accepted -> sent -> delivered -> read`).

```powershell
pytest -v tests/integration/test_whatsapp_cloud.py -k "test_piolet_cloud_text_voice_llm_scenarios_and_status_webhooks"
```

To also verify the original brief's exact **5 HYD panels = €74.00** replacement journey (`HYD: 12 -> 7`, `STD: 40`):

```powershell
pytest -v tests/integration/test_piolet.py -k "test_reference_journey_and_duplicate_confirmations"
```

---

## Demonstration B — Quote Invalidation & Cancellation

Verifies that:
- Changing product or quantity immediately marks the previous quote `superseded`.
- Stale confirmations (`"Je valide le devis 1"`), bare `"Oui"`, negations, and wrong threads never reserve stock.
- Queued superseded quotes are discarded before dispatch.
- `"Annuler"` closes the open offer without reserving inventory.

```powershell
pytest -v tests/integration/test_piolet.py -k "test_clarifications_and_cancellation or test_superseded_queued_quote_is_never_sent"
```

---

## Demonstration C — Medical Document Automation (Synthetic P01 & P02 Fixtures)

Verifies the complete zero-AI medical workflow using the four supplied synthetic fixtures (`bilan-P01.pdf`, `ordonnance-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P02.pdf`):
- Registering synthetic patients `P01` and `P02` with normalized E.164 WhatsApp numbers.
- Uploading prescriptions (starting `pending`, never auto-authorized) and explicitly authorizing them as an authenticated doctor.
- Processing `bilan-P01.pdf` -> delivers `ordonnance-P01.pdf` only to `P01`.
- Cross-patient attempts (`P01` sending `bilan-P02.pdf`, `P02` sending `bilan-P01.pdf`, unregistered sender) -> rejected with zero deliveries.
- Revoking authorization after a delivery is queued -> pre-dispatch revalidation blocks sending (`FAILED` / `authorization_revoked`).

```powershell
pytest -v tests/integration/test_medical_workflow.py -k "test_fixture_pairs_p01_and_p02_end_to_end_and_cross_patient_rejection or test_authorization_states_pending_revoked_superseded_and_revoked_after_queue or test_doctor_management_api_lifecycle_duplicate_pdf_and_privacy"
```

Optional local database seeding for manual API inspection against a disposable database (after `alembic upgrade head`):

```powershell
# Create a doctor account and print its one-time bearer token
python -m predylics.prescriptions.manage create-doctor --username dr.demo --display-name "Dr Demo"

# Seed synthetic P01/P02 fixtures (omit --authorize to leave prescriptions pending)
python -m predylics.prescriptions.seed --fixtures-dir . --authorize
```

---

## Demonstration D — Duplicate Suppression & Uncertain (`UNKNOWN`) Delivery Handling

Verifies that:
- Concurrent duplicate processing of identical reports yields exactly one `ReportReceipt` and one `Delivery`.
- `429` rate-limit / `NotSent` pre-send failures retry with backoff up to `worker_max_attempts` before marking `FAILED`.
- Ambiguous `TimeoutError` / `ReadTimeout` transitions `Delivery.status` to `UNKNOWN` (`Outbox.state = 'unknown'`) with **zero blind retries**, and resolves cleanly via explicit doctor manual reconciliation.

```powershell
pytest -v tests/integration/test_medical_workflow.py -k "test_concurrent_duplicate_report_processing_delivers_once or test_provider_failure_retry_and_ambiguous_timeout_unknown_with_reconciliation"
pytest -v tests/integration/test_whatsapp_cloud.py -k "test_cloud_rate_limit_retry_and_timeout_unknown_no_blind_retry"
```

---

## Demonstration E — Webhook Security & Replay Protection

Verifies:
- `GET /webhooks/whatsapp` challenge verification (200 on matching token, 403 on wrong token).
- `POST /webhooks/whatsapp` constant-time HMAC-SHA256 verification (200 on valid signature, 403 on missing/tampered signature, 400 on malformed JSON, 413 on oversized body).
- Duplicate provider message IDs deduplicated idempotently in PostgreSQL `inbox`.

```powershell
pytest -v tests/test_webhook.py
pytest -v tests/integration/test_pipeline.py -k "test_signed_batch_to_recording_transport"
```

---

## Offline Validation Summary (No Database Required)

To run all database-independent unit tests (webhook signatures, E.164 normalization, PDF fixture SHA-256 verification, private storage integrity, WhatsApp Graph API error classification, and zero-AI medical isolation):

```powershell
pytest -q --ignore=tests/integration
```

Remember to clear `PREDYLICS_TEST_URL` when finished:

```powershell
Remove-Item Env:PREDYLICS_TEST_URL -ErrorAction SilentlyContinue
```

---

## Verified Live Meta WhatsApp Sandbox Evidence (Redacted)

Captured from an end-to-end local rehearsal over Meta WhatsApp Cloud API sandbox (`+1 (555) 201-6486`) using Cloudflare Tunnel, PostgreSQL 17, and synthetic fixtures only (`SIMULATION • SANS VALEUR MÉDICALE`). Personal phone numbers, contacts, and tokens are excluded.

### Exercise 1 — PIOLET Ordering (`7 m² STD` -> `5 HYD` Replacement -> Explicit Confirmation)

![Live Meta WhatsApp Sandbox — PIOLET Ordering](assets/demo-piolet-whatsapp.png)

### Exercise 2 — Medical PDF Automation (`bilan-P01.pdf` -> `prescription.pdf`, `bilan-P02.pdf` Blocked)

![Live Meta WhatsApp Sandbox — Medical PDF Automation](assets/demo-medical-whatsapp.png)
