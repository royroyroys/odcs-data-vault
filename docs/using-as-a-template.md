# Using this warehouse as a template

Fork the repo, run `make setup`, then `make demo-pass && make inspect` on a fresh file. Save the baseline: **19 Landing rows, 4 eligible lines, A$300.00 net sales, A$157.50 gross margin**. Change one boundary at a time so a failing check tells you which assumption changed.

## Keep the control plane

Keep the [ODCS v3.2.0 agreements](../contracts/), [logical registry and policies](../config/) and [runner and validators](../src/odcs_control/). Replace their **business content**, not the review process. `dlt` projects drift behaviour from approved metadata. `datacontract-cli` checks Landing before dbt and the Consumer Mart afterwards. Neither tool edits the agreement. Review and [version contract changes](contract-governance.md#versioning) with producers and consumers.

## Replace Data Vault 2.0 without changing either contract

1. Keep the six Landing tables and the [Consumer Mart contract](../contracts/products/commercial_margin/contract.odcs.yaml) unchanged. Preserve one row per eligible order line, source-qualified order identities, AUD units and current customer and cost semantics.
2. Change the [dbt generator](../src/odcs_control/domain/dbt.py) and its tests to retain source declarations and approved projections but stop emitting the showcase Hubs, Links, Satellites and dependent tests. The [compiler](../src/odcs_control/application/compile_contracts.py) regenerates files under [dbt/models/](../dbt/models/); editing generated SQL alone will not stick. Keep the existing `dv.*` metadata while the source compiler requires it.
3. **Kimball star:** create `fct_order_lines` and customer, product and centre dimensions. Keep the source code with each local key. **One Big Table (OBT):** instead, join the latest headers, lines, loyalty and costs into one line-level model. In either design, join costs by SKU **and** centre with a left join so a missing cost remains visible.
4. Point [commercial_margin.sql](../dbt/models/marts/commercial_margin.sql) at the new model. Preserve its names, types, filters and nulls. Run the baseline again, replay it and check that the mart does not double. `make demo-quarantine` must still fail **after** dbt; `make demo-fail` must still stop **before** dbt. See [architecture trade-offs](architecture-tradeoffs.md) for the history you give up.

## Replace a source or industry

1. Update [config/showcase.yaml](../config/showcase.yaml): map each role to its owner, contract, transport, feed names, policy and unique source code. [Replacing a platform](../config/README.md#replacing-a-platform) describes the supported mappings.
2. Replace the relevant [source agreements](../contracts/sources/) with reviewed keys, fields, server definitions and quality rules. Keep the logical fields when changing only the provider. For manufacturing work orders, logistics consignments or financial services accounts, adapt [feed types](../src/odcs_control/settings.py), projections, inspection and demo examples, then agree a new product grain and measures.
3. Update [fixtures/](../fixtures/), [green and red samples](../sample_data/), [workbench scenarios](../src/odcs_control/application/workbench.py) and expected results. Include one bad source value and one missing reference that only the product check can catch.
4. Run `uv run odcs-control contracts compile`, review the generated diff, then `make preview` and `make test`. Use a [fresh warehouse](operations.md#recover-without-losing-evidence) to validate the new example.

## Replace the warehouse

DuckDB is local; [BigQuery](gcp-deployment.md#swapping-the-warehouse) is the existing second target. For Snowflake, Databricks or PostgreSQL **as a destination**:

1. Add a named ODCS `servers` entry to each source and product, pointing respectively to Landing and Consumer Mart schemas. Supply credentials outside Git. Check SQL dialects and extend the [compiler's type mappings](../src/odcs_control/domain/compile.py).
2. Wire the `dlt` destination and `datacontract-cli` server through the [adapters](../src/odcs_control/adapters/) and [CLI target choices](../src/odcs_control/cli/main.py). Install the corresponding clients. Do not treat a new server entry alone as a working destination.
3. Add the matching target in [dbt/profiles.yml](../dbt/profiles.yml), adapt [macros](../dbt/macros/) and verify that all three tools address the same database and schemas. Compile, then run both gates and reconcile totals in a disposable environment. Plan any existing history migration separately.
