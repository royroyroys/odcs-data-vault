locals {
  labels = merge({ managed_by = "odcs" }, var.labels)
}

resource "google_bigquery_dataset" "landing" {
  project    = var.project_id
  dataset_id = var.dataset_id
  location   = var.region

  labels = local.labels

  delete_contents_on_destroy = var.sandbox_mode
}

resource "google_bigquery_table" "landing" {
  for_each = var.tables

  project    = var.project_id
  dataset_id = google_bigquery_dataset.landing.dataset_id
  table_id   = each.key

  description         = each.value.description
  labels              = merge(local.labels, each.value.labels)
  schema              = jsonencode(each.value.schema)
  deletion_protection = !var.sandbox_mode

  # OpenTofu creates the table from the compiled contract; dlt then owns
  # physical schema evolution (it appends _dlt_load_id, _dlt_id and any
  # contract-approved new columns). Without this, a second `make gcp-up` would
  # diff against dlt's evolved schema and try to revert it.
  lifecycle {
    ignore_changes = [schema]
  }
}
