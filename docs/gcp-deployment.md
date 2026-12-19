# GCP deployment

Offline compilation and validation pass, but no complete live GCP deployment is claimed yet. Prove the sandbox and recovery paths in a disposable project before presenting the repository as production-ready.

## Disposable sandbox

Follow the [sandbox quickstart](../README.md#2-disposable-gcp-sandbox) for the command sequence.

The quickstart defaults to local OpenTofu state, application-default credentials and `sandbox_mode = true`. It creates only the BigQuery landing, staging and vault resources used by the demo, all removable during cleanup.

`make up` and `make down` pass `GCP_PROJECT` to OpenTofu as `project_id`. `GCP_LOCATION` defaults to `US` and must match the quickstart region. The showcase contract also accepts `DATASET_PREFIX` and `ENV` overrides. Copy `terraform.tfvars.example` only for optional, non-secret overrides.

The sandbox runner writes `dataform/.df-credentials.json`, which is gitignored, and updates `dataform/workflow_settings.yaml` with the selected project and location. It then runs fully qualified generated sandbox actions only. Restore the tracked settings placeholder after the demo if needed:

```bash
git checkout -- dataform/workflow_settings.yaml
```

Landing loads are append-only. Hubs do not gain duplicate business keys, and satellites add rows only when hashdiffs change. Red payloads remain in landing when the contract gate fails; `make down` removes the quickstart resources.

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
