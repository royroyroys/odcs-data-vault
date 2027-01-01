# Optional GCP deployment

DuckDB is the default. Use BigQuery to run the showcase in a Google Cloud project. **Live deployment and recovery have not been verified.** Use a disposable project, review every plan and set a budget alert. [Free usage allowances](https://cloud.google.com/bigquery/pricing#free-usage-tier) do not cap your spending.

## Swapping the warehouse

`make setup` installs the `dbt-oss` 2.0.15 binary with its warehouse drivers, so no Python dbt adapters are needed. `make setup-gcp` adds the BigQuery clients for ingestion and contract checks.

| Warehouse | Sandbox target | Setup and storage | Showcase |
| --- | --- | --- | --- |
| DuckDB | `--target duckdb` (default) | `make setup`; local file at `DUCKDB_PATH`; no cloud credentials | `make demo-pass`, `make demo-fail` |
| BigQuery | `--target bigquery` | `make setup` then `make setup-gcp`; Application Default Credentials (ADC) and OpenTofu-managed datasets in `GCP_PROJECT` | `make gcp-demo-pass`, `make gcp-demo-fail` |
| Snowflake | Not implemented | No project configuration | — |
| Databricks | Not implemented | No project configuration | — |

The sandbox target sets the dlt destination, contract checks and dbt target together. The ODCS contracts and business keys are the same for every target. Switching target starts a new, empty warehouse; Landing data and vault history stay in the original one.

## Disposable sandbox

Install the [local prerequisites](local-development.md), OpenTofu 1.9+ and the Google Cloud CLI. Use an identity that can enable APIs, run BigQuery jobs and manage the sandbox datasets and tables. From the repository root:

```bash
make setup
make setup-gcp
gcloud auth application-default login
export GCP_PROJECT=your-project-id
export GCP_LOCATION=US            # default BigQuery location
export DATASET_PREFIX=odcs_demo   # default landing dataset
make gcp-up                      # review the plan before approving
```

`make gcp-up` compiles the [four registered contracts](../config/showcase.yaml) and applies the [quickstart](../terraform/examples/quickstart/main.tf). Use fresh datasets for this version, because applying over an old POS sandbox can delete its Landing tables. Keep the exported values the same until teardown. `DATASET_PREFIX` becomes `landing_dataset` in `generated_contracts.auto.tfvars.json`. With the defaults, OpenTofu creates:

- `odcs_demo` with six initial Landing tables. dlt owns later schema changes and OpenTofu ignores them.
- `odcs_demo_staging`, `odcs_demo_raw_vault` and `odcs_demo_information_marts`, which stay empty until dbt builds the models.

```bash
make gcp-demo-pass
make gcp-demo-fail
```

Both targets pass `--target bigquery` to `odcs-control sandbox run` and use the same simulated inputs as the DuckDB demo, including the JSON snapshot for store orders. To test a replay, run `make gcp-demo-pass` again before the red batch. The direct CLI examples in the [local walkthrough](demo-guide.md) use DuckDB by default.

`make gcp-demo-fail` should exit non-zero because the invalid status and excessive discount stop the pipeline before dbt. Check the output: an authentication or setup error is a different failure. Run red last, because later green rows cannot remove failed records. `make demo-reset` only deletes local DuckDB files.

### Cleanup

**Clean up even after a failed run.** Keep the quickstart's local OpenTofu state until cleanup completes. Review the destroy plan: `sandbox_mode = true` by default, so all four datasets and their contents will be removed.

```bash
make gcp-down
```

The quickstart leaves the enabled APIs and the project in place. Check the project for any remaining billable resources.

## Persistent environments

**Upgrading an existing environment?** The plan can delete the old managed transformation repository and replace its service account. Back up any work in that repository and review identity changes before you approve.

### Bootstrap

```bash
cp terraform/bootstrap/terraform.tfvars.example terraform/bootstrap/terraform.tfvars
# Edit non-secret values and review the deployment roles.
make infra-bootstrap
```

Bootstrap creates a versioned state bucket and a GitHub deployment identity with Workload Identity Federation. Check `github_repository` and the broad [deployment roles](../terraform/bootstrap/main.tf) before applying. Both environment roots use local state until you add a `backend "gcs"` block with the bootstrap bucket and a unique state prefix.

### Development

```bash
cp terraform/environments/dev/terraform.tfvars.example terraform/environments/dev/terraform.tfvars
# Edit values and review the plan before applying it.
make infra-init ENV=dev
make infra-plan ENV=dev
make infra-apply ENV=dev
```

The curated PostgreSQL pipeline uses the `retail_raw`, `staging`, `raw_vault` and `information_marts` datasets, separate from the prefixed sandbox datasets. Match the runtime location to the environment's `region` (default `australia-southeast1`). Ephemeral environments add a run-specific suffix to each dataset, so configure the runtime to match. Both environment roots can delete non-empty datasets and artefact buckets, so review any replacement or destroy plan carefully.

The [runtime identities](../terraform/modules/iam/main.tf) can run BigQuery jobs; `ingest` and `dbt` can edit data and `verify` can read it. These grants are project-wide, so use a dedicated project and restrict access to the required datasets before production. The local runner keeps using ADC until you configure it otherwise.

## Scaling beyond the sandbox

Tally & Twill Group could bring each operational system into the same BigQuery Data Vault under its own ODCS contract. The table lists production options; **none of these connectors is deployed**.

| Source or output | Production path |
| --- | --- |
| PostgreSQL checkout | Host on Cloud SQL. Use Datastream in append-only CDC mode to keep updates and deletes. |
| Shopify Plus and Store POS / OMS | Keep receipt IDs and event times to deduplicate retries and link returns to the original sale. |
| SAP S/4HANA | Use the BigQuery Connector for SAP via SLT for insert-only streaming, without direct database reads. Keep `MANDT` plus the full object key and a source-specific business key collision code (BKCC). |
| Salesforce | Evaluate Datastream for Salesforce or managed CDC such as Fivetran. Land changes append-only and keep consent and loyalty in separate Satellites per source. |
| Contract catalogue | `make docs-export` renders static HTML for people to read. For a metadata catalogue, point DataHub OSS's native `odcs` ingestion at the reviewed YAML. |

Collision codes keep two systems' customer `1001` apart, but they cannot tell you whether both records are the same person. Agree identity links, composite keys and effective dates before combining sources.

## Sandbox-to-production hardening

| Area | Sandbox | Production direction |
| --- | --- | --- |
| Credentials | Local ADC, no key files | Workload Identity Federation and short-lived tokens |
| OpenTofu state | Local quickstart state | GCS backend, KMS encryption and object versioning |
| Landing tables | Created by OpenTofu; schema changes owned by dlt | Same ownership, with deletion protection outside sandbox mode |
| Drift response | Reversible scenarios and three policies | CI checks and scheduled read-only alignment |
| CI | Credential-free checks | Ephemeral GCP tests that always clean up |

## Before production use

- Apply and validate OpenTofu against a real project, including repeat runs and recovery.
- Verify dlt authentication and contract tests with workload identity or ADC.
- Verify the dbt BigQuery target, dataset permissions and runtime identity.
- Add the Cloud Run runner, hosted UI and scheduler if needed.
- Add a hosted PostgreSQL source only if the demo must run entirely in the cloud.
- Enable deployment workflows only after their credentials, variables and cleanup have been tested.
