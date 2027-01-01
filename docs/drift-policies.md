# Drift policies

A drift policy tells the loader what to do when an upstream system changes shape.

Each ingestible schema object names one central policy in `ingestion.driftPolicy`, and the dlt projector looks it up in `config/policies/`. An unknown name fails lint and compilation. The [source registry](../config/showcase.yaml) records the expected policy and collision code. Compilation and loading reject any mismatch, so the registry cannot override the contract. The [workbench](demo-guide.md#browser-contract-workbench) shows the `controlled` policy landing an extra POS `pickup_store` field in a scratch DuckDB file.

## Controlled

Use **controlled** when a new column may land while someone reviews it.

New columns create review items. Table changes, type changes, removed contracted fields and business-key changes block the load.

Shopify Plus and Store POS use `controlled`, because agencies and store systems often add columns.

## Strict

Use **strict** when any schema change that dlt detects should stop the load. Additive and incompatible changes both block.

SAP S/4HANA uses `strict`, because its cost and SKU master schemas are treated as frozen.

## Availability

Use **availability** when the feed must keep flowing and uncontracted values can be dropped. Rows still land, uncontracted values are discarded and each decision is recorded.

Salesforce CRM uses `availability`. Unreviewed personal fields such as `customer_mobile` are dropped before Landing, so they never become DuckDB columns.

## Property overrides and business keys

`ingestion.driftOverride: freeze` freezes one property and pins its dlt data type to the ODCS type. dlt schema contracts apply to a whole resource and have no per-column setting, so the adapter sets the resource's `data_type` mode to `freeze` when any property uses this override.

Every ODCS `primaryKey` becomes a dlt primary-key hint and freezes the resource's data types, even if the central policy would allow type changes. Business keys cannot declare a looser override. Separately, the source drift scan blocks business-key removal, renaming and nullability changes under every policy.

## Other checks you still need

dlt schema contracts cover only the physical load. The source drift scan catches dropped fields and selection changes. dbt selects columns explicitly, so a new raw column stays out of the Data Vault and the product until someone reviews it. Neither the source scan nor dlt edits the ODCS file.
