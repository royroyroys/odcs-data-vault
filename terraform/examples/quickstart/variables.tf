variable "project_id" {
  description = "Your GCP project ID. The only required variable."
  type        = string
}

variable "region" {
  description = "BigQuery location; matches the contract's GCP_LOCATION default"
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
    "serviceusage.googleapis.com",
  ]
}

variable "sandbox_mode" {
  description = "When true, tofu destroy removes all contents and nothing is deletion protected"
  type        = bool
  default     = true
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
