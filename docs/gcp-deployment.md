# GCP deployment

**Live deployment and recovery are unverified.** Use a disposable project, review every plan and set a budget alert. [Free usage allowances](https://cloud.google.com/bigquery/pricing#free-usage-tier) are not a spending cap.

## Disposable sandbox

Complete the [full setup](local-development.md#full-setup) and install the Google Cloud CLI. The samples have fixed dates: set `updated_at` in both [green](../sample_data/green/orders.json) and [red](../sample_data/red/orders.json) orders to recent UTC timestamps before loading, or the 24-hour freshness check can fail independently of the sale values.

```bash
gcloud auth application-default login
export GCP_PROJECT=your-project-id
make up         # Compile the showcase contract and apply the quickstart
make demo-pass  # Append green rows, test landing, then run generated vault models
make demo-fail  # Append red rows; inspect contract_test and halted in the output
```

Check that the red run reports a data violation **and** no `dataform_run`. A setup or authentication error is not a successful demo.

**Clean up even after a failed run.** Landing is append-only: loading green rows again does not remove the red ones.

```bash
make down
```

The quickstart defaults to local OpenTofu state, application-default credentials and `sandbox_mode = true`. It creates only the BigQuery landing, staging and vault resources used by the demo, all removable during cleanup.

`make up` and `make down` pass `GCP_PROJECT` to OpenTofu as `project_id`. `GCP_LOCATION` defaults to `US` and must match the quickstart region. The showcase contract also accepts `DATASET_PREFIX` and `ENV` overrides. Copy `terraform.tfvars.example` only for optional, non-secret overrides.

The runner writes the gitignored `dataform/.df-credentials.json` and updates the project and location in `dataform/workflow_settings.yaml`. Review the diff and restore only demo changes:

```bash
git diff -- dataform sample_data
git restore -p -- dataform/workflow_settings.yaml dataform/includes/contracts.json sample_data
```

## Persistent environments

### Bootstrap

```bash
cp terraform/bootstrap/terraform.tfvars.example terraform/bootstrap/terraform.tfvars
# Edit non-secret values and review the deployment roles.
make infra-bootstrap
```

Configure the environment backend from the bootstrap outputs. Both environment roots otherwise default to local state.

### Development

```bash
cp terraform/environments/dev/terraform.tfvars.example terraform/environments/dev/terraform.tfvars
# Edit values and review the plan before applying it.
make infra-init ENV=dev
make infra-plan ENV=dev
make infra-apply ENV=dev
```

The persistent environment aligns dataset names with Dataform and ODCS: `retail_raw`, `raw_vault` and `information_marts`. Ephemeral environments append a run-specific suffix. Destroy resources only after reviewing the intended plan and impact.

## Sandbox-to-production hardening

The contract pattern stays the same while the infrastructure hardens.

| Area | Sandbox | Production direction |
| --- | --- | --- |
| Sources | PostgreSQL fixture and JSON payloads | Datastream CDC, BigQuery Connector for SAP insert-only SLT, or Salesforce bulk loads |
| Credentials | Local ADC, no key files | Workload Identity Federation and short-lived tokens |
| OpenTofu state | Local quickstart state | GCS backend, KMS encryption and object versioning |
| Landing tables | OpenTofu creation, dlt-owned schema evolution | Same ownership, with deletion protection outside sandbox mode |
| Drift response | Reversible scenarios and three policies | CI checks and scheduled read-only alignment |
| Metadata | Local static HTML catalog | Published catalog and optional DataHub ingestion |
| CI | Credential-free checks | Ephemeral GCP tests with always-destroy cleanup |

## Before production use

- Apply and validate OpenTofu against a real project, including repeat runs and recovery.
- Verify dlt authentication and contract tests with workload identity or ADC.
- Configure the Dataform repository connection and runtime identity.
- Add the Cloud Run runner, hosted UI and scheduler if required.
- Add a hosted PostgreSQL source only if the demo must be fully cloud-hosted.
- Enable deployment workflows only after their credentials, variables and cleanup have been tested.
