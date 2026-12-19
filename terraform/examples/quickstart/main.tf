locals {
  labels = merge({ managed_by = "odcs" }, var.labels)
  services = concat(
    var.services,
    var.enable_cloud_workflows ? ["workflows.googleapis.com"] : [],
    var.enable_postgres_cdc ? ["datastream.googleapis.com"] : [],
  )
}

module "project_services" {
  source = "../../modules/project_services"

  project_id = var.project_id
  services   = var.enable_apis ? local.services : []
}

resource "random_id" "artifacts" {
  byte_length = 4
}

resource "google_storage_bucket" "artifacts" {
  name     = "${var.project_id}-odcs-artifacts-${random_id.artifacts.hex}"
  project  = var.project_id
  location = var.region

  labels = local.labels

  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = var.sandbox_mode

  versioning {
    enabled = true
  }

  depends_on = [module.project_services]
}

module "landing" {
  count  = var.landing_dataset == "" ? 0 : 1
  source = "../../modules/contract_landing"

  project_id   = var.project_id
  region       = var.region
  dataset_id   = var.landing_dataset
  tables       = var.landing_tables
  sandbox_mode = var.sandbox_mode
  labels       = var.labels

  depends_on = [module.project_services]
}

resource "google_bigquery_dataset" "transform" {
  for_each = var.landing_dataset == "" ? toset([]) : toset(["staging", "raw_vault"])

  project    = var.project_id
  dataset_id = "${var.landing_dataset}_${each.value}"
  location   = var.region

  labels = local.labels

  delete_contents_on_destroy = var.sandbox_mode

  depends_on = [module.project_services]
}

resource "google_dataform_repository" "hosted" {
  count = var.enable_hosted_dataform ? 1 : 0

  project = var.project_id
  region  = var.region
  name    = "odcs-sandbox"

  depends_on = [module.project_services]
}

resource "google_workflows_workflow" "orchestration" {
  count = var.enable_cloud_workflows ? 1 : 0

  project     = var.project_id
  region      = var.region
  name        = "odcs-sandbox-orchestration"
  description = "Minimal placeholder workflow for the opt-in orchestration example"

  source_contents = <<-EOT
    main:
      steps:
        - init:
            assign:
              - result: "ok"
        - done:
            return: $${result}
  EOT

  depends_on = [module.project_services]
}
