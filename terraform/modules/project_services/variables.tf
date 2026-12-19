variable "project_id" {
  type = string
}

variable "services" {
  type = list(string)
  default = [
    "bigquery.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "dataform.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "storage.googleapis.com",
  ]
}
