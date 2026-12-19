# OpenTofu infrastructure

OpenTofu owns GCP infrastructure only. It does not run dlt, approve contracts or modify Dataform SQLX files.

The directory name, `.tf` files and `terraform` blocks remain Terraform-compatible because OpenTofu consumes the same HCL and state format. No state migration or resource-address change is part of the tool switch. Committed `.terraform.lock.hcl` files pin providers from the OpenTofu registry.

## Roots and modules

- `bootstrap/` creates the state bucket, GitHub workload-identity foundations and deployment identity. Review its roles before use.
- `examples/quickstart/` is the disposable sandbox root.
- `environments/dev/` is a persistent demonstration environment.
- `environments/ephemeral/` is intended for isolated end-to-end runs and destruction after testing.
- `modules/` contains reusable infrastructure and contract-landing modules; modules are not runnable roots.

The environment roots create project services, service accounts, BigQuery datasets, artefact storage and a Dataform repository. Cloud Run, scheduled jobs, hosted NiceGUI and Cloud SQL remain later phases. Both default to local state until the bootstrap-created GCS backend is configured.

## Quickstart

The quickstart uses local state by default, with `backend.hcl.example` showing the remote option. It uses application-default credentials rather than service-account keys and enables only the Service Usage and BigQuery APIs through `enable_apis`.

It creates only the BigQuery datasets and tables used by the demo. `sandbox_mode` defaults to true so `tofu destroy` can remove their contents.

`uv run odcs-control contracts compile` writes the gitignored `generated_contracts.auto.tfvars.json`, which feeds `modules/contract_landing`. The committed Dataform metadata is the other compiler output.

Landing tables use `lifecycle { ignore_changes = [schema] }`. OpenTofu creates the initial tables, then dlt owns physical schema evolution, including `_dlt_load_id` and `_dlt_id`. This prevents later OpenTofu runs from trying to revert dlt-managed columns.

Set `GCP_PROJECT` before `make up` or `make down`; the Make targets pass it as `project_id`. Use an uncommitted tfvars file only for optional overrides. Never commit credentials, real `terraform.tfvars` files or organisational details. See [GCP deployment](../docs/gcp-deployment.md) for execution and hardening.
