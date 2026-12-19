# ODCS contracts

Each directory contains the current `contract.odcs.yaml` and, for curated contracts, its changelog.

Three contracts are registered:

- `sources/retail_postgres` describes selected source tables and their raw BigQuery representation.
- `products/customer_orders` describes the consumer-facing Dataform information mart.
- `showcase/sandbox_retail` provides the portable ODCS 3.2.0 and Data Vault sandbox example.

The first two form the curated pipeline's producer and consumer boundaries. Internal hubs, links and satellites use Dataform assertions; add internal ODCS contracts only when those objects become separately consumed products.

Source and showcase schema objects declare append-only ingestion and their central drift policy in `ingestion.*` custom properties. The showcase uses `dv.*` for Data Vault mappings. These remain standard ODCS properties and are validated without rejecting unrelated extension namespaces.

See [contract governance](../docs/contract-governance.md) for the projection contract, changes, compatibility checks and HTML publication.
