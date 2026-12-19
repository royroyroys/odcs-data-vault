output "landing_dataset_id" {
  value = try(module.landing[0].dataset_id, null)
}

output "landing_table_ids" {
  value = try(module.landing[0].table_ids, {})
}
