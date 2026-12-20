output "landing_dataset_id" {
  value = try(module.landing[0].dataset_id, null)
}

output "landing_table_ids" {
  value = try(module.landing[0].table_ids, {})
}

output "transform_dataset_ids" {
  value = { for name, dataset in google_bigquery_dataset.transform : name => dataset.dataset_id }
}
