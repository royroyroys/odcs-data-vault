# OpenTofu infrastructure

OpenTofu owns GCP infrastructure only. It does not run dlt, approve contracts or modify Dataform SQLX files.

The directory name, `.tf` files and `terraform` configuration blocks remain Terraform-compatible because OpenTofu consumes the same HCL and state format. No state migration or resource-address change is part of the tool switch. The committed `.terraform.lock.hcl` files pin providers from the OpenTofu registry.

## Bootstrap

`bootstrap/` creates a state bucket, GitHub workload identity foundations and a deployment identity. Review the deployment roles before using this in an organisational project.

## Environments

- `dev` is a persistent demonstration environment.
- `ephemeral` is intended for isolated end-to-end runs and destruction after testing.

The initial environment creates project services, service accounts, BigQuery datasets, an artefact bucket and a Dataform repository. Cloud Run execution, scheduled jobs, hosted NiceGUI and optional Cloud SQL are later phases.

Both environments default to local OpenTofu state until you configure the GCS backend created by bootstrap. Set the real project ID in a local tfvars file rather than committing credentials or organisational details.
