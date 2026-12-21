# Predylics — Agentic WhatsApp Platform (Google Cloud Platform Terraform Foundation)
#
# Demonstrates:
# 1. Dedicated least-privilege runtime service account (`google_service_account.runtime`).
# 2. Private versioned GCS bucket for medical PDFs (uniform access, public access prevention,
#    opaque UUID keys only, no public URLs).
# 3. Secret Manager secret containers with per-secret IAM bindings (no secret values in HCL).
# 4. Cloud Run v2 API service explicitly bound to the runtime service account with bounded
#    resources, scaling, startup/liveness probes, and Secret Manager env injection.
#
# Intended companion production resources (documented, not provisioned by default to avoid
# idle cost during technical review):
# - Background Worker: Private Cloud Run v2 service (or GKE Deployment) using the same container
#   image with command `["python", "-m", "predylics.worker", "--transport", "whatsapp"]`,
#   `min_instance_count = 1`, `cpu_idle = false`, internal-only ingress, and a dedicated worker
#   service account scoped separately from webhook ingress.
# - Database: Private Cloud SQL for PostgreSQL 17 (`google_sql_database_instance`) attached via
#   Direct VPC Egress / Private Services Access with automated backups and point-in-time recovery.
# - Migrations: Cloud Run Job (`google_cloud_run_v2_job`) executing `alembic upgrade head` using
#   a dedicated migration identity before new API/worker revisions roll out.
# - Observability: Cloud Logging JSON log sinks (excluding payloads/tokens/PDFs) and Cloud
#   Monitoring uptime checks & alert policies on /ready, inbox/outbox lag, and UNKNOWN deliveries.

locals {
  service_name = "${var.application_name}-api-${var.environment}"
  bucket_name = (
    length(trimspace(var.medical_bucket_name)) > 0
    ? trimspace(var.medical_bucket_name)
    : "${var.project_id}-${var.application_name}-medical-${var.environment}"
  )

  common_labels = {
    application = var.application_name
    environment = var.environment
    managed_by  = "terraform"
  }

  # Core secrets required by the webhook API and database layer.
  # Populate secret versions out-of-band via `gcloud secrets versions add` — never commit values.
  core_secrets = {
    WHATSAPP_ACCESS_TOKEN  = "${var.application_name}-${var.environment}-whatsapp-access-token"
    WHATSAPP_VERIFY_TOKEN  = "${var.application_name}-${var.environment}-whatsapp-verify-token"
    WHATSAPP_APP_SECRET    = "${var.application_name}-${var.environment}-whatsapp-app-secret"
    MESSAGE_ENCRYPTION_KEY = "${var.application_name}-${var.environment}-message-encryption-key"
    POSTGRES_PASSWORD      = "${var.application_name}-${var.environment}-postgres-password"
  }

  # Optional AI provider secrets (PIOLET order interpretation only; medical workflow never uses AI).
  optional_ai_secrets = merge(
    var.enable_nvidia_ai ? {
      NVIDIA_API_KEY = "${var.application_name}-${var.environment}-nvidia-api-key"
    } : {},
    var.enable_tokenrouter_ai ? {
      TOKENROUTER_API_KEY = "${var.application_name}-${var.environment}-tokenrouter-api-key"
    } : {},
  )

  all_secrets = merge(local.core_secrets, local.optional_ai_secrets)
}

# ------------------------------------------------------------------------------
# 1. Dedicated Execution Identity (Least Privilege)
# ------------------------------------------------------------------------------

resource "google_service_account" "runtime" {
  project      = var.project_id
  account_id   = var.service_account_name
  display_name = "Predylics Cloud Run API Runtime (${var.environment})"
  description  = "Least-privilege runtime identity for the Predylics webhook and management API."
}

# Allow emitting structured application logs only (no broad project Editor/Owner roles).
resource "google_project_iam_member" "runtime_log_writer" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.runtime.email}"
}

