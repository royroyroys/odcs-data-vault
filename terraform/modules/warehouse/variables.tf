variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "name_suffix" {
  type = string
}

variable "dataset_suffix" {
  description = "Optional suffix for isolated BigQuery datasets"
  type        = string
  default     = ""
}

variable "artifact_bucket_name" {
  type = string
}
