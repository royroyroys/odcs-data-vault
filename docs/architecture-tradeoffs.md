# Architecture trade-offs

This note records why the Tally & Twill Group showcase uses Data Vault 2.0 and OpenTofu, and how a production deployment can scale the same gates. It is documentation only. The local pipeline still appends to Landing, gates with ODCS, then builds Raw Vault and the Consumer Mart.

## Why Data Vault 2.0 (Raw Vault) here

Tally & Twill Group lands four platforms that reuse the same local identifiers. Shopify order `5001` is not Store POS order `5001`. SAP material `1001` is not Salesforce contact `1001`. The Raw Vault hashes each business key with a collision code (`SHOP`, `POS`, `SAP`, `SFDC`) so those keys stay isolated.

Source-split Satellites retain source-specific history. In the current model, a later SAP snapshot adds a cost version rather than overwriting the previous one. Adding a platform still requires reviewed contracts, mappings and, where needed, changes to `commercial_margin`. The history supports audit, but the showcase does not enforce immutable storage.

A single-source team, or a smaller estate with one stable key space, may prefer a simpler staging-to-mart pattern. Data Vault 2.0 earns its keep when several systems collide, history must stay reconstructable, and new feeds should not destabilise the Consumer Mart.

## Why OpenTofu provisions BigQuery Landing tables

On BigQuery, OpenTofu creates Landing datasets and tables from reviewed ODCS-derived `tfvars`; dlt owns later physical schema evolution. The persistent environment currently grants the ingestion identity project-wide `roles/bigquery.dataEditor`, not append-only access, and the quickstart uses local ADC. Before production, scope permissions and agree on DDL ownership; a stricter separation of duties is a design goal, not an implemented guarantee. See [runtime identities](gcp-deployment.md#development).

DuckDB does not need that split. `dlt` can create the local Landing tables, and the same ODCS file still governs the load. The local tests exercise the contracts and models on DuckDB. BigQuery SQL compiles from the shared dbt project, but live GCP provisioning, IAM, and runtime behaviour remain unverified and need their own project, location, and permissions.

## Production scaling: Write-Audit-Publish versus local Landing halt

The local showcase leaves rejected rows in Landing and blocks later runs until reset. A second green batch cannot hide an earlier failure, which keeps the demo honest.

In production, a broken Friday batch must not wedge Saturday's clean load, and it must not overwrite Finance's published `commercial_margin`. Teams can wrap Landing and Consumer Marts in batch-scoped Write-Audit-Publish (WAP):

1. Load or build only the active `_dlt_load_id`, or a staged build of the Consumer Mart.
2. Audit that batch against the same ODCS gates used here.
3. Route failures to quarantine and leave the published tables unchanged.
4. Atomically promote a passing build.

This repository does not implement staging schemas, quarantine tables, or atomic swaps. WAP is the production scaling pattern around the existing Landing halt and Consumer Mart gate.

## Shift-left ODCS versus strict Data Vault Raw Staging

This showcase stops contract violations at Landing, before Raw Vault. Soft business errors such as an unmapped `captured` status or an unsplit order voucher never become Satellite history.

Classic Data Vault Raw Staging can load those rows and gate only at the Consumer Mart. That keeps Raw Vault closer to "as landed" history. Halting at Landing is an intentional shift-left ODCS choice: Monday trade meetings and financial reports never see a vault built from a batch the source team has not repaired.
