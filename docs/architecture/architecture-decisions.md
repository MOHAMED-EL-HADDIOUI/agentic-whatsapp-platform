# Predylics — Architecture Decision Records (ADRs)

## ADR-001: Modular Monolith with Separate Worker Process (Over Microservices)
- **Status:** Accepted
- **Context:** Predylics serves two distinct WhatsApp domains (PIOLET commerce and medical document automation) with shared Meta webhook ingress, encryption, audit trail, and PostgreSQL persistence, at pilot/unknown production scale.
- **Decision:** Keep a single Python 3.12 modular monolith (`src/predylics/`) split into explicit domain packages (`orders`, `prescriptions`, `messaging`, `storage`, `ai`, `whatsapp`, `api`, `db`) with two runtime entry points (`uvicorn main:create_app` for HTTP ingress + `/doctor`, `python -m predylics.worker` for async execution). Enforce package boundaries via automated AST tests (`tests/test_architecture.py`).
- **Consequences:** Enables single-database ACID transactions (inbox completion + domain write + outbox intent + audit event), simple CI/Docker packaging, and zero distributed-transaction overhead. Revisit service extraction only if PIOLET and Medical require independent compliance accreditation scopes (e.g., dedicated HDS/HIPAA enclave) or independent autoscaling profiles.

## ADR-002: PostgreSQL 17 as Primary Store & Transactional Queue
- **Status:** Accepted
- **Context:** Both workflows require strict referential integrity, unique constraints, atomic stock decrements, version fencing, and audit immutability.
- **Decision:** Standardize on PostgreSQL 17 with SQLAlchemy 2 async (`asyncpg`), Alembic migrations (`0001`–`0005`), partial unique indexes (`uq_open_quote`, `uq_active_sender`, `uq_active_patient_grant`), row locks (`FOR UPDATE SKIP LOCKED`), advisory xact locks (`pg_advisory_xact_lock`), and PL/pgSQL immutability triggers (`reject_snapshot_change`, `guard_authorization_transition`).
- **Consequences:** Eliminates dual-write inconsistencies between domain tables and an external broker; provides strong CP consistency. Revisit adding a dedicated message broker (e.g., Cloud Pub/Sub or RabbitMQ) only if sustained queue throughput exceeds ~500 msgs/s or DB polling CPU exceeds 15%.

## ADR-003: Zero-AI Deterministic Medical Document Workflow
- **Status:** Accepted
- **Context:** Misrouting a medical prescription to the wrong WhatsApp patient is a critical patient-safety and privacy incident.
- **Decision:** Prohibit all LLMs, AI agents, embeddings, and speech models from the medical workflow. Identity resolves strictly from verified Meta sender IDs (`from` HMAC-keyed to `Registration.sender_key`), PDFs are validated structurally and matched deterministically via regex clinical IDs + SHA-256 digests, and dispatch requires an explicit persisted doctor `Authorization` revalidated across 7 invariants under DB lock. Enforced by transitive AST tests (`tests/test_architecture.py`) and runtime isolation tests.
- **Consequences:** Zero hallucination risk in recipient or prescription selection; deterministic auditability. Trade-off: non-standard scanned/handwritten lab PDFs without extractable clinical IDs are rejected fail-closed and require doctor review.

## ADR-004: Deterministic Commerce Rules Bounded Around Optional AI Extraction
- **Status:** Accepted
- **Context:** French construction managers may use informal phrasing, but pricing, panel rounding, quote invalidation, and inventory reservation must never hallucinate.
- **Decision:** Keep all arithmetic (`Decimal` ceiling rounding, integer-cent totals), quote versioning, explicit confirmation (`CONFIRM` regex), and inventory locking in deterministic Python + PostgreSQL. Restrict optional LLM adapters (`Nvidia`, `TokenRouter`) to resolving ambiguous product descriptions from reconstructed non-PII descriptor fragments, validated strictly by Pydantic + descriptor-category cross-checks + fail-fast `CircuitBreaker`.
- **Consequences:** Immune to prompt injection altering price, stock, or confirmation; system stays fully operational even when external LLM APIs are disabled or down.

## ADR-005: Transactional Inbox/Outbox with `UNKNOWN`-Safe Dispatch Semantics
- **Status:** Accepted
- **Context:** Meta webhooks retry on slow responses, and outbound Graph API sends can time out after Meta already accepted delivery.
- **Decision:** Persist inbound webhooks atomically to `inbox` before acknowledging HTTP `200`, process via lease-fenced workers, and write outbound intents to `outbox` (+ `deliveries` for medical). Retry only definite pre-send failures (`NotSent` / `WhatsAppPreSendError`) with jittered exponential backoff; transition ambiguous timeouts or expired dispatch leases to `UNKNOWN` (never auto-retried) with manual doctor reconciliation (`POST /api/medical/deliveries/{id}/reconcile`) and monotonic Meta delivery receipt reconciliation.
- **Consequences:** Prevents duplicate prescriptions and double order confirmations under network partitions; requires operational monitoring of `UNKNOWN` deliveries.

## ADR-006: Private Opaque-Key Document Storage (Local + Concrete GCS Adapter)
- **Status:** Accepted
- **Context:** Medical PDFs must never be publicly accessible, contain patient names in object paths, or allow silent overwrites.
- **Decision:** Store PDFs via `DocumentStorage` protocol backed by `LocalPrivateStorage` (dev, `0o600`, `O_CREAT | O_EXCL`) or `CloudObjectStorage` + `GoogleCloudStorageClient` (`src/predylics/storage/gcs.py`, packaged via `.[gcs]` in `Dockerfile`), using opaque UUID keys, atomic create-only (`if_generation_match=0`), `uniform_bucket_level_access`, `public_access_prevention = "enforced"`, fail-closed ADC initialization, and SHA-256 verification on every read.
- **Consequences:** Eliminates public URL leakage and path traversal; production multi-instance Cloud Run requires `MEDICAL_STORAGE_BACKEND=gcs` (local disk is dev-only).

## ADR-007: Zero-Dependency Server-Served `/doctor` Console + Encrypted `HttpOnly` Sessions
- **Status:** Accepted
- **Context:** Doctors need a practical management UI for patients, PDFs, authorizations, and WhatsApp configuration without editing source code, while keeping deployment minimal and secure.
- **Decision:** Serve a static vanilla HTML/CSS/JS console (`src/predylics/api/console/`) from FastAPI (`api/doctor_console.py`) with strict CSP (`script-src 'self'`, `frame-ancestors 'none'`), domain-separated Fernet `HttpOnly; SameSite=Strict` cookies verified live against unrevoked `Doctor` rows, and synchronizer `X-CSRF-Token` kept strictly in JS closure memory. Separate doctor contact E.164 (`medical_settings.doctor_contact_e164`), Meta Phone Number ID, and patient numbers.
- **Consequences:** Zero Node.js/React build pipeline or frontend supply-chain bloat; no `localStorage` credential exposure; stateless across Cloud Run instances sharing `MESSAGE_ENCRYPTION_KEY`.
