# Architecture

## From checkout to a report

Two contracts protect the curated pipeline. Digital Commerce agrees on what leaves checkout. Data Platform agrees on what Group Finance and Merchandising & Planning receive in `customer_orders`.

```mermaid
flowchart TD
    checkout["PostgreSQL checkout"] --> drift{"Source schema matches<br/>or policy allows change?"}
    drift -->|No| blocked["Stop before ingestion"]
    drift -->|Yes| landing["dlt appends to DuckDB or BigQuery retail_raw"]
    landing --> raw{"Raw data meets retail_source?"}
    raw -->|No| stop["Keep landing rows; skip dbt"]
    raw -->|Yes| vault["dbt builds the vault and customer_orders"]
    vault --> product["Test the customer_orders contract"]
```

A new `loyalty_tier` can land without appearing in a report. [Staging](../dbt/models/staging/stg_customers.sql) selects columns explicitly. A renamed `customer_id`, on the other hand, could break the [link between customers and orders](../dbt/models/raw_vault/link_customer_order.sql).

The [pipeline](../src/odcs_control/application/run_pipeline.py) records evidence under `.artifacts/runs`. The final check runs **after** the mart is built; a failure does not roll it back. To test the PostgreSQL data itself, run `uv run odcs-control verify source` separately.

## How multiple contracts build a vault

The [source registry](../config/showcase.yaml) routes online orders to loopback HTTP, store orders to PostgreSQL or a JSON snapshot, landed costs to CSV and contacts to NDJSON. All six tables share one append-only dlt load. Each has its own projected policy, and each of the four source agreements is tested before dbt runs. Run `uv run odcs-control contracts compile` to generate dbt SQL, YAML tests, sources and optional infrastructure inputs. For `shopify_orders`:

| ODCS says | Warehouse effect |
| --- | --- |
| `gross_order_total_aud` is a required number | OpenTofu creates a `NUMERIC` column from `terraform/examples/quickstart/generated_contracts.auto.tfvars.json`. |
| `order_id` is the primary key | [Staging](../dbt/models/staging/stg_shopify_orders.sql) identifies the business key for `hub_order`. |
| `dv.satellite` and `dv.link` name targets | [Generated models](../dbt/models/raw_vault/) track order details and associate orders with customers. |

`hub_customer`, `hub_order` and `hub_product` union distinct source-scoped identities. `lnk_order_customer` binds order and customer; `lnk_order_line_product` includes the line ID so two lines of one SKU remain distinct. Line history is partitioned by source and line ID and cost history by SKU and centre. Customer segments and product names are historised independently; the landing agreements reject conflicting descriptors in the same snapshot. `lnk_customer_same_as` retains explicitly mapped identities. Current cohorts use the latest contact version, not every historical association. The [commercial mart](../dbt/models/marts/commercial_margin.sql) resolves the latest versions and crosses source boundaries only on explicit commerce references and canonical SKU plus centre.

Generated models and tests are versioned alongside the [hand-written marts](../dbt/models/marts/); tfvars are local. For BigQuery, OpenTofu creates the landing tables, then ignores schema changes so it does not undo dlt's physical column evolution. Neither tool edits the agreement. Both targets test landing before running the generated models. See [ADR 0004](adr/0004-portable-dbt-vault.md) for replay and warehouse semantics.

The CLI and NiceGUI share the same [application services](../src/odcs_control/application/). The same control plane can protect a batch ID in manufacturing, a shipment ID in logistics or an account ID in financial services. Each domain supplies its own contracts, sample rows and reporting logic.