# ------------------------------------------------------------------------------
# 2. Private Medical Document Storage (Google Cloud Storage)
# ------------------------------------------------------------------------------

resource "google_storage_bucket" "medical_documents" {
  project                     = var.project_id
  name                        = local.bucket_name
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  # Versioned immutable storage prevents in-place overwrite of prescriptions.
  versioning {
    enabled = true
  }

  # For regulated production deployments, bind a Cloud KMS key here via encryption { default_kms_key_name }.
  labels = local.common_labels
}

# Restrict object access strictly to the dedicated runtime service account on this bucket only.
resource "google_storage_bucket_iam_member" "medical_object_access" {
  bucket = google_storage_bucket.medical_documents.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.runtime.email}"
}

# ------------------------------------------------------------------------------
# 3. Secret Manager Containers & Scoped Per-Secret Access
# ------------------------------------------------------------------------------

resource "google_secret_manager_secret" "app" {
  for_each  = local.all_secrets
  project   = var.project_id
  secret_id = each.value
  labels    = local.common_labels

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "runtime_accessor" {
  for_each  = google_secret_manager_secret.app
  project   = var.project_id
  secret_id = each.value.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.runtime.email}"
}

# ------------------------------------------------------------------------------
# 4. Cloud Run v2 API Service (Explicit Runtime Identity Binding)
# ------------------------------------------------------------------------------

resource "google_cloud_run_v2_service" "api" {
  project  = var.project_id
  name     = local.service_name
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"
  labels   = local.common_labels

  template {
    # Explicit binding between the Cloud Run service and its dedicated execution identity.
    service_account = google_service_account.runtime.email

    scaling {
      min_instance_count = var.min_instance_count
      max_instance_count = var.max_instance_count
    }

    max_instance_request_concurrency = 40
    timeout                          = "30s"

    containers {
      image = var.container_image

      ports {
        name           = "http1"
        container_port = 8000
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }

      startup_probe {
        http_get {
          path = "/health"
          port = 8000
        }
        initial_delay_seconds = 5
        period_seconds        = 5
        timeout_seconds       = 3
        failure_threshold     = 6
      }

      liveness_probe {
        http_get {
          path = "/health"
          port = 8000
        }
        period_seconds    = 30
        timeout_seconds   = 3
        failure_threshold = 3
      }

      env {
        name  = "LOG_LEVEL"
        value = "INFO"
      }

      env {
        name  = "POSTGRES_HOST"
        value = var.postgres_host
      }

      env {
        name  = "POSTGRES_DB"
        value = var.postgres_db
      }

      env {
        name  = "POSTGRES_USER"
        value = var.postgres_user
      }

      env {
        name  = "WHATSAPP_API_VERSION"
        value = var.whatsapp_api_version
      }

      env {
        name  = "WHATSAPP_PHONE_NUMBER_ID"
        value = var.whatsapp_phone_number_id
      }

      env {
        name  = "WHATSAPP_BUSINESS_ACCOUNT_ID"
        value = var.whatsapp_business_account_id
      }

      env {
        name  = "MEDICAL_STORAGE_BACKEND"
        value = "gcs"
      }

      env {
        name  = "MEDICAL_STORAGE_BUCKET"
        value = google_storage_bucket.medical_documents.name
      }

      dynamic "env" {
        for_each = google_secret_manager_secret.app
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value.secret_id
              version = "latest"
            }
          }
        }
      }
    }
  }

  depends_on = [
    google_secret_manager_secret_iam_member.runtime_accessor,
    google_storage_bucket_iam_member.medical_object_access,
    google_project_iam_member.runtime_log_writer,
  ]
}

# Optional public invoker binding for Meta's HTTPS webhook callback.
# Application-level HMAC-SHA256 signature verification guards /webhooks/whatsapp, and
# Bearer token authentication guards /api/medical/*.
resource "google_cloud_run_v2_service_iam_member" "public_webhook_invoker" {
  count    = var.allow_unauthenticated_webhook ? 1 : 0
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.api.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
