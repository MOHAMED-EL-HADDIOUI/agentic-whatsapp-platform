# Predylics — Architecture Design Brief

- **System:** Predylics — Agentic WhatsApp Platform (`predylics-backend` v0.1.0)
- **Repository:** `https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform` (`main`, baseline HEAD `487d926ce3f6a387dcec35ec8c819068404d7b62`)
- **Audit Standards:** `System Design Compliance Protocol.md` + `Five-Layer Architecture Compliance Audit & Refactoring.md`

## 1. System Context & Actors

Predylics is a single-repository **modular monolith** built on Python 3.12, FastAPI, PostgreSQL 17, SQLAlchemy 2 (asyncpg), and Alembic (`0001`–`0005`) serving two strictly isolated WhatsApp business workflows over a shared transactional inbox/outbox spine:

| Actor | Interaction Channel | Trust Level | Authorized Actions |
| --- | --- | --- | --- |
| **PIOLET Construction Site Manager** | Meta WhatsApp Cloud API (text & audio) | Untrusted external input | Request material quotes (`STD`, `HYD`, `MINI`), revise/cancel open quotes, explicitly confirm active quote (`Je valide le devis <N>`). |
| **Medical Patient** | Meta WhatsApp Cloud API (PDF lab report) | Untrusted external input; identity resolved strictly via verified WhatsApp sender ID (`from`) | Submit laboratory result PDFs; receive only doctor-authorized prescription PDF for matching registered identity. |
| **Authenticated Doctor** | Built-in FastAPI `/doctor` web console + `/api/medical/*` | Authenticated via SHA-256 hashed bearer token or encrypted `HttpOnly` cookie + CSRF | Register/revoke patients, rotate E.164 WhatsApp numbers, upload/replace/authorize/revoke prescriptions, update doctor contact & Meta Phone Number ID, reconcile `UNKNOWN` deliveries, view audit logs. |
| **Platform Bootstrap Admin** | `X-Bootstrap-Token` (`POST /api/medical/doctors`) or `predylics.prescriptions.manage` CLI | High-privilege operator | Bootstrap initial doctor accounts. |
| **Meta WhatsApp Cloud API** | HTTPS webhooks (`HMAC-SHA256`) & Graph API v22.0 | External provider | Deliver inbound messages/status receipts; accept outbound text & PDF dispatches. |
| **Optional AI / Speech Providers** | NVIDIA API Catalog, TokenRouter (HTTP JSON); local `faster-whisper` + FFmpeg | Untrusted external model output (PIOLET lane ONLY) | Optional fallback extraction of product SKU from sanitized non-PII French order fragments; offline French voice transcription. Never connected to medical workflow. |

## 2. Business Capabilities & Trust Boundaries

1. **PIOLET Deterministic Commerce:** Single-thread WhatsApp ordering with exact `Decimal` ceiling panel math (`ceil(area / coverage)`), integer-cent pricing, versioned immutable quotes, automatic invalidation of prior open quotes, explicit confirmation boundary, and row-locked (`FOR UPDATE`) atomic PostgreSQL inventory reservation.
2. **Zero-AI Medical Document Vault:** Strictly deterministic PDF reception, verified WhatsApp sender-to-patient resolution before downloading media, `%PDF` / `%%EOF` / active-content / SHA-256 validation, private opaque-key storage (local filesystem or `GoogleCloudStorageClient`), doctor-managed authorization via `/doctor`, 7-point pre-dispatch revalidation under lock, duplicate suppression, and `UNKNOWN`-safe reconciliation.
3. **Trust Boundaries:**
   - **Boundary A (Public Internet → FastAPI Ingress):** HMAC-SHA256 signature verification + `1 MiB` streaming body cap on `/webhooks/whatsapp`; `HttpOnly; SameSite=Strict` Fernet cookies + `X-CSRF-Token` + same-origin check on `/api/medical/*`; zero public PDF routes.
   - **Boundary B (PIOLET AI Lane ↔ Zero-AI Medical Lane):** Enforced statically via AST transitive-import tests (`tests/test_architecture.py`) and dynamically via `worker.build_handlers()`.
   - **Boundary C (Worker → External Providers):** Explicit timeouts, SSRF host allowlists (`graph.facebook.com`, `lookaside.fbsbx.com`, fixed NVIDIA/TokenRouter endpoints), `NotSent` vs. `UNKNOWN` error separation, and fail-fast `CircuitBreaker` on outbound LLM calls.

## 3. Scale Assumptions (Explicitly Separated from Observed Facts)

- **Production QPS, active tenant count, data retention volume, SLA/availability target, and read/write ratio:** **`UNKNOWN`** (no production traffic telemetry exists; assignment specifies no target throughput).
- **Provisional Design Assumptions (small-to-medium pilot deployment):**
  - Low-to-moderate write/read volume (`< 20 req/s` webhooks, `< 50` concurrent doctors, `< 100k` rows/year per table).
  - Strong consistency and auditability outweigh ultra-high horizontal write throughput.
  - Cloud Run API configured at `min=0..max=10`, concurrency `40`, `512 MiB` RAM (`infra/main.tf`).

## 4. Technology Justification

