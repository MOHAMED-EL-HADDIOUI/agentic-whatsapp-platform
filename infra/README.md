# GCP Terraform Foundation (`infra/`)

This directory defines the representative Google Cloud Platform infrastructure for **Predylics — Agentic WhatsApp Platform**.

> **Status:** Validated locally with `terraform fmt -check -recursive`, `terraform init -backend=false`, and `terraform validate`. No GCP resources have been provisioned (`terraform apply` has NOT been executed).

## Provisioned Resources in `main.tf`

| Resource | Purpose | Security Controls |
| --- | --- | --- |
| `google_service_account.runtime` | Dedicated Cloud Run execution identity | Scoped least-privilege roles only (`logging.logWriter`, per-secret `secretAccessor`, per-bucket `storage.objectUser`). No project Editor/Owner roles. |
| `google_storage_bucket.medical_documents` | Private medical PDF storage | `uniform_bucket_level_access = true`, `public_access_prevention = "enforced"`, object versioning enabled, `force_destroy = false`, opaque UUID keys only. |
| `google_secret_manager_secret.app` | Secret containers (zero values in Git) | `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `MESSAGE_ENCRYPTION_KEY`, `POSTGRES_PASSWORD`, plus optional `NVIDIA_API_KEY` / `TOKENROUTER_API_KEY` behind boolean flags. |
| `google_cloud_run_v2_service.api` | Webhook & authenticated doctor API | Explicitly bound via `template.service_account`, bounded CPU/RAM/scaling, startup & liveness probes on `/health`, Secret Manager env refs. |

## Companion Production Architecture (Documented / Proposed)

- **Background Worker:** Private Cloud Run v2 service (internal ingress, `min_instance_count = 1`, `cpu_idle = false`) running `python -m predylics.worker --transport whatsapp` under a separate least-privilege worker service account.
- **Cloud SQL PostgreSQL 17:** Private IP instance attached over Direct VPC Egress / Private Services Access with automated daily backups and point-in-time recovery.
- **Database Migrations:** Cloud Run Job (`alembic upgrade head`) executed before rolling out a new API/worker revision.
- **Observability:** Structured JSON logs to Cloud Logging (zero tokens, raw payloads, or PDF contents) and Cloud Monitoring alerts on `/ready`, queue lag, and `UNKNOWN` deliveries.

## Local Validation Commands (No Cloud Credentials Required)

```powershell
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

## Proposed Secret Manager Bootstrap & Plan Commands (Not Executed)

> **Important:** `infra/main.tf` intentionally creates Secret Manager **secret containers only** (no `google_secret_manager_secret_version` resources) so secret values never enter Git or Terraform state. Because Cloud Run references `version = "latest"`, initial secret versions must exist before Cloud Run creates its first revision. Also note that `MEDICAL_STORAGE_BACKEND = "gcs"` requires wiring a concrete `google-cloud-storage` implementation of `CloudObjectClient` into `predylics.storage.store.build_storage()` before production medical uploads are enabled on Cloud Run.

Two-step bootstrap sequence for a real GCP project:

```powershell
# Step 1: Create only the Secret Manager containers (no values in Terraform)
terraform -chdir=infra apply -target=google_secret_manager_secret.app -var="project_id=<project>" -var="container_image=<image>"

# Step 2: Populate initial secret versions out-of-band (never commit values)
printf '%s' '<value>' | gcloud secrets versions add predylics-staging-whatsapp-app-secret --data-file=-
# Repeat for whatsapp-access-token, whatsapp-verify-token, message-encryption-key, postgres-password

# Step 3: Plan and apply the full infrastructure (including Cloud Run)
terraform -chdir=infra plan -var="project_id=<project>" -var="container_image=<image>"
```
