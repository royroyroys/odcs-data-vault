output "artifact_bucket_name" {
  value = google_storage_bucket.artifacts.name
}

output "landing_dataset_id" {
  value = try(module.landing[0].dataset_id, null)
}

output "landing_table_ids" {
  value = try(module.landing[0].table_ids, {})
}

output "enabled_services" {
  value = var.enable_apis ? local.services : []
}
