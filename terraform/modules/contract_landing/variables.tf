variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "dataset_id" {
  description = "Landing dataset for contract-governed raw tables"
  type        = string
}

variable "tables" {
  description = "Landing tables keyed by table name, as compiled from ODCS contracts"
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

variable "sandbox_mode" {
  description = "When true, destroy removes table contents and tables are not deletion protected"
  type        = bool
  default     = true
}

variable "labels" {
  description = "Extra labels merged onto every created resource"
  type        = map(string)
  default     = {}
}
