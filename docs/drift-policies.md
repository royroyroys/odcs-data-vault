# Drift policies

Each ingestible schema object selects one of these central policies with `ingestion.driftPolicy`. The dlt projector resolves that name through `config/policies/`; an unknown name fails lint and compilation. The [source registry](../config/showcase.yaml) records the expected policy and collision code. Compilation and loading reject mismatches rather than overriding the contract. The dashboard lets you simulate the three possible decisions for an extra POS field without changing the runtime policy.

## Controlled

Use for a raw landing zone that accepts additive physical change without automatically promoting it. New columns produce review items. Tables, data types, removed contracted fields and business-key changes block.

## Strict

Use when no dlt-recognised physical schema change should load. Additive and incompatible changes both block.

## Availability

Use to demonstrate an explicit availability trade-off. Uncontracted values may be discarded, but the decision and evidence remain visible. This is not a recommendation to discard rows silently.

## Property overrides and business keys

`ingestion.driftOverride: freeze` records a property-level freeze and pins its ODCS-derived dlt data type. dlt schema contracts are resource-scoped, so the adapter conservatively sets the resource's `data_type` mode to `freeze` when any property uses this override. It does not emit unsupported per-column dlt schema-contract keys.

Every ODCS `primaryKey` is projected as a dlt primary-key hint and forces frozen resource data types even if a central policy would otherwise allow type evolution. Business keys cannot declare a relaxing override. Source drift inspection separately blocks business-key removal, rename and nullability changes under the supplied policies.

## Required additional checks

dlt schema contracts are not a complete governance diff. Source metadata inspection is required for dropped fields and selection changes. dbt uses explicit projections so a new raw column does not automatically enter the Data Vault or product. Neither the source scan nor dlt rewrites the reviewed ODCS document.
