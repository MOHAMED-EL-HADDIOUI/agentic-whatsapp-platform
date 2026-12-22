# Predylics — Architecture Overview (Five-Layer Mapping)

## 1. Factual Five-Layer Mapping (Verified from Imports & AST)

| Layer | Actual Code Location(s) | Responsibilities | Permitted Dependencies |
| --- | --- | --- | --- |
| **Layer 1 — Frontend** | `src/predylics/api/console/` (`index.html`, `styles.css`, `app.js`) | Authenticated doctor web UI (*Espace Médecin*): 5 sections (`Patients`, `Ordonnances`, `Autorisations`, `Configuration`, `Historique & traçabilité`), closure-held CSRF token, `textContent`-only DOM rendering. | HTTP/JSON calls strictly to `/api/medical/*` via `apiFetch()`. Zero DB clients, zero `localStorage`, zero server secrets. |
| **Layer 2 — API & Entry Points** | `src/main.py`, `src/predylics/api/` (`dependencies.py`, `medical.py`, `doctor_console.py`, `doctor_session.py`, `webhook.py`, `status.py`, `errors.py`)<br>**Non-HTTP Entry Points:** `src/predylics/worker.py`, `src/predylics/orders/seed.py`, `src/predylics/prescriptions/manage.py`, `src/predylics/prescriptions/seed.py`, `src/predylics/whatsapp/smoke.py`, `src/predylics/ai/check.py` | HTTP routing, HMAC-SHA256 webhook verification, doctor Bearer/cookie auth + CSRF, Pydantic schema validation, `X-Request-ID` correlation middleware, exception translation, worker polling loop, operational CLIs. | Business Services (Layer 3), Read Queries (Layer 4 read helpers), `api.dependencies.get_session`, `db.health` (documented health-check exception). **Zero direct `sqlalchemy.select` or ORM models in `predylics.api.*`.** |
| **Layer 3 — Business Services** | `src/predylics/orders/` (`service.py`, `handler.py`, `interpretation.py`, `language.py`)<br>`src/predylics/prescriptions/` (`service.py`, `handler.py`, `dispatch.py`, `auth.py`, `identity.py`)<br>`src/predylics/messaging/` (`processing.py`, `dispatch.py`, `envelopes.py`) | Domain invariants & use cases: French parsing, Decimal panel math, quote lifecycle, atomic stock reservation orchestration, patient/doctor/prescription lifecycle, 7-point pre-dispatch revalidation, transactional inbox/outbox state machines. | Data Access modules, `models.py` (within domain persistence boundary), infrastructure ports (`OrderProvider`, `DocumentStorage`, `Transport`, `DocumentTransport`, `MediaFetcher`). **Zero `fastapi`/`starlette` imports.** |
| **Layer 4 — Data Access & Adapters** | **Persistence:** `src/predylics/db/` (`base.py`, `record.py`, `session.py`, `health.py`), `src/predylics/orders/persistence.py`, `src/predylics/prescriptions/persistence.py`, `src/predylics/prescriptions/queries.py`, `src/predylics/messaging/ingress.py`, `*/models.py`<br>**External Adapters:** `src/predylics/storage/` (`errors.py`, `store.py`, `gcs.py`, `pdf.py`), `src/predylics/whatsapp/` (`client.py`, `audio.py`, `events.py`, `status.py`), `src/predylics/ai/` (`provider.py`, `chat.py`, `circuit.py`, `nvidia.py`, `tokenrouter.py`, `config.py`, `speech.py`) | Engine & pool lifecycle, row-locked atomic writes, bounded single-query reads (zero N+1), private opaque-key PDF storage (local & GCS SDK), Meta Graph API v22.0 HTTP adapter, LLM & `faster-whisper` adapters. | SQLAlchemy async engine/sessions, `asyncpg`, `httpx`, `pypdf`, `google-cloud-storage`, `faster-whisper`. **Zero `fastapi`/`starlette` imports; zero circular imports.** |
| **Layer 5 — Database** | PostgreSQL 17 + `migrations/env.py` + `migrations/versions/0001`–`0005` | 15 relational tables, composite FKs, partial unique indexes, `CHECK` constraints, computed `total_cents`, PL/pgSQL immutability & transition triggers (`reject_snapshot_change`, `guard_authorization_transition`). | None (terminal persistence layer). |

