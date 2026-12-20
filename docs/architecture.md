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

## How one sandbox contract builds a vault

The [showcase](../contracts/showcase/sandbox_retail/contract.odcs.yaml) uses JSON instead of PostgreSQL. Run `uv run odcs-control contracts compile` to generate dbt SQL, YAML tests, sources and optional infrastructure inputs. For `orders`:

| ODCS says | Warehouse effect |
| --- | --- |
| `order_total` is a required number | OpenTofu creates a `NUMERIC` column from `terraform/examples/quickstart/generated_contracts.auto.tfvars.json`. |
| `order_id` is the primary key | [Staging](../dbt/models/staging/stg_orders.sql) identifies the business key for `hub_order`. |
| `dv.satellite` and `dv.link` name targets | [Generated models](../dbt/models/raw_vault/) track order details and associate orders with customers. |

Generated models and tests are versioned alongside the [hand-written mart](../dbt/models/marts/customer_orders.sql); tfvars are local. For BigQuery, OpenTofu creates the landing tables, then ignores schema changes so it does not undo dlt's physical column evolution. Neither tool edits the agreement. Both targets test landing before running the generated models. See [ADR 0004](adr/0004-portable-dbt-vault.md) for replay and warehouse semantics.

The CLI and NiceGUI share the same [application services](../src/odcs_control/application/). The same control plane can protect a batch ID in manufacturing, a shipment ID in logistics or an account ID in financial services. Each domain supplies its own contracts, sample rows and reporting logic.
