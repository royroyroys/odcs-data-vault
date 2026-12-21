# Optional GCP deployment

DuckDB is the local default. Choose BigQuery when you want to run the showcase in a Google Cloud project. **Live deployment and recovery are unverified.** Use a disposable project, review every plan, and set a budget alert. [Free usage allowances](https://cloud.google.com/bigquery/pricing#free-usage-tier) are a billing convenience. They are not a spending cap.

## Swapping the warehouse

`make setup` installs the `dbt-oss` 2.0.15 binary with its warehouse drivers. Separate Python dbt adapters are unnecessary. `make setup-gcp` adds the BigQuery clients for ingestion and contract checks.

| Warehouse | Sandbox target | Setup and storage | Showcase |
| --- | --- | --- | --- |
| DuckDB | `--target duckdb` (default) | `make setup`; local file at `DUCKDB_PATH`; cloud credentials unused | `make demo-pass`, `make demo-fail` |
| BigQuery | `--target bigquery` | `make setup` then `make setup-gcp`; Application Default Credentials (ADC) and OpenTofu-managed datasets in `GCP_PROJECT` | `make gcp-demo-pass`, `make gcp-demo-fail` |
| Snowflake | Not implemented | No project configuration | — |
| Databricks | Not implemented | No project configuration | — |

The sandbox target selects the dlt destination, contract checks, and dbt target together. The reviewed ODCS agreement and business keys stay the same. Changing destinations starts a new warehouse. Landing data and vault history stay in the original warehouse.

## Disposable sandbox

Install [local prerequisites](local-development.md), OpenTofu 1.9+, and the Google Cloud CLI. Use an identity allowed to enable APIs, manage the sandbox datasets and tables, and run BigQuery jobs. From the repository root:

```bash
make setup
make setup-gcp
gcloud auth application-default login
export GCP_PROJECT=your-project-id
export GCP_LOCATION=US            # default BigQuery location
export DATASET_PREFIX=odcs_demo   # default landing dataset
make gcp-up                      # review the plan before approving
```

`make gcp-up` compiles the [four registered agreements](../config/showcase.yaml) and applies the [quickstart](../terraform/examples/quickstart/main.tf). Use fresh datasets for this version: applying over an old POS sandbox can delete its landing tables. Keep the exported values unchanged through teardown. `DATASET_PREFIX` becomes `landing_dataset` in `generated_contracts.auto.tfvars.json`. With the defaults, OpenTofu creates:

- `odcs_demo` and six initial landing tables. dlt owns later physical schema changes. OpenTofu ignores changes to the table schemas.
- `odcs_demo_staging`, `odcs_demo_raw_vault`, and `odcs_demo_information_marts`. dbt builds models in the selected warehouse. Creating a dataset leaves it empty until dbt runs.

```bash
make gcp-demo-pass
make gcp-demo-fail
```

Both Make targets pass `--target bigquery` to `odcs-control sandbox run`. They use the same simulated inputs as the DuckDB demo, including the JSON snapshot for store orders. For a replay, repeat `make gcp-demo-pass` before running red. The direct CLI examples in the [local walkthrough](demo-guide.md) default to DuckDB.

Expect `make gcp-demo-fail` to exit non-zero. Confirm that the invalid status and excessive discount stop the pipeline before dbt. An authentication or setup error is a different failure. Run red last, because appending green rows cannot remove failed records. `make demo-reset` affects only local DuckDB files.

### Cleanup

**Clean up even after a failed run.** Keep the quickstart's local OpenTofu state until cleanup completes. Review the destroy plan: `sandbox_mode = true` by default, so all four datasets and their contents will be removed.

```bash
make gcp-down
```

The quickstart leaves enabled APIs and the project in place. Check the project for remaining billable resources.

## Persistent environments

**Upgrading an existing environment?** The plan can delete the previous managed transformation repository and replace its service account. Back up any work in that repository and review identity changes before approving the plan.

### Bootstrap

```bash
cp terraform/bootstrap/terraform.tfvars.example terraform/bootstrap/terraform.tfvars
# Edit non-secret values and review the deployment roles.
make infra-bootstrap
```

Bootstrap creates a versioned state bucket and a GitHub deployment identity with Workload Identity Federation. Check `github_repository` and the broad [deployment roles](../terraform/bootstrap/main.tf) before applying. Configure a `backend "gcs"` block in each environment using the bootstrap bucket and a unique state prefix. Both environment roots otherwise default to local state.

### Development

```bash
cp terraform/environments/dev/terraform.tfvars.example terraform/environments/dev/terraform.tfvars
# Edit values and review the plan before applying it.
make infra-init ENV=dev
make infra-plan ENV=dev
make infra-apply ENV=dev
```

The curated PostgreSQL pipeline uses `retail_raw`, `staging`, `raw_vault`, and `information_marts`. These are separate from the prefixed multi-source sandbox datasets. Match the runtime location to the environment's `region` (default `australia-southeast1`). Ephemeral environments append a run-specific suffix to each dataset; configure the runtime to match. Both environment roots allow deletion of non-empty datasets and artefact buckets. Review any replacement or destroy plan carefully.

The [runtime identities](../terraform/modules/iam/main.tf) can run BigQuery jobs. `ingest` and `dbt` can edit data, and `verify` can read it. These grants are project-wide. Use a dedicated project and restrict access to the required datasets before production. Provisioning identities leaves the local runner on ADC until you change that configuration.

## Scaling beyond the sandbox

Tally & Twill Group can bring each operational store into the same BigQuery Data Vault under its own ODCS agreement. These are production options. **They are not deployed connectors.**

| Source or output | Production path |
| --- | --- |
| PostgreSQL checkout | Host on Cloud SQL. Use Datastream in append-only CDC mode to retain updates and deletes. |
| Shopify Plus and Store POS / OMS | Keep receipt IDs and event times to deduplicate retries and link returns to the original sale. |
| SAP S/4HANA | Use the BigQuery Connector for SAP via SLT for insert-only streaming. Direct database reads are outside this design. Preserve `MANDT` plus the full object key and a source-specific business key collision code (BKCC). |
| Salesforce | Evaluate Datastream for Salesforce or managed CDC such as Fivetran. Land changes append-only and keep consent and loyalty in source-split Satellites. |
| Contract catalogue | `make docs-export` renders static HTML for readers. Point DataHub OSS's native `odcs` ingestion at the reviewed YAML. The HTML export is for people reading the catalogue. |

Different collision codes keep two systems' customer `1001` distinct. They do not prove that the records identify the same person. Agree on identity links, composite keys, and effective dates before combining sources.

## Sandbox-to-production hardening

| Area | Sandbox | Production direction |
| --- | --- | --- |
| Credentials | Local ADC, no key files | Workload Identity Federation and short-lived tokens |
| OpenTofu state | Local quickstart state | GCS backend, KMS encryption, and object versioning |
| Landing tables | OpenTofu creation, dlt-owned schema evolution | Same ownership, with deletion protection outside sandbox mode |
| Drift response | Reversible scenarios and three policies | CI checks and scheduled read-only alignment |
| CI | Credential-free checks | Ephemeral GCP tests with always-destroy cleanup |

## Before production use

- Apply and validate OpenTofu against a real project, including repeat runs and recovery.
- Verify dlt authentication and contract tests with workload identity or ADC.
- Verify the dbt BigQuery target, dataset permissions, and runtime identity.
- Add the Cloud Run runner, hosted UI, and scheduler if required.
- Add a hosted PostgreSQL source only if the demo must be fully cloud-hosted.
- Enable deployment workflows only after their credentials, variables, and cleanup have been tested.
