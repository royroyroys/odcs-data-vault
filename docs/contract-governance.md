# Contract governance

Who owns each contract, how the pipeline reads it and how to change it safely.

## Current contracts

The [contract index](../contracts/) lists the owners of the simulated commerce, ERP and CRM sources, the separate checkout exercise and both reporting marts.

## Ingestion settings in ODCS

Ingestion settings live in standard ODCS `customProperties`. Pipeline code and dlt configuration stay out of the contract.

| Scope | Property | Meaning |
| --- | --- | --- |
| Schema object | `ingestion.writeDisposition` | `append` or `merge`; defaults to `append`. Data Vault Landing requires `append`. Destructive `replace` is rejected. |
| Schema object | `ingestion.driftPolicy` | Required for dlt projection. Must name a file under `config/policies/`. |
| Schema object | `ingestion.cursorColumn` | Optional incremental cursor. Must reference a declared property. |
| Property | `ingestion.driftOverride` | `freeze` pins the property's projected type. Business keys always have frozen types. |
| Schema object | `dv.hub`, `dv.satellite`, `dv.link`, `dv.recordSource` | Data Vault mappings for the compiler. Hub, Satellite and record source are required; Link is optional. `dv.recordSource` also supplies the business key collision code. |
| Schema object | `dv.hubKey` | Optional Hub key when the observation grain differs from the Hub, for example SKU for a SKU/centre cost. The primary key still defines Satellite history. |
| Schema object | `dv.relatedHub`, `dv.relatedKey` | A second Hub and local key column for `dv.link`. With a separate Hub key, the Link also includes the source observation ID. |
| Schema object | `dv.descriptorSatellite`, `dv.descriptorColumn` | Extra source-specific history for one Hub attribute that repeats across many receipts, for example a product name. |

`contracts lint` runs datacontract-cli's ODCS schema validation and strict Pydantic validation. Unknown or misspelt `ingestion.*` and `dv.*` keys, invalid values and missing Data Vault mappings fail with the file, object and property named. Other extension namespaces are allowed.

Compilation and dlt loading read the contract the same way, in one direction. The projection produces in-memory resource names, write dispositions, central schema contracts, column hints and optional incremental settings. The adapter also seeds dlt's in-memory schema with the reviewed tables, so `tables: freeze` still allows their first load while uncontracted tables stay frozen. Inferred dlt schemas are never written back to ODCS. The headless domain does not import dlt or NiceGUI; only the dlt adapter applies resource hints.

In the curated pipeline, `--policy` must match the reviewed `ingestion.driftPolicy`, so the CLI and ODCS always agree. Scenario commands choose their own `--policy` because they only evaluate reversible drift.

## Change process

1. Run a drift scan or create a contract-change issue.
2. Identify the impact on consumers and the Data Vault.
3. Update `contract.odcs.yaml` and its changelog. If source bindings change, update the [registry](../config/README.md) too. Run `uv run odcs-control contracts compile` and review the generated model and test changes with the contract.
4. For each existing contract you changed, check compatibility against the base branch. Use the ODCS `name` from the [contract index](../contracts/README.md); the directory name is only a folder label.

   ```bash
   uv run odcs-control contracts changelog --contract retail_source --against origin/main
   uv run odcs-control contracts breaking --contract retail_source --against origin/main
   ```

5. Run lint and the relevant source, raw and product tests.
6. Document migrations and backfills for Data Vault structural changes.

Business-key changes always need architecture review, because they can break Hubs, Links and history.

## Checks and publication

`make docs-export` writes the visual `index.html` and a technical datacontract-cli HTML page for each registered contract under `.artifacts/contract-catalog/`. The workbench builds the same catalogue at startup. Scratch approval exports a second technical page inside the session workspace, so reviewers can compare the generated documentation while the reviewed catalogue stays as it is.

Contract tests need a configured server. Use `--checks properties` for a schema-only review, or omit `--checks` to run every test that server supports:

```bash
uv run odcs-control verify raw --target duckdb
uv run odcs-control verify products --target duckdb
uv run odcs-control contracts test --contract retail_source --server postgres --checks properties
```

The first two commands need a populated DuckDB file but no cloud credentials. The third needs the [PostgreSQL fixture](demo-guide.md#start-the-disposable-source). `verify all` checks the four showcase contracts, then the margin product. `verify all retail_postgres` checks the PostgreSQL source, checkout Landing and `customer_orders`, including live freshness. Before you have a warehouse, use `uv run odcs-control contracts lint`.

Append-only Landing repeats a source key across batches. `verify raw` reproduces the Landing gate: it skips global uniqueness and runs the contract's per-load SQL checks. A direct `contracts test` without those filters can reject a valid replay. Give each Landing quality rule a dimension (`accuracy`, `completeness`, `conformity`, `coverage`, `consistency` or `timeliness`); the adapter rejects any rule it would otherwise skip. The PostgreSQL source and consumer products keep global primary-key uniqueness.

## Versioning

- **Patch:** documentation or metadata changes with no change in behaviour.
- **Minor:** reviewed additions that keep consumers compatible.
- **Major:** removals, renames, incompatible types or weaker consumer guarantees.
