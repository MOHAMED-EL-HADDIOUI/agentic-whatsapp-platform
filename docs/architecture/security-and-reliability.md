# Predylics — Security & Reliability Architecture Review

> **Compliance Disclaimer:** This audit evaluates technical security controls implemented in the repository. It does **not** certify GDPR, HDS (Hébergeur de Données de Santé), or HIPAA compliance, which require formal legal, organizational, DPA/BAA, KMS/CMEK, and external audit assessments.

## 1. Threat Model & Trust Boundaries

| Boundary | Threat | Implemented Control | Code Anchor |
| --- | --- | --- | --- |
| **Meta Webhook → API** | Forged webhooks, replay attacks, oversized payloads | Constant-time `HMAC-SHA256` (`X-Hub-Signature-256`), single-header check, streaming `1 MiB` cap (`413`), DB unique `(business_id, provider_message_id)` deduplication, Fernet-sealed `Inbox.encrypted_payload`. | `api/webhook.py:43–56`, `messaging/ingress.py:67–77` |
| **Browser → `/doctor` & `/api/medical/*`** | XSS, CSRF, session theft, revoked-doctor reuse, token exposure | Strict CSP (`default-src 'self'`, `script-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'`), `X-Frame-Options: DENY`, `Cache-Control: no-store`, zero `innerHTML`/`localStorage`, domain-separated Fernet `HttpOnly; SameSite=Strict` cookie verified live against unrevoked `Doctor.revoked_at IS NULL`, constant-time `X-CSRF-Token` + `Origin`/`Referer` same-origin check. | `api/doctor_console.py:14–30`, `api/doctor_session.py:35–152`, `api/medical.py:262–342`, `console/app.js` |
| **Patient → Medical Vault** | Identity spoofing via PDF name/header, cross-patient prescription leakage, malicious PDFs, path traversal | Sender resolved strictly via HMAC-keyed verified Meta sender ID **before** media fetch; PDF `%PDF-1.x/2.x` + `%%EOF` + page/size cap + encrypted-PDF rejection + active-content blocklist (`/JavaScript`, `/JS`, `/OpenAction`, `/AA`, `/Launch`, `/EmbeddedFile`, `/XFA`); exact clinical ID match; private opaque UUID keys (`0o600`, `O_CREAT | O_EXCL` locally; `if_generation_match=0` + `uniform_bucket_level_access` + `public_access_prevention="enforced"` in GCS); SHA-256 verification on every read; zero public PDF routes. | `prescriptions/handler.py:118–160`, `storage/pdf.py:14–176`, `storage/store.py:78–232`, `storage/gcs.py:38–96` |
| **Worker → External Media/AI (SSRF)** | Server-side request forgery via Meta media URLs or misconfigured AI URLs | Media download hostname allowlist (`lookaside.fbsbx.com`, `graph.facebook.com`, HTTPS-only, `follow_redirects=False`); pinned HTTPS NVIDIA/TokenRouter endpoints with `trust_env=False`; `ffmpeg -protocol_whitelist pipe`. | `whatsapp/client.py:24,120,339–345`, `ai/chat.py:58–60`, `ai/nvidia.py:20–26`, `ai/speech.py:59–60` |
| **Container & Cloud Runtime** | Root breakout, secret leakage, over-privileged IAM | Multi-stage `Dockerfile`, non-root `UID 10001`, `.dockerignore` excludes `.env`, PDFs, tests; Cloud Run bound to dedicated `google_service_account.runtime` with `roles/logging.logWriter`, bucket-scoped `roles/storage.objectUser`, per-secret `roles/secretmanager.secretAccessor`; fail-closed GCS ADC (`StorageError("gcs_credentials_unavailable")`). | `Dockerfile:21–31`, `infra/main.tf:65–145`, `storage/gcs.py:49–52` |

## 2. Transaction Reliability, Lock Ordering & Deadlock Analysis

1. **PIOLET Reservation (`orders/persistence.py:18–55`):** Locks strictly in order `Conversation (FOR UPDATE)` → `Quote (FOR UPDATE)` → `Product (FOR KEY SHARE / FOR UPDATE read=True)` → conditional `UPDATE inventory SET available = available - qty WHERE sku = :sku AND available >= :qty`. Consistent lock hierarchy prevents cyclic deadlocks across concurrent customer confirmations.
2. **Webhook Batch Ingress (`messaging/ingress.py:57–64`):** Sorts advisory lock keys (`thread:...`, `receipt:...`) lexicographically before calling `pg_advisory_xact_lock`, preventing AB-BA deadlocks across overlapping Meta webhook batches.
3. **Medical Processing & Dispatch (`prescriptions/handler.py` & `dispatch.py`):** Locks `Registration` → advisory `medical-report:{sha256}` → `Report` → `Authorization`. Pre-dispatch revalidation (`_revalidate_for_dispatch`) re-locks `Registration` and `Authorization` immediately before transitioning to `PROCESSING`, guaranteeing a grant revoked *after* queueing is blocked (`authorization_revoked`) and never sent.
4. **Immutability Triggers (`migrations/versions/0001` & `0004`):** `reject_snapshot_change()` blocks `UPDATE`/`DELETE` on `audit_events`, `UPDATE` on `prescriptions`/`reports`, and mutation of locked quote/registration columns; `guard_authorization_transition()` prevents un-revoking or downgrading an authorized grant back to `pending`.

## 3. Messaging Semantics & Failure Recovery

- **At-Most-Once Side-Effect Goal:** Achieved via DB uniqueness (`inbox`, `outbox`, `report_receipts`, `deliveries`) + lease fencing (`lease_token`, `attempts` check on completion) + strict split between definite pre-send errors (`NotSent` -> jittered backoff retry up to `worker_max_attempts=3`) and uncertain post-send failures (`TimeoutError` / `HTTP 5xx` / expired `dispatch_until` -> `UNKNOWN`, zero blind retry).
- **Recovery Paths:**
  - *Stale worker crash during inbox processing:* `lease_until <= now()` allows another worker to reclaim and retry up to `worker_max_attempts`, then marks `failed` + audit `exhausted`.
  - *Stale worker crash during outbound send:* `dispatch_until <= now()` transitions outbox & delivery to `UNKNOWN` (never auto-retried); resolved automatically if a Meta `delivered`/`read` webhook arrives later (`reconcile()`), or manually by an authenticated doctor via `/doctor` (*Historique & traçabilité* → *Réconcilier*).

## 4. Operational Monitoring & Required Production Alerts

| Signal | Current Source | Recommended Production Alert |
| --- | --- | --- |
| **Liveness / Readiness** | `GET /health`, `GET /ready` | Alert on 2 consecutive `/ready` `503` failures (DB unreachable). |
| **Uncertain Medical Sends** | `deliveries.status = 'UNKNOWN'` | Page/notify clinical operations immediately when `count > 0` for > 5 minutes. |
| **Queue Backlog & DLQ** | `inbox.state IN ('pending','failed')`, `outbox.state IN ('pending','failed')` | Alert on `failed` count increase or oldest `pending` age > 60 s. |
| **Security & Auth Anomalies** | `audit_events` (`rejected`, `blocked`), HTTP `401`/`403` JSON logs | Alert on spike in webhook `403` invalid signatures or `/api/medical/session/login` `401` bursts. |
| **External Provider Health** | `order_extraction_unavailable`, `whatsapp_audio_unavailable`, `storage_failure` JSON logs | Alert on repeated circuit-open events or GCS storage failures. |