> **Channel Note:** Meta WhatsApp is an **external messaging channel**, not an application frontend module; incoming webhooks enter at Layer 2 (`api/webhook.py`), while `src/predylics/api/console/` is the application's actual Layer 1 frontend.

## 2. Five-Layer Architecture & Approved Exceptions Diagram

```mermaid
flowchart TB
    subgraph L1["Layer 1: Frontend (/doctor)"]
        UI["console/index.html + app.js + styles.css"]
    end

    WA["External Channel: Meta WhatsApp Cloud API"]

    subgraph L2["Layer 2: API & Non-HTTP Entry Points"]
        APP["src/main.py (FastAPI + X-Request-ID)"]
        API_MED["api/medical.py + doctor_console.py + doctor_session.py"]
        API_WH["api/webhook.py (HMAC-SHA256)"]
        API_ST["api/status.py (/health, /ready)"]
        WORKER["worker.py (Durable Poll Loop)"]
        CLI["CLIs (orders.seed, prescriptions.manage/seed)"]
    end

    subgraph L3["Layer 3: Business Services (Framework-Free)"]
        ORD_SVC["orders/ (service, handler, interpretation, language)"]
        MED_SVC["prescriptions/ (service, handler, dispatch, auth, identity)"]
        MSG_SVC["messaging/ (processing, dispatch, envelopes)"]
    end

    subgraph L4["Layer 4: Data Access & External Adapters"]
        DAL["Data Access (db/session, orders/persistence, prescriptions/persistence & queries, messaging/ingress)"]
        HEALTH["db/health.py (Approved /ready exception)"]
        STORAGE["storage/ (store, gcs, pdf, errors)"]
        WA_CLIENT["whatsapp/ (client, audio, events)"]
        AI_ADAPT["ai/ (provider, chat, circuit, nvidia, tokenrouter, speech)"]
    end

    subgraph L5["Layer 5: Database & Private Vault"]
        PG[("PostgreSQL 17\nAlembic 0001-0005\nTriggers & Locks")]
        VAULT[("Private PDF Vault\nLocal 0600 / GCS Private")]
    end

    UI -->|"HTTPS + HttpOnly Cookie + X-CSRF-Token"| API_MED
    WA -->|"HTTPS Webhook + HMAC-SHA256"| API_WH
    APP --> API_MED & API_WH & API_ST

    API_MED --> MED_SVC
    API_MED -->|"Bounded read queries"| DAL
    API_WH --> DAL
    API_ST -.->|"Documented exception"| HEALTH
    WORKER --> MSG_SVC & ORD_SVC & MED_SVC
    CLI --> ORD_SVC & MED_SVC

    ORD_SVC --> DAL
    ORD_SVC -->|"Optional PIOLET only"| AI_ADAPT
    MED_SVC --> DAL
    MED_SVC --> STORAGE
    MSG_SVC --> DAL
    WORKER --> WA_CLIENT

    DAL --> PG
    HEALTH --> PG
    STORAGE --> VAULT
```

## 3. End-to-End Request Flows

### Flow 1 — Authenticated Doctor Action (Layer 1 → Layer 5)
1. **Layer 1 (`console/app.js`):** Doctor submits *"Autoriser"* → `apiFetch("/api/medical/authorizations/{id}/authorize", { method: "POST", headers: { "X-CSRF-Token": csrfToken } })`.
2. **Layer 2 (`api/medical.py:authorize_prescription_endpoint`):** `require_doctor` validates encrypted Fernet cookie via `doctor_session.decode_session_cookie_value()`, checks live unrevoked `Doctor` via `prescriptions.auth.get_active_doctor_by_id()`, verifies same-origin & constant-time CSRF token.
3. **Layer 3 (`prescriptions/service.py:authorize_prescription`):** Acquires `FOR UPDATE` lock on `Authorization` (and any active competing grant), verifies `status == 'pending'`, optionally supersedes prior active grant, sets `status='authorized'`, `approved_by`, `authorized_at`, and appends `AuditEvent`.
4. **Layer 5 (PostgreSQL 17):** Enforces `uq_active_patient_grant`, `ck_authorizations_approved_actor`, and `guard_authorization_state` trigger on commit.

