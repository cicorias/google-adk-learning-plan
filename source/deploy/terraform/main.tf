# @file 11
# Foundation only: APIs, registry, identities, storage, IAM. Revisions and traffic (flighting) are delivered by
# the pipeline (scripts/deploy.py) so Terraform state never fights canary traffic splits.

locals {
  prefix = "${var.tenant}-${var.use_case}"
  apis = [
    "run.googleapis.com", "artifactregistry.googleapis.com", "cloudbuild.googleapis.com",
    "aiplatform.googleapis.com", "telemetry.googleapis.com", "cloudtrace.googleapis.com",
    "logging.googleapis.com", "monitoring.googleapis.com", "iam.googleapis.com",
    "iamcredentials.googleapis.com", "secretmanager.googleapis.com",
  ]
  observability_roles = ["roles/cloudtrace.agent", "roles/logging.logWriter", "roles/monitoring.metricWriter"]
  sa_roles = merge(
    { for pair in setproduct(var.services, local.observability_roles) : "${pair[0]}|${pair[1]}" => pair },
    { "claim|roles/aiplatform.user" = ["claim", "roles/aiplatform.user"],
    "parts|roles/aiplatform.user" = ["parts", "roles/aiplatform.user"] },
  )
}

resource "google_project_service" "apis" {
  for_each           = toset(local.apis)
  service            = each.value
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "agents" {
  repository_id = "agents"
  location      = var.region
  format        = "DOCKER"
  description   = "Agent platform service images"
  depends_on    = [google_project_service.apis]
}

resource "google_service_account" "svc" {
  for_each     = toset(var.services)
  account_id   = substr("${each.value}-${replace(local.prefix, "_", "-")}", 0, 30)
  display_name = "${local.prefix} ${each.value} service"
}

resource "google_project_iam_member" "svc_roles" {
  for_each = local.sa_roles
  project  = var.project_id
  role     = each.value[1]
  member   = "serviceAccount:${google_service_account.svc[each.value[0]].email}"
}

resource "google_storage_bucket" "artifacts" {
  name                        = "${var.project_id}-${local.prefix}-artifacts"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  versioning { enabled = true }
}

resource "google_storage_bucket_iam_member" "claim_artifacts" {
  bucket = google_storage_bucket.artifacts.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.svc["claim"].email}"
}

resource "google_storage_bucket" "evals" {
  name                        = "${var.project_id}-${local.prefix}-evals"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
}
