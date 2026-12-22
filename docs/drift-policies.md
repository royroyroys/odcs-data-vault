# Drift policies

A drift policy answers a simple question: if an upstream system changes shape, what should the loader do?

Each ingestible schema object selects one central policy with `ingestion.driftPolicy`. The dlt projector looks up that name in `config/policies/`. An unknown name fails lint and compilation. The [source registry](../config/showcase.yaml) records the expected policy and collision code. Compilation and loading reject mismatches, so the registry cannot override the contract. The dashboard can load the extra POS `pickup_store` field under each policy into an isolated scratch DuckDB file. That experiment leaves the reviewed runtime policy unchanged.

## Controlled

Use **controlled** for a raw landing zone that can accept a new column and still wait for a human review.

New columns produce review items. Table changes, data-type changes, removed contracted fields, and business-key changes block the load.

In this showcase, Shopify Plus and Store POS use `controlled`. Agencies and store systems often add extra columns. Those columns can land for review.

## Strict

Use **strict** when any physical schema change recognised by dlt should stop the load.

Additive changes and incompatible changes both block.

In this showcase, SAP S/4HANA uses `strict`. Cost and SKU master schemas are treated as frozen.

## Availability

Use **availability** when the feed must keep flowing and uncontracted values may be dropped.

The decision and evidence remain visible. This policy is a deliberate trade-off: rows still land, and uncontracted values are discarded with a record of that choice.

In this showcase, Salesforce CRM uses `availability`. Unreviewed personal fields such as `customer_mobile` are dropped before landing, so they never become DuckDB columns.

## Property overrides and business keys

`ingestion.driftOverride: freeze` records a property-level freeze and pins its ODCS-derived dlt data type. dlt schema contracts apply to a whole resource, so the adapter conservatively sets the resource's `data_type` mode to `freeze` when any property uses this override. It does not emit unsupported per-column dlt schema-contract keys.

Every ODCS `primaryKey` is projected as a dlt primary-key hint and forces frozen resource data types, even if a central policy would otherwise allow type evolution. Business keys cannot declare a relaxing override. Source drift inspection separately blocks business-key removal, rename, and nullability changes under the supplied policies.

## Required additional checks

dlt schema contracts cover the physical load. They are one part of governance. Source metadata inspection is required for dropped fields and selection changes. dbt uses explicit projections, so a new raw column stays out of the Data Vault and the product until someone reviews it. The source scan and dlt both leave the reviewed ODCS document unchanged.
