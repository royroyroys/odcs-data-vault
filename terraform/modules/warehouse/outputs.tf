output "dataset_ids" {
  value = {
    for name, dataset in google_bigquery_dataset.datasets : name => dataset.dataset_id
  }
}

output "artifact_bucket_name" {
  value = google_storage_bucket.artifacts.name
}

output "dataform_repository_name" {
  value = google_dataform_repository.showcase.name
}
