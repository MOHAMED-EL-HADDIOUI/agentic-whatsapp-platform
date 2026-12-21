# Phase 2 implementation sequence

**Status.** Proposed work only. Phase 1 inspected the originals and prepared design documents. No application tests, provider calls, pipeline runs, deployment or Terraform execution are claimed.

Use the [requirements IDs](requirements-analysis.md) for acceptance and the [architecture](architecture.md) for module boundaries. Complete each step and its checks before depending on it.

## Build in this order

| Step | Change | Exit check |
| ---: | --- | --- |
| 1 | Preserve the root files. Add Python packaging, pinned dependencies, pytest, Ruff, ignore rules, placeholder configuration and a README command log. | A clean environment imports the package. Check that local data, credentials, temporary PDFs and state files stay outside Git and image builds. |
| 2 | Create the FastAPI and worker entry points, validated settings, Dockerfile and Compose services for the API, worker and PostgreSQL. Default to fake providers. | Start locally, verify readiness and reject ambiguous number routing. A missing live credential cannot enable network sends. |
| 3 | Add SQLAlchemy sessions and migrations for the inbox, outbox, audit, conversations, catalogue, quotes, reservations, registrations, reports, grants and deliveries. Seed the catalogue once. | Migrate an empty PostgreSQL database. Verify constraints and rollback. Repeat setup without resetting inventory. |
| 4 | Implement webhook challenge verification, signature checks, batch normalization, route isolation, inbox deduplication, worker leases, outbox and a recording transport. | Reject wrong signatures. Replay a mixed batch with duplicate messages and statuses. Simulate a worker restart, lost send response and database outage. |
| 5 | Implement deterministic PIOLET calculations, clarification, quote replacement, cancellation and confirmation using typed requests. | Cover O2–O4 with the reference journey, invalid quantities, MINI rounding, changed prices, insufficient stock, concurrent confirmations and competing reservations. |
| 6 | Add interchangeable intent and speech providers. Connect voice and text to one order state machine. Render French responses. | Cover O1 offline with simulated audio and text. Test uncertain speech, malformed model output, negation, stale confirmations and provider outages. Confirm AI cannot mutate stock. |
| 7 | Implement private storage, bounded PDF validation and doctor-only configuration commands. Enroll the [inspected fixtures](data-mapping.md) with synthetic identities and explicit grants. | Verify M4 without source edits. Test digest mismatch, invalid files, revoked permission and version replacement. A fresh import grants no access. |
| 8 | Connect the medical handler to the inbox and outbox. Enforce sender, report, authorization and dispatch checks. | Cover M1–M3 with both positive pairs and both swapped pairs. Exercise unknown senders, multiple grants, replay under a new ID, concurrent workers and revocation while queued. Assert zero medical AI calls. |
| 9 | Implement the WhatsApp Cloud API adapter behind the tested interfaces. Add media retrieval, upload, same-thread replies and status reconciliation. | Use mocked HTTP to verify destination, PDF bytes, token redaction, safe retries and ambiguous outcomes. Disable real traffic in automated tests. |
| 10 | Run end-to-end scenarios through Compose and real PostgreSQL using fake external providers. Inspect generated logs, audit events and storage cleanup. | Verify one reservation and one logical release despite retries. Confirm no cross-workflow data or sensitive values appear in logs. Record actual results and any gaps. |
| 11 | Write representative Google Cloud Terraform and the GitHub Actions example below against the implemented repository (D2–D3). | Verify service identity binding, inputs, workflow dependencies and failure conditions. Document any checks skipped. No apply or automatic release. |
| 12 | Prepare the live PIOLET rehearsal, README deliverable index and GitHub handoff (O1, D1). | Keep simulated and live evidence separate. Record the real demo only after it occurs. Verify repository visibility, excluded files and final link before authorized publication. |

## Proposed CI graph

Use `.github/workflows/ci.yml` on pull requests and pushes to the default branch. Use read-only repository permissions. Configure the Python environment from the committed dependency specification. The commands below are **proposals** until the corresponding files and tools exist.

| Job | Depends on | Proposed checks |
| --- | --- | --- |
| Quality | Checkout and Python setup | `ruff check .` and `ruff format --check .` |
| Unit | Quality | `pytest -q tests --ignore=tests/integration` with fake providers |
| Integration | Quality | Start disposable PostgreSQL, run migrations, then `pytest -q tests/integration` including concurrent transactions |
| Infrastructure | Checkout and Terraform setup | `terraform -chdir=infra fmt -check`, `terraform -chdir=infra init -backend=false`, then `terraform -chdir=infra validate` |
| Package | Unit, Integration and Infrastructure | `docker build .` without push or deployment |

Fail on any required check and skip dependent jobs. Keep cloud and WhatsApp credentials out of CI. Report checks that did not run separately from failures.

## Demonstration and handoff

1. **PIOLET rehearsal.** Once live testing is authorized and a configured number and reachable HTTPS callback exist, request 7 m² of STD by voice. Change to five large HYD by text. Reject quote 1, explicitly validate quote 2 and verify the €74.00 total, same-thread success and seven HYD remaining. Repeat confirmation and check inventory. Exercise cancellation separately.
2. **Medical evidence.** Use only the fictional PDFs and controlled identities. Demonstrate both authorized paths, then a swapped report, revoked grant and repeated upload. Compare outgoing digests privately. Capture only redacted outcomes.
3. **Submission.** In the README link each deliverable, list prerequisites and configuration keys, explain the CI graph and Terraform scope, and separate verified commands with observed outcomes from unexecuted instructions. Record remaining live prerequisites honestly. Provide the reviewed GitHub URL when published.
