# @file 11
variable "project_id" {
  type        = string
  description = "GCP project that hosts the platform."
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "tenant" {
  type    = string
  default = "oem-na"
}

variable "use_case" {
  type    = string
  default = "warranty-claim"
}

variable "services" {
  type        = list(string)
  description = "Platform services; each gets its own service account (never share one across tenants)."
  default     = ["claim", "parts", "dms", "labor"]
}
