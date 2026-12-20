locals {
  labels = merge({ managed_by = "odcs" }, var.labels)
}

module "project_services" {
  source = "../../modules/project_services"

  project_id = var.project_id
  services   = var.enable_apis ? var.services : []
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
  for_each = var.landing_dataset == "" ? toset([]) : toset(["staging", "raw_vault", "information_marts"])

  project    = var.project_id
  dataset_id = "${var.landing_dataset}_${each.value}"
  location   = var.region

  labels = local.labels

  delete_contents_on_destroy = var.sandbox_mode

  depends_on = [module.project_services]
}
