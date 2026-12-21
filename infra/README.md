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

## Proposed Secret Population & Plan Commands (Not Executed)

Populate secret versions out-of-band before planning/applying in a real GCP project:

```powershell
# Example only — supply real values privately, never commit them
printf '%s' '<value>' | gcloud secrets versions add predylics-staging-whatsapp-app-secret --data-file=-
```
