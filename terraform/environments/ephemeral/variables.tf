variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "australia-southeast1"
}

variable "name_suffix" {
  description = "Unique suffix derived from the CI run"
  type        = string
}

variable "artifact_bucket_name" {
  type = string
}
