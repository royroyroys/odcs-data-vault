# Architecture trade-offs

Why the Tally & Twill Group showcase uses Data Vault 2.0 and OpenTofu, and how a production deployment could extend the same gates. The production patterns here are proposals. The local pipeline appends to Landing, runs the ODCS gates, then builds the Raw Vault and Consumer Mart.

## Why Data Vault 2.0

Tally & Twill Group loads four platforms that reuse the same local identifiers. Shopify order `5001` and Store POS order `5001` are different orders, and SAP material `1001` is unrelated to Salesforce contact `1001`. The Raw Vault hashes each business key with a collision code (`SHOP`, `POS`, `SAP`, `SFDC`) to keep them apart.

Each source has its own Satellites, so its history is kept separately. A later SAP snapshot adds a new cost version and keeps the previous one. Adding a platform still needs reviewed contracts, mappings and, where needed, changes to `commercial_margin`. The history supports audit, but storage is not made immutable.

A team with one source, or one stable key space, may prefer a simpler staging-to-mart pattern. Data Vault 2.0 is worth the extra models when several systems share key values, history must be reconstructable and new feeds must not disrupt the Consumer Mart.

## Why OpenTofu provisions BigQuery Landing tables

On BigQuery, OpenTofu creates Landing datasets and tables from `tfvars` generated from the reviewed contracts, and dlt then owns schema changes. The persistent environment grants the ingestion identity project-wide `roles/bigquery.dataEditor`, which allows more than appending, and the quickstart uses local ADC. Before production, narrow these permissions and agree who owns DDL. Stricter separation of duties is a goal and is not yet implemented. See [runtime identities](gcp-deployment.md#development).

DuckDB needs no such split: `dlt` creates the local Landing tables and the same ODCS file governs the load. The local tests run the contracts and models on DuckDB. BigQuery SQL compiles from the shared dbt project, but live GCP provisioning, IAM and runtime behaviour have not been verified and need their own project, location and permissions.

## Production: Write-Audit-Publish

Locally, rejected rows stay in Landing and block later runs until reset, so a green batch cannot hide an earlier failure.

In production, a broken Friday batch must not hold up Saturday's clean load or overwrite Finance's published `commercial_margin`. Teams can wrap Landing and Consumer Marts in batch-scoped Write-Audit-Publish (WAP):

1. Load or build only the active `_dlt_load_id`, or a staged build of the Consumer Mart.
2. Audit that batch against the same ODCS gates used here.
3. Route failures to quarantine and leave the published tables unchanged.
4. Atomically promote a passing build.

This repository has no staging schemas, quarantine tables or atomic swaps. WAP would wrap the existing Landing halt and Consumer Mart gate.

## Shift-left ODCS versus Data Vault Raw Staging

This showcase stops contract violations at Landing, before the Raw Vault, so soft business errors such as an unmapped `captured` status or an unsplit order voucher never become Satellite history.

Classic Data Vault Raw Staging loads those rows and checks only at the Consumer Mart, which keeps the Raw Vault closer to the data as it arrived. Stopping at Landing is a shift-left choice: Monday trade meetings and financial reports never see a vault built from a batch the source team has not fixed.
