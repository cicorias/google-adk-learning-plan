# @file 11
output "registry" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.agents.repository_id}"
}

output "service_accounts" {
  value = { for k, sa in google_service_account.svc : k => sa.email }
}

output "artifact_bucket" {
  value = google_storage_bucket.artifacts.name
}

output "eval_bucket" {
  value = google_storage_bucket.evals.name
}
