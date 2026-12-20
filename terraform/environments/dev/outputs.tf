output "dataset_ids" {
  value = module.warehouse.dataset_ids
}

output "artifact_bucket_name" {
  value = module.warehouse.artifact_bucket_name
}

output "service_accounts" {
  value = module.iam.service_accounts
}
