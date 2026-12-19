# Retail source contract

Owner: Retail source data owner

Consumers: Raw ingestion pipeline and Dataform staging models

Selected tables: `retail.customers` and `retail.orders`

The `retail.audit_log` table deliberately remains outside the contract and outside dlt resource selection. New source columns are not automatically promoted to the consumer product.
