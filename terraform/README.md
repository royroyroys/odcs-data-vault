# OpenTofu infrastructure

OpenTofu is optional and provisions GCP infrastructure only; local DuckDB runs need no cloud resources. OpenTofu creates the cloud objects, while loading, dbt builds and contract checks happen in the pipeline.

Committed `.terraform.lock.hcl` files pin providers from the OpenTofu registry.

## Roots and modules

- `bootstrap/` creates the state bucket, GitHub workload-identity foundations and deployment identity. Review its roles before use.
- `examples/quickstart/` is the disposable sandbox root.
- `environments/dev/` is a persistent demo environment.
- `environments/ephemeral/` is for isolated end-to-end runs that are destroyed after testing.
- `modules/` holds reusable infrastructure and contract-landing modules. The roots call them; you do not apply them directly.

The environment roots enable project services and create runtime service accounts, BigQuery datasets and an artefact bucket. The curated PostgreSQL pipeline uses `retail_raw`, `staging`, `raw_vault` and `information_marts`. The ephemeral root adds a run suffix to each dataset. Both roots use local state until you configure a GCS backend.

## Quickstart

The quickstart uses local state and Application Default Credentials. By default it enables only the Service Usage and BigQuery APIs; set `enable_apis = false` if they are already enabled.

To inspect the inputs without provisioning anything, run `uv run odcs-control contracts compile` from the repository root. The four source contracts in the [registry](../config/showcase.yaml) supply six Landing tables in the gitignored `terraform/examples/quickstart/generated_contracts.auto.tfvars.json`.

`make gcp-up` compiles those inputs and runs OpenTofu. `landing_dataset` (`DATASET_PREFIX`, default `odcs_demo`) and `landing_tables` feed `modules/contract_landing`. The quickstart also creates empty `<landing_dataset>_staging`, `<landing_dataset>_raw_vault` and `<landing_dataset>_information_marts` datasets, and dbt builds the models in them.

Landing tables use `lifecycle { ignore_changes = [schema] }`. OpenTofu creates the initial tables and dlt then owns schema changes, including `_dlt_load_id` and `_dlt_id`, so later OpenTofu runs leave those columns in place.

Keep the same `GCP_PROJECT`, `GCP_LOCATION` (default `US`), `DATASET_PREFIX` and state until `make gcp-down`. With `sandbox_mode = true` (the default), destroy removes all four datasets and their contents. Keep credentials, real `terraform.tfvars` files and state out of commits. See [GCP deployment](../docs/gcp-deployment.md) for setup, teardown and hardening.
