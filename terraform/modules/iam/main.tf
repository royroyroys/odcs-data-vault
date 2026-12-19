locals {
  identities = toset(["ingest", "dataform", "verify"])
  roles = {
    ingest   = toset(["roles/bigquery.dataEditor", "roles/bigquery.jobUser"])
    dataform = toset(["roles/bigquery.dataEditor", "roles/bigquery.jobUser"])
    verify   = toset(["roles/bigquery.dataViewer", "roles/bigquery.jobUser"])
  }
  bindings = distinct(flatten([
    for identity in local.identities : [
      for role in local.roles[identity] : {
        identity = identity
        role     = role
      }
    ]
  ]))
}

resource "google_service_account" "runtime" {
  for_each = local.identities

  account_id   = "odcs-${each.value}-${var.name_suffix}"
  display_name = "ODCS ${each.value} ${var.name_suffix}"
}

resource "google_project_iam_member" "runtime" {
  for_each = {
    for binding in local.bindings : "${binding.identity}-${binding.role}" => binding
  }

  project = var.project_id
  role    = each.value.role
  member  = "serviceAccount:${google_service_account.runtime[each.value.identity].email}"
}
