variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "australia-southeast1"
}

variable "name_suffix" {
  type    = string
  default = "dev"
}

variable "dataset_suffix" {
  type    = string
  default = ""
}

variable "artifact_bucket_name" {
  type = string
}
