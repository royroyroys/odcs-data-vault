output "dataset_id" {
  value = google_bigquery_dataset.landing.dataset_id
}

output "table_ids" {
  value = { for name, table in google_bigquery_table.landing : name => table.table_id }
}