### Flow 2 — PIOLET WhatsApp Order Confirmation (Webhook → Worker → Outbox)
1. **Layer 2 (`api/webhook.py:receive`):** Validates `X-Hub-Signature-256` (constant time) and `1 MiB` limit → normalizes `Incoming` → calls `messaging/ingress.py:persist_batch` (advisory thread lock + `ON CONFLICT DO NOTHING` on `(business_id, provider_message_id)` + Fernet-sealed payload) → returns HTTP `200`.
2. **Layer 3 (`messaging/processing.py:process_one` → `orders/handler.py:prepare_order`):** Claims oldest unblocked inbox item via `FOR UPDATE SKIP LOCKED` + lease fencing token → interprets outside transaction (`orders/interpretation.py`) → commits `orders/service.py:respond` → `orders/persistence.py:reserve_quote` (`FOR UPDATE` on `Conversation`, `Quote`, `Product.price_cents`, conditional `Inventory.available >= quantity`, inserts `Order`, `Reservation`, `Outbox`, `AuditEvent`).
3. **Layer 3/4 (`messaging/dispatch.py:dispatch_one` → `whatsapp/client.py:WhatsAppTextTransport`):** Claims pending outbox → rechecks `current_order_reply()` → sends via Meta Graph API → records `provider_message_id` or `unknown` on timeout → reconciles delivery status webhooks monotonically.

### Flow 3 — Zero-AI Medical PDF Delivery (Webhook → Worker → Private Vault)
1. **Layer 2 (`api/webhook.py:receive`):** Verifies signature, checks active DB-rotated `MedicalConfig` via `prescriptions/queries.py:get_active_configured_business_id()` if needed, persists sealed `Inbox(workflow='prescriptions')`.
2. **Layer 3 (`prescriptions/handler.py:prepare_medical`):** Checks active `Registration` by verified sender key **before** downloading media → fetches PDF via `MediaFetcher` → validates `%PDF`/`%%EOF`/size/pages/active-content/SHA-256/single clinical ID (`storage/pdf.py`) → stores privately → under `FOR UPDATE` + advisory digest lock verifies `extracted_id == patient.patient_key`, suppresses duplicates (`ReportReceipt`), locates active `Authorization`, creates `Outbox` + `Delivery(status='PENDING')`.
3. **Layer 3/4 (`prescriptions/dispatch.py:dispatch_one_medical`):** Locks & revalidates all 7 invariants (`_revalidate_for_dispatch`), verifies stored bytes against persisted SHA-256 (`storage.read_verified`), sends via `WhatsAppDocumentTransport`, and records `SENT`, `FAILED`, or `UNKNOWN` (zero blind retries).

## 4. Data Ownership Matrix

| Domain | Tables Owned | Write Owner(s) | Read Owner(s) |
| --- | --- | --- | --- |
| **Messaging Spine** | `inbox`, `outbox`, `status_receipts` | `messaging/ingress.py`, `messaging/processing.py`, `messaging/dispatch.py`, `orders/persistence.py`, `prescriptions/handler.py`, `prescriptions/dispatch.py` | Same + `orders/service.py` (`Outbox.state` check before confirm) |
| **PIOLET Commerce** | `products`, `inventory`, `conversations`, `quotes`, `orders`, `reservations` | `orders/seed.py`, `orders/service.py`, `orders/persistence.py` | `orders/service.py`, `orders/handler.py`, `orders/persistence.py` |
| **Medical Vault** | `doctors`, `medical_settings`, `patients`, `registrations`, `reports`, `prescriptions`, `authorizations`, `report_receipts`, `deliveries` | `prescriptions/auth.py`, `prescriptions/service.py`, `prescriptions/handler.py`, `prescriptions/persistence.py`, `prescriptions/dispatch.py`, `messaging/ingress.py` (status receipt reconciliation of `Delivery`) | `prescriptions/queries.py`, `prescriptions/service.py`, `prescriptions/handler.py`, `prescriptions/dispatch.py` |
| **Audit Trail** | `audit_events` (append-only; DB trigger forbids `UPDATE`/`DELETE`) | All domain services & messaging worker | `prescriptions/queries.py:list_audit_records` |
