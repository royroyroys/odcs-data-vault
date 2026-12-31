# Contract governance

This page explains who owns each agreement, how the pipeline reads it, and how to change it safely.

## Current contracts

The [contract index](../contracts/) lists the owners of the simulated commerce, ERP, and CRM sources, the separate checkout exercise, and both reporting marts.

## ODCS is the contract source of truth

Ingestion intent lives in standard ODCS `customProperties`. Pipeline code and embedded dlt configuration stay separate from the agreement:

| Scope | Property | Meaning |
| --- | --- | --- |
| Schema object | `ingestion.writeDisposition` | `append` or `merge`; defaults to `append`. Data Vault raw landing requires `append`. Destructive `replace` is rejected. |
| Schema object | `ingestion.driftPolicy` | Required for dlt projection. It must name a file under `config/policies/`. |
| Schema object | `ingestion.cursorColumn` | Optional incremental cursor. It must reference a declared property. |
| Property | `ingestion.driftOverride` | `freeze` pins the property's projected type. Business keys always keep frozen type behaviour. |
| Schema object | `dv.hub`, `dv.satellite`, `dv.link`, `dv.recordSource` | Namespaced Data Vault compilation mappings. Hub, satellite, and record source are required for showcase compilation. Link is optional. `dv.recordSource` also supplies the business key collision code. |
| Schema object | `dv.hubKey` | Optional Hub key when the observation grain differs from the Hub, for example SKU for a SKU/centre cost. The primary key still defines Satellite history. |
| Schema object | `dv.relatedHub`, `dv.relatedKey` | A second Hub and local key column for `dv.link`. With a separate Hub key, the Link also includes the source observation ID. |
| Schema object | `dv.descriptorSatellite`, `dv.descriptorColumn` | Extra source-specific history for a single Hub attribute that repeats across many receipts, for example a product name. |

`contracts lint` runs both datacontract-cli's ODCS schema validation and strict Pydantic semantic validation. Unknown or misspelt keys in `ingestion.*` and `dv.*`, invalid values, and missing Data Vault mappings fail with file, object, and property context. Other extension namespaces remain valid ODCS.

Compilation and dlt loading use the same one-way read path. Projection emits in-memory resource names, write dispositions, central schema contracts, column hints, and optional incremental configuration. The adapter also seeds dlt's in-memory schema with those reviewed tables, so `tables: freeze` still allows their first load. Uncontracted tables remain frozen. Inferred dlt schemas are never written back to ODCS. The headless domain has no dlt or NiceGUI import. Only the dlt adapter applies resource hints.

For the curated pipeline, `--policy` remains available and must match the reviewed `ingestion.driftPolicy`. That keeps the CLI and ODCS on the same runtime behaviour. Scenario commands keep their independent `--policy` selection for reversible drift evaluation.

## Change process

1. Run a drift scan or create a contract-change issue.
2. Identify consumer and Data Vault impact.
3. Update `contract.odcs.yaml` and its changelog. If source bindings change, update the [registry](../config/README.md) too. Run `uv run odcs-control contracts compile` and review the generated model and test changes alongside the agreement.
4. Review compatibility against the base branch for each existing agreement. Use the ODCS `name` from the [contract index](../contracts/README.md). The platform directory name is a folder label:

   ```bash
   uv run odcs-control contracts changelog --contract retail_source --against origin/main
   uv run odcs-control contracts breaking --contract retail_source --against origin/main
   ```

5. Run lint and the applicable source, raw, and product tests.
6. Document migrations and backfills for Data Vault structural changes.

Business-key changes always require architectural review. They can affect hubs, links, and historical continuity.

## Checks and publication

`make docs-export` writes the visual `index.html` and a technical datacontract-cli HTML page for every registered contract under `.artifacts/contract-catalog/`. The NiceGUI workbench assembles the same catalogue at startup. Its scratch approval exports a second technical page inside the session workspace so reviewers can compare the generated documentation without replacing the reviewed catalogue.

Contract tests need a configured server. Select property checks for a narrower schema review, or omit `--checks` for the full test supported by that server:

```bash
uv run odcs-control verify raw --target duckdb
uv run odcs-control verify products --target duckdb
uv run odcs-control contracts test --contract retail_source --server postgres --checks properties
```

The first two commands need a populated DuckDB file. Cloud credentials are optional for those checks. The third requires the [PostgreSQL fixture](demo-guide.md#start-the-disposable-source). `verify all` checks the four showcase agreements and then the margin product. `verify all retail_postgres` checks the PostgreSQL source, checkout landing, and `customer_orders`, including live freshness checks. Use `uv run odcs-control contracts lint` when you have no warehouse yet.

Append-only landing repeats a source key across batches. Use `verify raw` to reproduce the landing gate: it omits global uniqueness and runs the agreement's per-load SQL checks instead. A direct `contracts test` without those filters can reject a valid replay. Give each landing quality rule a dimension (`accuracy`, `completeness`, `conformity`, `coverage`, `consistency`, or `timeliness`). The adapter rejects rules it would otherwise skip. The PostgreSQL source and consumer products keep global primary-key uniqueness.

## Versioning

- **Patch:** documentation or metadata changes with no behavioural impact.
- **Minor:** reviewed additive changes that keep consumer compatibility.
- **Major:** removals, renames, incompatible types, or weaker consumer guarantees.
