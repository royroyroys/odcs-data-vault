output "state_bucket_name" {
  value = google_storage_bucket.terraform_state.name
}

output "workload_identity_provider" {
  value = google_iam_workload_identity_pool_provider.github.name
}

output "deployment_service_account" {
  value = google_service_account.github_deploy.email
}
