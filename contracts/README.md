# ODCS contracts

`contract.odcs.yaml` is the current working contract. Files under `releases/` are immutable snapshots and must not be edited in place.

Three contracts are registered:

- `sources/retail_postgres` describes selected source tables and their raw BigQuery representation.
- `products/customer_orders` describes the consumer-facing Dataform information mart.
- `showcase/sandbox_retail` provides the portable ODCS 3.2.0 and Data Vault sandbox example.

The first two form the curated pipeline's producer and consumer boundaries. Internal hubs, links and satellites use Dataform assertions; add internal ODCS contracts only when those objects become separately consumed products.

See [contract governance](../docs/contract-governance.md) for changes, compatibility checks and HTML publication.
