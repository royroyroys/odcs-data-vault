# ODCS contracts

`contract.odcs.yaml` is the current working contract. Files under `releases/` are immutable release snapshots and must not be edited in place.

Two contract boundaries are used:

- `sources/retail_postgres` describes selected source tables and their raw BigQuery representation.
- `products/customer_orders` describes the consumer-facing Dataform information mart.

The Data Vault's internal hubs, links and satellites use Dataform assertions. Add internal ODCS contracts only when those objects become a separately consumed data product.
