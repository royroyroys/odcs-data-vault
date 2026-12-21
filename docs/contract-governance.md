# Contract governance

## Current contracts

The [contract index](../contracts/) identifies the owners of the simulated commerce, ERP and CRM sources, the separate checkout exercise and both reporting marts.

## ODCS is the contract source of truth

Ingestion intent lives in standard ODCS `customProperties`, not pipeline code or embedded dlt configuration:

| Scope | Property | Meaning |
| --- | --- | --- |
| Schema object | `ingestion.writeDisposition` | `append` or `merge`; defaults to `append`. Data Vault raw landing requires `append`, and destructive `replace` is rejected. |
| Schema object | `ingestion.driftPolicy` | Required for dlt projection and must name a file under `config/policies/`. |
| Schema object | `ingestion.cursorColumn` | Optional incremental cursor; must reference a declared property. |
| Property | `ingestion.driftOverride` | `freeze` pins the property's projected type. Business keys always retain frozen type behaviour. |
| Schema object | `dv.hub`, `dv.satellite`, `dv.link`, `dv.recordSource` | Namespaced Data Vault compilation mappings. Hub, satellite and record source are required for showcase compilation; link is optional. `dv.recordSource` also supplies the business key collision code. |
| Schema object | `dv.hubKey` | Optional Hub key when the observation grain differs from the Hub, e.g. SKU for a SKU/centre cost. The primary key still defines Satellite history. |
| Schema object | `dv.relatedHub`, `dv.relatedKey` | A second Hub and local key column for `dv.link`. With a separate Hub key the Link also includes the source observation ID. |
| Schema object | `dv.descriptorSatellite`, `dv.descriptorColumn` | Additional source-specific history for a single Hub attribute repeated across many receipts, e.g. a product name. |

`contracts lint` runs both datacontract-cli's ODCS schema validation and strict Pydantic semantic validation. Unknown or misspelt keys in `ingestion.*` and `dv.*`, invalid values and missing Data Vault mappings fail with file, object and property context. Other extension namespaces remain valid ODCS and are not rejected.

Compilation and dlt loading use the same one-way read path. Projection emits only in-memory resource names, write dispositions, central schema contracts, column hints and optional incremental configuration. The adapter also seeds dlt's in-memory schema with those reviewed tables so `tables: freeze` does not reject their first load; uncontracted tables remain frozen. It never writes inferred dlt schemas back to ODCS. The headless domain has no dlt or NiceGUI import; only the dlt adapter applies resource hints.

For the curated pipeline, `--policy` remains available but must match the reviewed `ingestion.driftPolicy`. This prevents the CLI and ODCS from silently selecting different runtime behaviour. Scenario commands retain their independent `--policy` selection for reversible drift evaluation.

## Change process

1. Run a drift scan or create a contract-change issue.
2. Identify consumer and Data Vault impact.
3. Update `contract.odcs.yaml` and its changelog. If source bindings change, update the [registry](../config/README.md) too. Run `uv run odcs-control contracts compile` and review the generated model and test changes alongside the agreement.
4. Review compatibility against the base branch for each existing agreement. Use the ODCS `name` from the [contract index](../contracts/README.md), not the platform directory name:

   ```bash
   uv run odcs-control contracts changelog --contract retail_source --against origin/main
   uv run odcs-control contracts breaking --contract retail_source --against origin/main
   ```

5. Run lint and applicable source, raw and product tests.
6. Document migrations and backfills for Data Vault structural changes.

Business-key changes always require architectural review because they can affect hubs, links and historical continuity.

## Checks and publication

`make docs-export` writes a static HTML page for every registered contract under `.artifacts/contract-catalog/`.

Contract tests require a configured server. Select property checks for a narrower schema review, or omit `--checks` for the full test supported by that server:

```bash
uv run odcs-control verify raw --target duckdb
uv run odcs-control verify products --target duckdb
uv run odcs-control contracts test --contract retail_source --server postgres --checks properties
```

The first two commands need a populated DuckDB file, not cloud credentials. The third requires the [PostgreSQL fixture](demo-guide.md#start-the-disposable-source). `verify all` checks the four showcase agreements and then the margin product. `verify all retail_postgres` checks the PostgreSQL source, checkout landing and `customer_orders`, including live freshness checks. Use `uv run odcs-control contracts lint` without a warehouse.

Append-only landing repeats a source key across batches. Use `verify raw` to reproduce the landing gate: it omits global uniqueness and runs the agreement's per-load SQL checks instead. A direct `contracts test` without those filters can reject a valid replay. Give each landing quality rule a dimension (`accuracy`, `completeness`, `conformity`, `coverage`, `consistency` or `timeliness`); the adapter rejects rules it would otherwise skip. The PostgreSQL source and consumer products retain global primary-key uniqueness.

## Versioning

- **Patch:** documentation or metadata changes with no behavioural impact.
- **Minor:** reviewed additive changes that preserve consumer compatibility.
- **Major:** removals, renames, incompatible types or weakened consumer guarantees.
