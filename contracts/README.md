# ODCS contracts

Each directory contains the current `contract.odcs.yaml` and, for curated contracts, its changelog.

| Contract | Owner | What it covers |
| --- | --- | --- |
| [retail_source](sources/retail_postgres/contract.odcs.yaml) | Digital Commerce | PostgreSQL checkout and its append-only DuckDB or BigQuery copy |
| [customer_orders](products/customer_orders/contract.odcs.yaml) | Data Platform | Current orders for Group Finance and Merchandising & Planning |
| [sandbox_retail](showcase/sandbox_retail/contract.odcs.yaml) | Data Platform | Retail Operations' POS batches and generated vault mappings |

Internal hubs, links and satellites use dbt tests. Add an ODCS contract only when another team consumes one as a product.

See [contract governance](../docs/contract-governance.md) for the projection contract, changes, compatibility checks and HTML publication.
