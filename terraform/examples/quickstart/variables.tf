variable "project_id" {
  description = "Your GCP project ID. The only required variable."
  type        = string
}

variable "region" {
  description = "BigQuery and bucket location; matches the contract's GCP_LOCATION default"
  type        = string
  default     = "US"
}

variable "labels" {
  description = "Extra labels merged onto every created resource"
  type        = map(string)
  default     = {}
}

variable "enable_apis" {
  description = "Enable the Google Cloud APIs the sandbox needs"
  type        = bool
  default     = true
}

variable "services" {
  description = "APIs enabled when enable_apis is true"
  type        = list(string)
  default = [
    "bigquery.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "datacatalog.googleapis.com",
    "dataform.googleapis.com",
    "storage.googleapis.com",
  ]
}

variable "sandbox_mode" {
  description = "When true, tofu destroy removes all contents and nothing is deletion protected"
  type        = bool
  default     = true
}

variable "enable_hosted_dataform" {
  description = "Opt in to a hosted Dataform repository (not required for local CLI runs)"
  type        = bool
  default     = false
}

variable "enable_cloud_workflows" {
  description = "Opt in to a minimal Cloud Workflows orchestration example"
  type        = bool
  default     = false
}

variable "enable_postgres_cdc" {
  description = "Opt in to the Datastream API for Postgres CDC (connection profiles need credentials and are not created)"
  type        = bool
  default     = false
}

variable "landing_dataset" {
  description = "Landing dataset for contract-compiled raw tables (set by generated_contracts.auto.tfvars.json)"
  type        = string
  default     = ""
}

variable "landing_tables" {
  description = "Landing tables keyed by name (set by generated_contracts.auto.tfvars.json)"
  type = map(object({
    description = string
    schema = list(object({
      name        = string
      type        = string
      mode        = string
      description = optional(string)
    }))
    labels = map(string)
  }))
  default = {}
}
