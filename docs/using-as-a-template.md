# Using this warehouse as a template

Fork the repository, run `make setup`, then `make demo-pass && make inspect` on a fresh file. Note the baseline: **19 Landing rows, 4 eligible lines, A$300.00 net sales, A$157.50 gross margin**. Change one part at a time, so a failing check points to the assumption that changed.

## Keep the control plane

Keep the [ODCS v3.2.0 contracts](../contracts/), [logical registry and policies](../config/) and [runner and validators](../src/odcs_control/). Replace their **business content** and keep the review process. Review and [version contract changes](contract-governance.md#versioning) with producers and consumers.

## Replace Data Vault 2.0 and keep both contracts

1. Keep the six Landing tables and the [Consumer Mart contract](../contracts/products/commercial_margin/contract.odcs.yaml) as they are. Keep one row per eligible order line, source-qualified order identities, AUD amounts and current customer and cost values.
2. Change the [dbt generator](../src/odcs_control/domain/dbt.py) and its tests so they keep source declarations and approved projections but stop generating the showcase Hubs, Links, Satellites and their tests. The [compiler](../src/odcs_control/application/compile_contracts.py) regenerates files under [dbt/models/](../dbt/models/), so edits to generated SQL alone are overwritten. Keep the `dv.*` metadata while the source compiler still requires it.
3. **Kimball star:** create `fct_order_lines` and customer, product and centre dimensions. Keep the source code with each local key. **One Big Table (OBT):** join the latest headers, lines, loyalty and costs into one line-level model. Either way, left join costs on SKU **and** centre so a missing cost stays visible.
4. Point [commercial_margin.sql](../dbt/models/marts/commercial_margin.sql) at the new model and keep its names, types, filters and nulls. Run the baseline again, replay it and check that the mart does not double. `make demo-quarantine` must still fail **after** dbt, and `make demo-fail` must still stop **before** dbt. See [architecture trade-offs](architecture-tradeoffs.md) for the history you give up.

## Replace a source or industry

1. Update [config/showcase.yaml](../config/showcase.yaml): map each role to its owner, contract, transport, feed names, policy and unique source code. [Replacing a platform](../config/README.md#replacing-a-platform) describes the supported mappings.
2. Replace the relevant [source contracts](../contracts/sources/) with reviewed keys, fields, server definitions and quality rules. If you only change the provider, keep the logical fields. For a new industry, such as manufacturing work orders, logistics consignments or financial services accounts, adapt the [feed types](../src/odcs_control/settings.py), projections, inspection and demo examples, then agree a new product grain and measures.
3. Update [fixtures/](../fixtures/), [green and red samples](../sample_data/), [workbench scenarios](../src/odcs_control/application/workbench.py) and expected results. Include one bad source value and one missing reference that only the product check can catch.
4. Run `uv run odcs-control contracts compile`, review the generated diff, then run `make preview` and `make test`. Use a [fresh warehouse](operations.md#recover-without-losing-evidence) to validate the new example.

## Replace the warehouse

DuckDB runs locally and [BigQuery](gcp-deployment.md#swapping-the-warehouse) is the second supported target. To add Snowflake, Databricks or PostgreSQL **as a destination**:

1. Add a named ODCS `servers` entry to each source contract, pointing at Landing, and to each product contract, pointing at the Consumer Mart. Keep credentials out of Git. Check SQL dialects and extend the [compiler's type mappings](../src/odcs_control/domain/compile.py).
2. Wire the `dlt` destination and `datacontract-cli` server through the [adapters](../src/odcs_control/adapters/) and [CLI target choices](../src/odcs_control/cli/main.py), and install their clients. A server entry on its own does not make a working destination.
3. Add the matching target in [dbt/profiles.yml](../dbt/profiles.yml), adapt the [macros](../dbt/macros/) and check that all three tools use the same database and schemas. Compile, then run both gates and reconcile totals in a disposable environment. Plan any migration of existing history separately.
