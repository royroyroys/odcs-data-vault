# Architecture trade-offs

This note records why the Tally & Twill Group showcase uses Data Vault 2.0 and OpenTofu, and how a production deployment can scale the same gates. It is documentation only. The local pipeline still appends to Landing, gates with ODCS, then builds Raw Vault and the Consumer Mart.

## Why Data Vault 2.0 (Raw Vault) here

Tally & Twill Group lands four platforms that reuse the same local identifiers. Shopify order `5001` is not Store POS order `5001`. SAP material `1001` is not Salesforce contact `1001`. The Raw Vault hashes each business key with a collision code (`SHOP`, `POS`, `SAP`, `SFDC`) so those keys stay isolated.

A new platform or sister brand can land in its own source-split Satellite without rewriting `commercial_margin`. Landed COGS stay as immutable history: a later SAP snapshot adds a version rather than overwriting the cost Finance already used. That audit trail is the point of the Raw Vault here.

A single-source team, or a smaller estate with one stable key space, may prefer a simpler staging-to-mart pattern. Data Vault 2.0 earns its keep when several systems collide, history must stay reconstructable, and new feeds should not destabilise the Consumer Mart.

## Why OpenTofu provisions BigQuery Landing tables

On BigQuery, OpenTofu creates Landing datasets and tables from reviewed ODCS-derived `tfvars`. Platform teams own DDL, datasets, and IAM. Ingestion loaders hold append permission only. That split matches regulated separation of duties: a loader cannot invent a Finance table, and a table change stays a reviewed infrastructure change.

DuckDB does not need that split. `dlt` can create the local Landing tables, and the same ODCS file still governs the load. BigQuery SQL compiles from the shared dbt project, but live GCP provisioning, IAM, and runtime behaviour remain environment-specific. DuckDB proves the contracts and models locally; BigQuery still needs its own project, location, and permissions.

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
