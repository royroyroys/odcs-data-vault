# ODCS contracts

Each directory contains the current `contract.odcs.yaml` and its changelog.

| Contract | Owner | What it covers |
| --- | --- | --- |
| [retail_source](sources/retail_postgres/contract.odcs.yaml) | Digital Commerce | PostgreSQL checkout and its append-only DuckDB or BigQuery copy |
| [customer_orders](products/customer_orders/contract.odcs.yaml) | Data Platform | Current orders for Group Finance and Merchandising & Planning |
| [shopify_orders](sources/shopify/contract.odcs.yaml) | Digital Commerce | Online REST order headers and lines |
| [pos_orders](sources/pos/contract.odcs.yaml) | Retail Operations | Store orders and lines from PostgreSQL or a JSON snapshot |
| [sap_material_cogs](sources/sap/contract.odcs.yaml) | ERP, Supply Chain & Finance | Material cost by distribution centre |
| [salesforce_customers](sources/salesforce/contract.odcs.yaml) | Marketing & CX | Golden contacts, consent and loyalty |
| [commercial_margin](products/commercial_margin/contract.odcs.yaml) | Commercial Analytics | Costed merchandise lines by channel and cohort |

The four registered source contracts replace the retired `sandbox_retail` agreement. Use a fresh sandbox and replay reviewed fixtures; do not append different key spaces to legacy Hubs. The separate checkout agreement and `customer_orders` are unchanged.

Internal hubs, links and satellites use dbt tests. Add an ODCS contract only when another team consumes one as a product.

See [contract governance](../docs/contract-governance.md) for the projection contract, changes, compatibility checks and HTML publication.
