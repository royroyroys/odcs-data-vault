# GCP deployment

**Live deployment and recovery are unverified.** Use a disposable project, review every plan and set a budget alert. [Free usage allowances](https://cloud.google.com/bigquery/pricing#free-usage-tier) are not a spending cap.

## Disposable sandbox

**First-load limitation:** the [quickstart](../terraform/examples/quickstart/main.tf) creates the vault dataset, not its tables. The [generated SQL](../dataform/definitions/generated/sandbox.js) checks those tables for existing rows even on the first run, so `make demo-pass` can fail on an empty vault. Use the [local preview](../README.md#try-it-locally) to explore the contract without provisioning anything.

Complete the [full setup](local-development.md#full-setup) and install the Google Cloud CLI. The samples have fixed dates: set `updated_at` in both [green](../sample_data/green/orders.json) and [red](../sample_data/red/orders.json) orders to recent UTC timestamps before loading, or the 24-hour freshness check can fail independently of the sale values.

`make up` and `make down` pass `GCP_PROJECT` to OpenTofu as `project_id`. `GCP_LOCATION` defaults to `US` and must match the quickstart region. The showcase also accepts `DATASET_PREFIX` and `ENV` overrides.

```bash
gcloud auth application-default login
export GCP_PROJECT=your-project-id
make up         # Compile the showcase contract and apply the quickstart
```

Follow the [trading week walkthrough](demo-guide.md) for the initial load, replay, loyalty change and failed contract check. Run the red batch last: appending green rows cannot remove failed records.

### Cleanup

**Clean up even after a failed run.** The quickstart defaults to local OpenTofu state, application-default credentials and `sandbox_mode = true`. Review the destroy plan for the landing, staging and vault datasets and their contents.

```bash
make down
```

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

## Scaling beyond the sandbox

Tally & Twill Group can bring each operational store into the same BigQuery Data Vault under its own ODCS agreement. These are production options, **not deployed connectors**.

| Source or output | Production path |
| --- | --- |
| PostgreSQL checkout | Host on Cloud SQL. Use Datastream in append-only CDC mode to retain updates and deletes. |
| Store POS and returns | Keep receipt IDs and event times to deduplicate retries and link returns to the original sale. |
| SAP S/4HANA | Use the BigQuery Connector for SAP via SLT for insert-only streaming, not direct database reads. Preserve `MANDT` plus the full object key and a source-specific business key collision code (BKCC). |
| Salesforce | Evaluate Datastream for Salesforce or managed CDC such as Fivetran. Land changes append-only and keep consent and loyalty in source-split Satellites. |
| Contract catalogue | `make docs-export` renders static HTML for readers. Point DataHub OSS's native `odcs` ingestion at the reviewed YAML, not the HTML. |

The [sandbox](../dataform/includes/datavault.js) hashes a business key and its collision code with SHA256. Different codes keep two systems' customer `1001` distinct; they do not prove the records identify the same person. Agree on identity links, composite keys and effective dates before combining sources.

## Sandbox-to-production hardening

| Area | Sandbox | Production direction |
| --- | --- | --- |
| Credentials | Local ADC, no key files | Workload Identity Federation and short-lived tokens |
| OpenTofu state | Local quickstart state | GCS backend, KMS encryption and object versioning |
| Landing tables | OpenTofu creation, dlt-owned schema evolution | Same ownership, with deletion protection outside sandbox mode |
| Drift response | Reversible scenarios and three policies | CI checks and scheduled read-only alignment |
| CI | Credential-free checks | Ephemeral GCP tests with always-destroy cleanup |

## Before production use

- Apply and validate OpenTofu against a real project, including repeat runs and recovery.
- Verify dlt authentication and contract tests with workload identity or ADC.
- Configure the Dataform repository connection and runtime identity.
- Add the Cloud Run runner, hosted UI and scheduler if required.
- Add a hosted PostgreSQL source only if the demo must be fully cloud-hosted.
- Enable deployment workflows only after their credentials, variables and cleanup have been tested.
