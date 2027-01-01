# ODCS contracts

Each directory holds the current `contract.odcs.yaml` and its changelog. The pipeline tests data against these reviewed files.

| Contract | Owner | What it covers |
| --- | --- | --- |
| [retail_source](sources/retail_postgres/contract.odcs.yaml) | Digital Commerce | PostgreSQL checkout and its append-only DuckDB or BigQuery copy |
| [customer_orders](products/customer_orders/contract.odcs.yaml) | Data Platform | Current orders for Group Finance and Merchandising & Planning |
| [shopify_orders](sources/shopify/contract.odcs.yaml) | Digital Commerce | Online REST order headers and lines |
| [pos_orders](sources/pos/contract.odcs.yaml) | Retail Operations | Store orders and lines from PostgreSQL or a JSON snapshot |
| [sap_material_cogs](sources/sap/contract.odcs.yaml) | ERP, Supply Chain & Finance | Material cost by distribution centre |
| [salesforce_customers](sources/salesforce/contract.odcs.yaml) | Marketing & CX | Golden contacts, consent and loyalty |
| [commercial_margin](products/commercial_margin/contract.odcs.yaml) | Commercial Analytics | Costed merchandise lines by channel and cohort |

The four registered source contracts replace the retired `sandbox_retail` contract. If you used it, start a fresh sandbox and replay the reviewed fixtures, so different key spaces stay out of the old Hubs. The checkout contract and `customer_orders` are unchanged.

Internal Hubs, Links and Satellites use dbt tests. Add an ODCS contract when another team consumes one of them as a product.

See [contract governance](../docs/contract-governance.md) for how the pipeline reads a contract, how to change one, how compatibility is checked and how the HTML catalogue is published.
