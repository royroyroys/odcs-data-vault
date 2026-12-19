output "service_accounts" {
  value = {
    for name, account in google_service_account.runtime : name => account.email
  }
}
