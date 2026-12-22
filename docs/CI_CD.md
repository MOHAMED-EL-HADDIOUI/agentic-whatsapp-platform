# CI/CD Pipeline Architecture

**Project:** Predylics — Agentic WhatsApp Platform

This repository uses GitHub Actions with two strictly separated workflows: automated offline verification (`.github/workflows/ci.yml`) and manual, approval-gated GCP deployment (`.github/workflows/deploy.yml`).

## 1. Automated CI Pipeline (`.github/workflows/ci.yml`)

- **Triggers:** `pull_request` and `push` to `main`.
- **Permissions:** `contents: read` (least privilege).
- **External credentials required:** **None.** `WHATSAPP_LIVE_TESTS` is hard-pinned to `"false"`. NVIDIA, TokenRouter, WhatsApp, and GCP credentials are never used in CI.

```mermaid
flowchart LR
    Q["quality\n(ruff lint/format + pip check)"] --> U["unit\n(offline pytest)"]
    Q --> I["integration\n(PG 17 + Alembic + pytest)"]
    T["terraform\n(fmt + init -backend=false + validate)"] --> D["docker\n(compose config + build + hardening check)"]
    U --> D
    I --> D
```

### Job Breakdown & Stop Conditions

| Job | Depends On | Checks Executed | Stop Condition |
| --- | --- | --- | --- |
| `quality` | — | Python 3.12 setup, `pip install -e ".[dev]"`, `ruff check .`, `ruff format --check .`, `pip check` | Fails immediately on lint, formatting, or broken dependency tree. |
| `unit` | `quality` | `pytest -q --ignore=tests/integration` | Fails on any unit test failure; opt-in live test stays skipped. |
| `integration` | `quality` | `postgres:17-bookworm` service container, `alembic upgrade head`, `alembic check`, `alembic downgrade 0003`, `alembic upgrade head`, `pytest -q tests/integration` | Fails on migration drift, rollback error, or any PostgreSQL integration test failure. |
| `terraform` | — | `terraform -chdir=infra fmt -check -recursive`, `init -backend=false`, `validate` | Fails on unformatted HCL or invalid GCP resource configuration. |
| `docker` | `unit`, `integration`, `terraform` | `docker compose config --quiet`, `docker build -t predylics:ci .`, verify container UID `10001`, `from google.cloud import storage` import, and zero `.pdf`/`.env` files in `/app` | Fails if build breaks, GCS SDK is missing, container runs as root, or fixtures/secrets leak into image layers. |

## 2. Manual Deployment Workflow (`.github/workflows/deploy.yml`)

- **Trigger:** `workflow_dispatch` **only** (never triggered by pull requests or automatic merges).
- **Approval gate:** Uses GitHub Environments (`staging` / `prod`). Configure required reviewers on the `prod` environment in GitHub Settings -> Environments.
- **Authentication:** Uses GCP **Workload Identity Federation** (`google-github-actions/auth@v2` with `id-token: write`). Long-lived service-account JSON keys are never used or stored in GitHub Secrets.
- **Safe default:** `apply_terraform` defaults to `false` (plan-only dry run).

### Required GitHub Environment Variables (for Manual Deploy Only)

Configure under GitHub Repository -> Settings -> Environments (`staging` / `prod`):

- `GCP_PROJECT_ID`
- `GCP_REGION` (e.g., `europe-west1`)
- `GCP_WIF_PROVIDER` (full Workload Identity Provider resource name)
- `GCP_DEPLOY_SERVICE_ACCOUNT` (dedicated CI deployer service account email)
- `GCP_ARTIFACT_REPO` (Artifact Registry Docker repository name)
