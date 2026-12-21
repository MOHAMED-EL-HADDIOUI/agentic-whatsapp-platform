# Proposed technical architecture

**Decision for review.** Use a modular Python application with two entry points, a FastAPI webhook service and a durable worker. Both use one Docker image and PostgreSQL. This keeps stock, permissions and outgoing work transactional without introducing a broker or a separate service per workflow. The trade-off is shared infrastructure. Enforce access boundaries through explicit dependencies, scoped credentials and database constraints.

## Repository layout

All implementation paths below are proposed. Keep the [six original files](requirements-analysis.md#phase-1-baseline) at the root.

```text
.
├── AGENTS.md, TEST TECHINIQUE.md, bilan-P0{1,2}.pdf, ordonnance-P0{1,2}.pdf
├── docs/
│   ├── architecture.md
│   ├── requirements-analysis.md
│   ├── data-mapping.md
│   └── implementation-plan.md
├── src/
│   ├── main.py, worker.py, config.py
│   ├── whatsapp/
│   ├── messaging/
│   ├── orders/
│   ├── ai/
│   ├── prescriptions/
│   ├── storage/
│   ├── db/
│   └── audit/
├── migrations/
├── tests/
│   ├── orders/, prescriptions/, whatsapp/, messaging/
│   └── integration/, fakes/
├── infra/main.tf
├── .github/workflows/ci.yml
├── Dockerfile, compose.yaml, .dockerignore
└── README.md, pyproject.toml, .env.example, .gitignore
```

## Responsibilities and dependencies

| Component | Responsibility | Dependencies and limits |
| --- | --- | --- |
| `config.py` | Validate business number IDs, workflow routing, provider settings, size limits and secret references at startup. | Environment or secret manager. Fail on conflicting routes or incomplete live settings. |
| `main.py` | Assemble FastAPI, webhook endpoints, health checks and request limits. | Configuration, WhatsApp verification and inbox writer. No outbound calls during receipt. |
| `whatsapp/` | Verify challenges and signatures, normalize events, fetch media, upload PDFs and send text or documents in the original conversation. | HTTPS client, pinned Graph API version and configured credentials. Implements messaging interfaces. |
| `messaging/` | Route validated events, manage inbox leases, order work within a thread, record outgoing intents and reconcile status events. | SQLAlchemy unit of work, workflow interfaces and transport interface. No product or patient selection. |
| `worker.py` | Wire processors, run bounded polling, retry safe operations and dispatch pending replies. | Messaging, workflow services, database, audit and provider adapters. |
| `orders/` | Own catalogue, conversation state, deterministic parsing of confirmations, quote arithmetic and reservations. | Repository, transaction, transcription and intent interfaces. Emits reply data. |
| `ai/` | Implement replaceable speech-to-text and structured intent providers, plus offline fakes. | Orders contracts and provider clients. No stock writes, WhatsApp send permission or medical input. |
| `prescriptions/` | Manage doctor configuration, membership, grants, document checks, delivery claims and final authorization. | Identity and grant repositories, private storage and audit. No AI dependency. |
| `storage/` | Validate uploads, stream private objects and check immutable versions and digests. | Restricted local volume for development or private Cloud Storage. No recipient decisions. |
| `db/` and `migrations/` | Implement repositories, SQLAlchemy sessions, PostgreSQL constraints, locks and schema changes. | Domain interfaces and PostgreSQL. One short transaction per state transition. |
| `audit/` | Append minimal records for decisions, access, configuration and dispatch outcomes. | Transactional audit writer with restricted read access. Exclude payloads. |

Domain services depend on small Python interfaces. Only entry points choose concrete adapters. Keep order and medical histories separate. Share transport code, never conversation memory.

## Webhook and delivery protocol

1. Expose HTTPS `GET /webhooks/whatsapp` for the subscription challenge. Validate mode and verification token before returning the challenge. On POST, bound the body and compare [Meta's signature](https://developers.facebook.com/docs/graph-api/webhooks/getting-started) against HMAC-SHA256 of the original bytes using the app secret and a constant-time comparison. Reject invalid requests before parsing or persistence.
2. Iterate all batched events. Resolve the configured receiving business number ID to exactly one workflow. Use separate configurable numbers for the demo. Unknown or ambiguous routes cannot invoke either workflow. Derive the conversation from the receiving number and authenticated event's sender ID. Never accept an alternate destination from message content.
3. Insert each message into an inbox unique on `(business_number_id, provider_message_id)`. Persist only required fields, encrypt transient content and expire it after processing. Acknowledge successful persistence or duplicates with 2xx. On database failure return a retryable error. Process delivery statuses separately using provider message ID and status, without triggering replies.
4. Claim work using bounded leases and a per-thread sequence. Handle one event per thread at a time, including voice transcription. Recover expired processing leases with a new fencing token so stale workers cannot commit. Recheck state after external reads. Hold late or ambiguously ordered changes for clarification. Keep network calls outside database transactions.
5. Commit domain changes, audit event, unique outbox intent and inbox completion together. Serialize outbound replies per thread. Use a unique business key for each confirmation or medical release. Recheck relevance before sending queued quotes. Retry safe reads and definite pre-send failures with backoff and a limit.
6. Persist a dispatch claim before contacting the provider. Record its message ID on acceptance. Track acceptance and delivery separately. A timeout, lost acknowledgement or crash after claiming can leave the result **unknown**. Freeze that action, reconcile trustworthy status evidence or request operator review. Never automatically resend an uncertain document. This favors a missed send over a duplicate. A database transaction cannot guarantee exactly-once delivery across an external API.

## PIOLET workflow

### Interpretation and quoting

For an order number, accept text or retrieve bounded audio and call `transcribe(audio, locale)`. Pass minimal French text to `extract_intent(text, context)`. Validate the resulting action, product description, decimal amount and unit against a strict schema and the original words. Reject unsupported values. Ask a focused question on missing units, uncertain transcription, conflicting requests or multiple matching products. On provider failure request a restatement. Models cannot execute tools, choose prices, authorize confirmation or update state.

Load the [initial catalogue](requirements-analysis.md#catalogue-and-reference-calculations) once. Use exact decimals for area and integer cents for money. Accept positive whole pieces directly. For positive area compute `ceil(requested_m² / coverage_m²)`. Reject zero, negative, fractional pieces and excessive inputs. Multiply whole pieces by unit cents. Display French quantities and currency. Check availability before offering a quote. Quoting reserves nothing.

- Scope versions to a thread. Lock its conversation record, increment the version and store immutable SKU, quantity, unit price and total snapshots. Enforce unique `(thread_id, version)` and at most one open quote per thread.
- A replacement request invalidates the previous offer immediately, even when the change needs clarification. Move to clarification or issue the next quote. State which version it replaces and how to confirm, edit or cancel. Cancellation closes the open offer. Never silently reactivate an earlier offer.
- Accept only an explicit, unambiguous validation naming the current version, such as “Je valide le devis 2”. Parse the text or reliable transcript with deterministic rules. Reject negation, bare assent, wrong threads, stale versions and unclear voice input. Ask for confirmation again if needed. Never confirm based solely on model output.

### Atomic confirmation

Use a SQLAlchemy transaction and [PostgreSQL row locks](https://www.postgresql.org/docs/current/explicit-locking.html). Lock conversation, current quote and relevant inventory in that order. Recheck ownership, version, open state, current price and stock. If catalogue terms changed, require a new quote. If stock is insufficient, close the offer and explain the shortage.

Condition the stock decrement on enough remaining units and require one affected row. Enforce nonnegative stock and a unique reservation per quote. Insert the reservation, mark the quote confirmed and enqueue one success reply in the same commit. Roll back the entire change on conflict. A repeat with a new message ID returns the existing state without a second reservation or success event. Concurrent customers competing for the last items cannot both win.

## Medical workflow

Implemented in Phase 2.6 using deterministic Python and PostgreSQL rules (zero AI/LLM/embedding dependencies):

1. **Configure independently.** Authenticated doctors (`doctors` table with SHA-256 hashed bearer tokens, `/api/medical/*` endpoints, and `predylics.prescriptions.manage` CLI) manage the active receiving business phone ID (`medical_settings`), register patients with separate clinical IDs and normalized E.164 WhatsApp numbers (`registrations`), upload immutable prescription PDFs (`prescriptions`), explicitly authorize/revoke/replace grants (`authorizations`), inspect history/audit, and reconcile `UNKNOWN` deliveries. Rotating the receiving business number automatically revokes prior bindings.
2. **Resolve the sender.** Look up exactly one active, unrevoked registration for the active receiving business number and verified WhatsApp sender key (`sender_key` + normalized E.164). Reject unknown, inactive, or conflicting identities before fetching media. A name, PDF code, or user-supplied number never establishes WhatsApp sender identity.
3. **Validate the report.** Retrieve the PDF via `MediaFetcher` (offline `LocalMediaFetcher` in Phase 2.6; live WhatsApp Cloud API retrieval in a later phase). Enforce byte and page limits, PDF signature (`%PDF-1.x`/`2.x`), `%%EOF`, non-encryption, active-content rejection (`/JavaScript`, `/JS`, `/OpenAction`, `/Launch`, `/AA`, `/EmbeddedFile`, `/RichMedia`, `/XFA`), SHA-256 fingerprinting, and deterministic clinical patient ID extraction. Reject missing, ambiguous, or mismatched patient identifiers. Never interpret clinical values or forward medical payloads to AI.
4. **Resolve permission.** Require exactly one active, explicitly `authorized`, unexpired, unrevoked, unsuperseded doctor grant for the patient. Uploaded prescriptions start in `pending` state; replacement marks prior grants `superseded` and leaves the new version `pending` until explicitly authorized.
5. **Claim once.** Serialize concurrent deliveries under PostgreSQL row and advisory locks (`ReportReceipt`, `Outbox`, `Delivery` with unique `idempotency_key`, unique `report_id`, and unique `authorization_id`). Duplicate messages and re-sent reports are suppressed and audited without queueing a second send.
6. **Revalidate immediately before dispatch.** Under lock in `dispatch_one_medical`, verify the active business number, active registration matching original sender and destination E.164, report ownership, prescription ownership, explicit active authorization, absence of competing deliveries, and SHA-256 integrity of the stored prescription bytes from private storage (`LocalPrivateStorage` or `CloudObjectStorage`). Any failure (including revocation after queueing) marks the delivery `FAILED` and blocks transport calls. Definite pre-send failures (`NotSent`) retry with backoff up to `WORKER_MAX_ATTEMPTS`. Timeouts or lost acknowledgements persist `Delivery.status = 'UNKNOWN'` (`Outbox.state = 'unknown'`) and never auto-retry; doctors resolve them through `POST /api/medical/deliveries/{id}/reconcile`.

All refusals produce minimal reason codes in `audit_events` and send no PDF. Never guess a match or fall back to the ordering assistant.

## Security and operations

- Follow [OWASP upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html). Use opaque generated keys, private storage, encryption at rest and TLS. Separate temporary reports from approved prescriptions. Prevent public links and overwrites. Restrict read access to the medical worker and authorized doctor. Delete temporary media after use with expiry cleanup for interrupted jobs.
- Keep credentials, connection strings, sender mappings, local volumes, real documents and Terraform state outside Git and Docker contexts. Commit variable names and safe placeholders only. Protect identifiers at rest and use scoped lookup keys. Limit access by workflow. Disable body, query-token and provider debug logging.
- Append audit events with time, opaque correlation ID, actor role and internal ID, action, version, outcome and reason code. Record grant changes, denials, reservations and dispatch attempts. Exclude phone numbers, PDF text, raw audio, transcripts, message bodies and secrets. Restrict audit reads and define deletion schedules before live use.
- Use fictional records only. Review the [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy), applicable health-data rules and contractual safeguards before considering real documents. No production eligibility or compliance determination has been made.

## Runtime and delivery

**Local.** Docker Compose runs a non-root API, worker and PostgreSQL. Mount private development storage outside the repository. Keep outbound providers fake by default. Use a separate migration step before starting processes.

**Google Cloud sketch.** Parameterize project, region and image in `infra/main.tf`. Bind a dedicated `google_service_account` to the `google_cloud_run_v2_service` through `template.service_account` as described in [Cloud Run service identity configuration](https://docs.cloud.google.com/run/docs/configuring/services/service-identity). Expose only the webhook and minimal health endpoints. Keep administrative commands private.

For the worker, plan a private, continuously running process with CPU allocated outside requests and at least one instance. This incurs idle cost. Document dependencies on Cloud SQL for PostgreSQL, restricted Cloud Storage, Secret Manager and Artifact Registry. Give ingress only webhook verification and inbox privileges. Use separately scoped worker identities for medical and order processing in cloud deployments. No infrastructure is provisioned here.

**CI.** The [implementation plan](implementation-plan.md) defines the GitHub Actions job graph and stop conditions. Build without publishing. Keep real credentials and live traffic out of pull requests.
