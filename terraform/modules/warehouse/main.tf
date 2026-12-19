locals {
  datasets = toset(["retail_raw", "raw_vault", "information_marts"])
}

resource "google_bigquery_dataset" "datasets" {
  for_each = local.datasets

  project    = var.project_id
  dataset_id = var.dataset_suffix == "" ? each.value : "${each.value}_${var.dataset_suffix}"
  location   = var.region

  delete_contents_on_destroy = true
}

resource "google_storage_bucket" "artifacts" {
  name                        = var.artifact_bucket_name
  project                     = var.project_id
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true

  versioning {
    enabled = true
  }
}

resource "google_dataform_repository" "showcase" {
  project = var.project_id
  region  = var.region
  name    = "odcs-data-vault-${var.name_suffix}"

  lifecycle {
    prevent_destroy = false
  }
}
