output "service_name" {
  description = "Deployed Cloud Run v2 API service name."
  value       = google_cloud_run_v2_service.api.name
}

output "service_url" {
  description = "HTTPS endpoint URL of the Cloud Run v2 API service."
  value       = google_cloud_run_v2_service.api.uri
}

output "service_account_email" {
  description = "Dedicated least-privilege execution service account bound to Cloud Run."
  value       = google_service_account.runtime.email
}

output "medical_bucket_name" {
  description = "Private GCS bucket name for opaque-key medical PDFs."
  value       = google_storage_bucket.medical_documents.name
}

output "secret_ids" {
  description = "Secret Manager secret IDs referenced by the Cloud Run service (no values)."
  value       = { for k, v in google_secret_manager_secret.app : k => v.secret_id }
}
