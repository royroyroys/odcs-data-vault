# OpenTofu infrastructure

OpenTofu is optional. It provisions GCP infrastructure only. Local DuckDB runs need no cloud resources. The pipeline runs dlt and the `dbt-oss` binary. OpenTofu creates cloud objects. dlt, dbt, and contract approval happen in the pipeline.

Committed `.terraform.lock.hcl` files pin providers from the OpenTofu registry.

## Roots and modules

- `bootstrap/` creates the state bucket, GitHub workload-identity foundations, and deployment identity. Review its roles before use.
- `examples/quickstart/` is the disposable sandbox root.
- `environments/dev/` is a persistent demonstration environment.
- `environments/ephemeral/` is intended for isolated end-to-end runs and destruction after testing.
- `modules/` contains reusable infrastructure and contract-landing modules. Modules are building blocks. They are not runnable roots.

The environment roots enable project services and create runtime service accounts, BigQuery datasets, and an artefact bucket. The curated PostgreSQL pipeline uses `retail_raw`, `staging`, `raw_vault`, and `information_marts`. The ephemeral root appends a run suffix to each dataset. Both roots default to local state until a GCS backend is configured.

## Quickstart

The quickstart defaults to local state and application-default credentials. It enables only the Service Usage and BigQuery APIs by default. Set `enable_apis = false` if they are already enabled.

To inspect the inputs without provisioning anything, run `uv run odcs-control contracts compile` from the repository root. The four source agreements in the [registry](../config/showcase.yaml) supply six landing tables in the gitignored `terraform/examples/quickstart/generated_contracts.auto.tfvars.json`.

`make gcp-up` compiles those inputs and runs OpenTofu. `landing_dataset` (`DATASET_PREFIX`, default `odcs_demo`) and `landing_tables` feed `modules/contract_landing`. The quickstart also creates `<landing_dataset>_staging`, `<landing_dataset>_raw_vault`, and `<landing_dataset>_information_marts`. dbt creates the transformation models. OpenTofu creates the empty datasets.

Landing tables use `lifecycle { ignore_changes = [schema] }`. OpenTofu creates the initial tables, then dlt owns physical schema evolution, including `_dlt_load_id` and `_dlt_id`. Later OpenTofu runs therefore leave dlt-managed columns in place.

Keep the same `GCP_PROJECT`, `GCP_LOCATION` (default `US`), `DATASET_PREFIX`, and state through `make gcp-down`. With `sandbox_mode = true` (the default), destroy removes all four datasets and their contents. Keep credentials, real `terraform.tfvars` files, and state out of commits. See [GCP deployment](../docs/gcp-deployment.md) for setup, teardown, and hardening.
