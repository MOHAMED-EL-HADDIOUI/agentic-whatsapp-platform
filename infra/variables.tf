variable "project_id" {
  description = "Google Cloud project ID hosting the Predylics platform."
  type        = string

  validation {
    condition     = length(trimspace(var.project_id)) > 0
    error_message = "project_id must be a non-empty GCP project ID."
  }
}

variable "region" {
  description = "Google Cloud region for Cloud Run, Secret Manager, and private medical storage."
  type        = string
  default     = "europe-west1"
}

variable "application_name" {
  description = "Short DNS-safe application name prefix."
  type        = string
  default     = "predylics"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,28}[a-z0-9]$", var.application_name))
    error_message = "application_name must be lowercase alphanumeric/hyphens (3-30 chars)."
  }
}

variable "environment" {
  description = "Deployment environment label (dev, staging, prod)."
  type        = string
  default     = "staging"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be one of: dev, staging, prod."
  }
}

variable "container_image" {
  description = "Full immutable container image reference (e.g. europe-west1-docker.pkg.dev/PROJECT/REPO/predylics@sha256:...)."
  type        = string

  validation {
    condition     = length(trimspace(var.container_image)) > 0
    error_message = "container_image must be specified."
  }
}

variable "service_account_name" {
  description = "Dedicated execution service account ID (6-30 chars, lowercase letters/digits/hyphens)."
  type        = string
  default     = "predylics-runtime"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.service_account_name))
    error_message = "service_account_name must be 6-30 lowercase alphanumeric/hyphen characters."
  }
}

variable "medical_bucket_name" {
  description = "Optional explicit globally-unique GCS bucket name for private medical PDFs."
  type        = string
  default     = ""
}

variable "min_instance_count" {
  description = "Minimum Cloud Run API instances (0 scales to zero to control idle cost)."
  type        = number
  default     = 0
}

variable "max_instance_count" {
  description = "Maximum Cloud Run API instances."
  type        = number
  default     = 3
}

variable "whatsapp_api_version" {
  description = "Pinned Meta WhatsApp Cloud API version."
  type        = string
  default     = "v22.0"

  validation {
    condition     = can(regex("^v[0-9]+\\.[0-9]+$", var.whatsapp_api_version))
    error_message = "whatsapp_api_version must match v<major>.<minor> (for example v22.0)."
  }
}

variable "whatsapp_phone_number_id" {
  description = "Non-secret Meta WhatsApp Business phone number ID (configurable without code edits)."
  type        = string
  default     = ""
}

variable "whatsapp_business_account_id" {
  description = "Non-secret Meta WhatsApp Business Account ID."
  type        = string
  default     = ""
}

variable "postgres_host" {
  description = "Private Cloud SQL PostgreSQL host or Unix socket path."
  type        = string
  default     = "127.0.0.1"
}

variable "postgres_db" {
  description = "PostgreSQL database name."
  type        = string
  default     = "predylics"
}

variable "postgres_user" {
  description = "PostgreSQL application role name."
  type        = string
  default     = "predylics"
}

variable "enable_nvidia_ai" {
  description = "Create and wire optional Secret Manager reference for NVIDIA_API_KEY (PIOLET orders only)."
  type        = bool
  default     = false
}

variable "enable_tokenrouter_ai" {
  description = "Create and wire optional Secret Manager reference for TOKENROUTER_API_KEY (PIOLET orders only)."
  type        = bool
  default     = false
}

variable "allow_unauthenticated_webhook" {
  description = "Grant roles/run.invoker to allUsers when exposing /webhooks/whatsapp directly to Meta (application still enforces HMAC-SHA256 signature verification and doctor Bearer auth)."
  type        = bool
  default     = false
}
