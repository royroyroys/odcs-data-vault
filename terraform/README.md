# OpenTofu infrastructure

OpenTofu owns GCP infrastructure only. It does not run dlt, approve contracts or modify Dataform SQLX files.

The directory name, `.tf` files and `terraform` configuration blocks remain Terraform-compatible because OpenTofu consumes the same HCL and state format. No state migration or resource-address change is part of the tool switch. The committed `.terraform.lock.hcl` files pin providers from the OpenTofu registry.

## Bootstrap

`bootstrap/` creates a state bucket, GitHub workload identity foundations and a deployment identity. Review the deployment roles before using this in an organisational project.

## Quickstart example

`examples/quickstart/` is the generic sandbox root: plug in a GCP project ID and go. It defaults to local state (no backend block; `backend.hcl.example` shows the remote option), relies on local application-default credentials rather than service-account keys, enables required APIs via `var.enable_apis`, and defaults `var.sandbox_mode` to true so `tofu destroy` removes table contents and the artefact bucket cleanly. Paid or credential-requiring extras stay behind opt-in booleans (`enable_hosted_dataform`, `enable_cloud_workflows`, `enable_postgres_cdc`), and the artefact bucket gets a `random_id` suffix for global uniqueness.

Landing datasets and tables come from the compiled contract: `uv run odcs-control contracts compile` writes `generated_contracts.auto.tfvars.json` (git-ignored) into the quickstart, feeding the reusable `modules/contract_landing` module.

Landing tables use `lifecycle { ignore_changes = [schema] }`: OpenTofu creates them from the compiled contract, then dlt owns physical schema evolution (including its `_dlt_load_id` and `_dlt_id` columns), so a second `make up` never diffs against dlt's evolved schema.

## Environments

- `dev` is a persistent demonstration environment.
- `ephemeral` is intended for isolated end-to-end runs and destruction after testing.

The initial environment creates project services, service accounts, BigQuery datasets, an artefact bucket and a Dataform repository. Cloud Run execution, scheduled jobs, hosted NiceGUI and optional Cloud SQL are later phases.

Both environments default to local OpenTofu state until you configure the GCS backend created by bootstrap. Set the real project ID in a local tfvars file rather than committing credentials or organisational details.
