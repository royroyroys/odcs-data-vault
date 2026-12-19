variable "project_id" {
  description = "Existing GCP project used for bootstrap resources"
  type        = string
}

variable "region" {
  description = "Default GCP region"
  type        = string
  default     = "australia-southeast1"
}

variable "state_bucket_name" {
  description = "Globally unique Terraform state bucket name"
  type        = string
}

variable "github_repository" {
  description = "GitHub repository in owner/name form"
  type        = string
  default     = "royroyroys/odcs-data-vault"
}