| Component | Chosen Technology | Rationale |
| --- | --- | --- |
| **Runtime & API** | Python 3.12 + FastAPI + Uvicorn | Async I/O for webhook ingress & Graph API calls; native Pydantic v2 validation; zero separate Node.js runtime needed for `/doctor`. |
| **Primary Datastore** | PostgreSQL 17 + SQLAlchemy 2 + Alembic | Strict relational foreign keys, composite FKs pinning `(patient_id, report_id, authorization_id, prescription_id)`, partial unique indexes, `FOR UPDATE SKIP LOCKED`, advisory locks, and PL/pgSQL immutability triggers. |
| **Queue / Outbox** | PostgreSQL Transactional Inbox/Outbox | Atomic commit of state mutations + outbound intent + audit event in one ACID transaction without dual-write risk or extra broker ops at pilot scale. |
| **Private PDF Vault** | `LocalPrivateStorage` / `GoogleCloudStorageClient` | Opaque UUID keys, `0o600` create-only local writes, GCS `if_generation_match=0`, `uniform_bucket_level_access`, `public_access_prevention = "enforced"`, SHA-256 read verification. |
| **AI & Speech (PIOLET only)** | NVIDIA / TokenRouter (`OrderProvider`) + local `faster-whisper` + FFmpeg | Swappable single-attempt JSON extraction with deterministic post-validation; local int8 French STT keeps voice audio off third-party STT APIs. |

## 5. 20-Concept Applicability Summary (Pre-Audit Classification)

| # | Concept | Classification | Concise Rationale |
| :-: | --- | --- | --- |
| 1 | DNS | **APPLIES** | Hostnames are env-driven (`POSTGRES_HOST`, `WHATSAPP_API_BASE_URL`, fixed HTTPS provider FQDNs); zero non-loopback IPs. Runtime DNS TTL/DB pool failover remains `UNVERIFIED` until staging test. |
| 2 | Load balancing | **APPLIES** | Stateless API behind Cloud Run LB; `/health` + `/ready`, `SIGTERM` 15s, Fernet cookie sessions. Mid-traffic instance kill remains `UNVERIFIED` until staging LB test. |
| 3 | CDNs | **N/A** | Authenticated low-traffic `/doctor` console serves 3 tiny static assets (`no-store`) and zero public medical media; CDN adds risk without benefit. |
| 4 | Caching | **DEFERRED** | Direct indexed PG reads suffice at pilot scale; shared cache risks stale authorization/stock reads. Revisit if read QPS > 200 or p95 DB read > 50 ms. |
| 5 | Rate limiting | **DEFERRED** | Multi-instance Cloud Run requires shared perimeter limiting (Cloud Armor / Redis); local in-memory counters break horizontal scaling. Revisit before enabling `allow_unauthenticated_webhook = true` in production. |
| 6 | Horizontal scaling | **APPLIES** | API is stateless with GCS backend; worker uses `FOR UPDATE SKIP LOCKED` + fencing tokens. Local disk storage (`local` backend) is dev-only. |
| 7 | SQL vs NoSQL | **APPLIES** | Relational ACID integrity across inventory, quotes, patient identities, and doctor grants mandates PostgreSQL over NoSQL. |
| 8 | Indexing | **APPLIES** | Hot-path inbox/outbox claiming, partial unique indexes, audit correlation traces, and single-query joins (zero N+1) verified with `EXPLAIN`. |
| 9 | ACID transactions | **APPLIES** | Atomic quote confirmation, inventory decrement, authorization supersession, and inbox/outbox commits with DB triggers and `FOR UPDATE`. |
| 10 | Replication | **DEFERRED / UNVERIFIED** | Single-primary PG in local Docker; production Cloud SQL HA + PITR backups + restore drill required before prod cutover. |
| 11 | Sharding | **N/A** | Dataset is well below single-node PostgreSQL limits; sharding breaks cross-row relational constraints. Revisit above 500 GB or > 5,000 TPS sustained writes. |
| 12 | Consistent hashing | **N/A** | No partitioned cache ring or sharded storage nodes exist in this modular monolith. |
| 13 | CAP theorem | **APPLIES** | CP-favoring PostgreSQL core (`503` on DB loss) paired with fail-closed `UNKNOWN` handling during Meta API network partitions. |
| 14 | Eventual consistency | **APPLIES** | Async webhook→inbox→worker→outbox→Meta status receipt convergence, monotonic `reconcile()`, and explicit doctor reconciliation of `UNKNOWN`. |
| 15 | Consensus | **APPLIES** | Delegates coordination exclusively to PostgreSQL row locks (`FOR UPDATE SKIP LOCKED`), advisory xact locks (`pg_advisory_xact_lock`), and lease fencing tokens; zero hand-rolled consensus. |
| 16 | Message queues | **APPLIES** | Durable PostgreSQL inbox/outbox with per-thread ordering, lease expiry, jittered exponential backoff, bounded `worker_max_attempts` DLQ (`state='failed'`), and `1 MiB` webhook cap. |
| 17 | Idempotency | **APPLIES** | Unique `(business_id, provider_message_id)` inbox, `action_key` outbox, `idempotency_key` + `ReportReceipt` medical deliveries, and monotonic status receipts. |
| 18 | Microservices | **N/A** | Deliberate modular monolith with strict package boundaries & separate worker process; splitting adds distributed-transaction failure modes without scale need. |
| 19 | Circuit breakers | **APPLIES** | Outbound AI LLM calls use `CircuitBreaker` (`closed/open/half_open`) + deterministic fallback; WhatsApp Cloud API & GCS circuit breakers are `DEFERRED` (timeouts + `NotSent`/`UNKNOWN` outbox retries currently active). |
| 20 | Observability | **APPLIES** | Structured JSON logs with `X-Request-ID` correlation, `/health` + `/ready`, immutable `audit_events`; Prometheus metrics & OTel tracing deferred to Cloud Run rollout. |
