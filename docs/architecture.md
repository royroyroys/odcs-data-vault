# Architecture

This page explains how the showcase turns six source feeds into the `commercial_margin` reporting table, and how a second checkout exercise uses the same control plane.

## From six feeds to commercial margin

`make demo-pass` reads the [source registry](../config/showcase.yaml). That file names the platform, transport, landing tables, and reviewed ODCS agreement for each business role. The registry must match the agreement. If a table, drift policy, or collision code differs, the run stops.

| Role | Local input | What the mart needs |
| --- | --- | --- |
| `commerce_online` | Paginated HTTP on loopback | Online order headers and lines |
| `commerce_pos` | JSON snapshot, or PostgreSQL with `make demo-postgres` | Store order headers and lines |
| `erp` | CSV batch | Landed unit cost per SKU and distribution centre |
| `crm` | NDJSON export | Current loyalty tier and explicit references to both commerce systems |

The [adapters](../src/odcs_control/adapters/showcase_sources.py) read the entire batch before opening the warehouse writer. `dlt` then appends all six tables in one load, with a separate policy for each resource. `datacontract test` checks each source agreement before dbt builds the vault and mart. A second gate checks the finished product. See [failure boundaries](operations.md#diagnose-a-failed-run).

## What the compiler generates

`uv run odcs-control contracts compile` generates dbt SQL, YAML tests, sources, and optional infrastructure inputs. For example, the [online agreement](../contracts/sources/shopify/contract.odcs.yaml) defines:

| ODCS says | Warehouse effect |
| --- | --- |
| `gross_order_total_aud` is a required number | OpenTofu creates a `NUMERIC` column from `terraform/examples/quickstart/generated_contracts.auto.tfvars.json`. |
| `order_id` is the primary key | [Staging](../dbt/models/staging/stg_shopify_orders.sql) identifies the business key for `hub_order`. |
| `dv.satellite` and `dv.link` name targets | [Generated models](../dbt/models/raw_vault/) track order details and associate orders with customers. |

The Data Vault has four jobs:

- **Hubs identify business keys.** `hub_customer`, `hub_order`, and `hub_product` include a source collision code in each hash. Online and store order `5001` remain two orders.
- **Links record relationships.** `lnk_order_customer` associates an order with a customer. `lnk_order_line_product` includes the line ID, so two lines of one SKU stay distinct. `lnk_customer_same_as` connects identities only through explicit CRM references.
- **Satellites retain changes by source.** A replay adds no version. A new loyalty tier adds one. Customer segments and product names have their own history. Conflicting values within one snapshot fail the landing gate.
- **The mart resolves current values.** Generated `int_*` views expose common fields to [commercial_margin](../dbt/models/marts/commercial_margin.sql). The mart selects the latest contact version and matches costs on SKU **and** centre. A missing cost stays null, so the consumer gate can reject it.

Generated models and tests are versioned alongside the [hand-written marts](../dbt/models/marts/). The generated tfvars file stays local. For BigQuery, OpenTofu creates the landing tables, then ignores later schema changes so it does not undo dlt's physical column evolution. Both tools read the reviewed agreement. Both targets test landing before running the generated models. See [ADR 0004](adr/0004-portable-dbt-vault.md) for replay and warehouse semantics.

See [replacing a platform](../config/README.md#replacing-a-platform) for the fields a new source must supply. The same control plane can protect a batch ID in manufacturing, a shipment ID in logistics, or an account ID in financial services. Each domain supplies its own contracts, samples, and reporting logic.

## Interactive workbench isolation

The [workbench service](../src/odcs_control/application/workbench.py) copies `config/`, `contracts/`, `sample_data/` and `dbt/` into a session workspace under `.artifacts/ui_workbench/`. Every load, compilation, dbt build, contract check and HTML export addresses that copy or its sibling scratch DuckDB file. Scratch approval therefore exercises the real compiler and runtime without editing reviewed files or using the CLI warehouse. Supporting scenarios recreate this state before they run.

The [NiceGUI page](../src/odcs_control/ui/main.py) only coordinates these application services and renders their evidence. It does not duplicate gate or generator logic. `make ui` also assembles the [visual catalogue](index.html) and its technical HTML pages under `.artifacts/contract-catalog/`.

## Separate checkout exercise

`make demo` runs the [PostgreSQL checkout pipeline](../src/odcs_control/application/run_pipeline.py). This is a separate exercise from the margin showcase. It scans for drift before ingestion, verifies `retail_source` in landing, then builds the vault and tests `customer_orders` for Group Finance and Merchandising & Planning. It uses the same dbt project with `curated: true` and separate schemas.

A new `loyalty_tier` can land and stay out of `customer_orders`, because [staging](../dbt/models/staging/stg_customers.sql) selects approved columns explicitly. Renaming `customer_id` would break the [customer-order Link](../dbt/models/raw_vault/link_customer_order.sql), so the drift scan blocks it. [Compare the decisions](demo-guide.md#compare-decisions) against the disposable source.
